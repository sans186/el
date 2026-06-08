import os
import tempfile
import shutil
from datetime import datetime
from pathlib import Path

from dal.Find_SQL import Find_SQL
from dal.Both_find_and_lost import Both_find_and_lost
from GaoDe_Map.views import determine_campus, reverse_geocode
from utils.ai_tool import AITool
from utils.file_utils import FindFileTool
from utils.normalize import normalize_found_item
from utils.similarity import (
    calculate_similarity, is_match, parse_fields_from_description,
    MATCH_THRESHOLD
)


class FindService:
    def __init__(self):
        self.find_db = Find_SQL()
        self.cross_db = Both_find_and_lost()

    def upload_found_item(self, uid, form, files):
        """
        处理拾物上报
        返回字典: {
            'success': bool,
            'found_id': int | None,
            'matches': list,
            'error': str | None
        }
        """
        found_time = form.get('found_time')
        location = form.get('location')
        description = form.get('description')
        images = files.getlist('images')
        raw_lat = form.get('lat', '')
        raw_lng = form.get('lng', '')

        # 解析经纬度
        latitude = None
        longitude = None
        try:
            if raw_lat and raw_lng:
                latitude = float(raw_lat)
                longitude = float(raw_lng)
        except (ValueError, TypeError):
            latitude = None
            longitude = None

        if not images or not any(img.filename for img in images):
            return {'success': False, 'error': '请上传图片'}

        if not found_time:
            found_time = datetime.now().strftime('%Y-%m-%dT%H:%M')

        # 逆地理编码：如果有坐标但没有地点描述，自动获取地址
        if (not location or not location.strip() or location == "未知") and latitude is not None and longitude is not None:
            try:
                addr = reverse_geocode(latitude, longitude)
                if addr:
                    location = addr
                    print(f"[find_service] 逆地理编码获取地址: {addr}")
            except Exception as e:
                print(f"[find_service] 逆地理编码失败: {e}")

        if not location:
            location = "未知"

        # 先将图片保存到临时目录，用于 AI 分析
        temp_dir = tempfile.mkdtemp(prefix="jfoot_upload_")
        try:
            saved_paths = []
            for img in images:
                if img and img.filename:
                    p = os.path.join(temp_dir, img.filename)
                    img.save(p)
                    saved_paths.append(p)

            # 先做结构化分析，校验是否为真实物品
            structured_result = AITool.analyze_images_structured(saved_paths)
            valid, reason = AITool.validate_lost_ai_result(structured_result)
            if not valid:
                raise ValueError(reason)
            ai_description = structured_result.get("summary", "") if structured_result else ""

            if not description:
                description = ai_description or "无"

            # 读取处理方式
            handover_action = form.get('action', 'keep_in_place')

            # 先插入数据库，让 AUTO_INCREMENT 生成唯一 ID，避免 per-user 计数器导致主键重复
            found_id = self.find_db.report_found_item(
                uid, found_time, location, description,
                handover_action=handover_action,
                latitude=latitude, longitude=longitude
            )

            # 将临时图片移动到以数据库 ID 命名的正式目录
            final_dir = FindFileTool.get_image_dir(uid, found_id)
            final_dir.mkdir(parents=True, exist_ok=True)
            for f in os.listdir(temp_dir):
                shutil.move(os.path.join(temp_dir, f), str(final_dir / f))

            # ── 新 AI 相似度匹配流程 ──
            # 0. 先清除 found_id 的旧匹配，确保不会残留过期记录
            try:
                deleted = self.cross_db.delete_match_results_for_found(found_id)
                if deleted:
                    print(f"[find_service] 已清除 found_id={found_id} 的 {deleted} 条旧匹配")
            except Exception as e:
                import traceback
                print(f"[find_service] ⚠️ 清除旧匹配失败 found_id={found_id}: {e}")
                traceback.print_exc()

            # 1. 解析当前 found_item 的字段
            found_fields = parse_fields_from_description(description)
            found_item = {
                "category": found_fields.get("category", ""),
                "color": found_fields.get("color", ""),
                "brand": found_fields.get("brand", ""),
                "material": found_fields.get("material", ""),
                "size": found_fields.get("size", ""),
                "features": found_fields.get("features", ""),
                "condition": found_fields.get("condition", ""),
                "location": location or "",
                "time": found_time or "",
            }

            # 2. 遍历同校区所有 searching 的 lost_item，计算相似度
            from dal.Lost_SQL import Lost_SQL
            lost_db = Lost_SQL()

            # 优先用 GPS 坐标判断所属校区，回退到用户资料中的校区
            campus = None
            if latitude is not None and longitude is not None:
                campus, campus_name = determine_campus(latitude, longitude)
                if campus_name:
                    print(f"[find_service] GPS 定位校区: {campus_name} (campus={campus})")
            if not campus:
                from dal.User_SQL import User_SQL
                user_db = User_SQL()
                campus = user_db.get_user_campus(uid)
                print(f"[find_service] 使用用户资料校区: campus={campus}")

            # 查询所有 searching 状态的 lost_item（同校区）
            all_lost = lost_db.get_lost_library(status='searching', campus=campus, limit=500, offset=0)

            saved_matches = []
            for lost_row in all_lost:
                lost_id = lost_row.get('lost_id', 0) if hasattr(lost_row, 'get') else lost_row[0]
                owner_uid = lost_row.get('owner_uid', '') if hasattr(lost_row, 'get') else lost_row[1]
                lost_desc = lost_row.get('description', '') if hasattr(lost_row, 'get') else lost_row[4]
                last_time = lost_row.get('last_seen_time', '') if hasattr(lost_row, 'get') else lost_row[2]
                last_loc = lost_row.get('last_seen_location', '') if hasattr(lost_row, 'get') else lost_row[3]

                # 排除自己的物品（除非测试开关开启）
                if not Both_find_and_lost.ENABLE_SELF_MATCH and owner_uid == uid:
                    continue

                # 时间逻辑：found_time >= last_seen_time（招领时间应在丢失之后）
                try:
                    ft = found_time
                    lt = last_time
                    if hasattr(lt, 'strftime'):
                        lt = lt.strftime('%Y-%m-%d %H:%M:%S')
                    if lt and ft and str(ft) < str(lt):
                        continue
                except Exception:
                    pass

                # 解析 lost_item 的字段
                lost_fields = parse_fields_from_description(lost_desc)
                lost_item = {
                    "category": lost_fields.get("category", ""),
                    "color": lost_fields.get("color", ""),
                    "brand": lost_fields.get("brand", ""),
                    "material": lost_fields.get("material", ""),
                    "size": lost_fields.get("size", ""),
                    "features": lost_fields.get("features", ""),
                    "condition": lost_fields.get("condition", ""),
                    "location": last_loc or "",
                    "time": str(lt) if lt else "",
                }

                # 计算相似度
                score = calculate_similarity(lost_item, found_item)

                if is_match(score, MATCH_THRESHOLD):
                    # 保存到 match_result 表
                    try:
                        self.cross_db.save_match_result(
                            lost_id=lost_id,
                            found_id=found_id,
                            score=score,
                            match_details={
                                "lost_fields": lost_fields,
                                "found_fields": found_fields,
                            }
                        )
                    except Exception:
                        import traceback
                        print(f"[find_service] ❌ save_match_result 失败 (lost={lost_id}, found={found_id}):")
                        traceback.print_exc()

                    owner_name = lost_row.get('username', '') if hasattr(lost_row, 'get') else ''
                    saved_matches.append({
                        "lost_id": lost_id,
                        "owner_uid": owner_uid,
                        "owner_name": owner_name,
                        "last_seen_time": str(lt) if lt else None,
                        "last_seen_location": last_loc,
                        "description": lost_desc,
                        "score": score,
                    })

            # 排序并取 TOP N
            saved_matches.sort(key=lambda x: x["score"], reverse=True)
            top_matches = saved_matches[:Both_find_and_lost.MAX_MATCHES]

            if top_matches:
                print(f"[find_service] found_id={found_id} 匹配到 {len(top_matches)} 个 lost_item")

            return {
                'success': True,
                'found_id': found_id,
                'matches': top_matches,
                'error': None
            }
        except Exception as e:
            import traceback
            traceback.print_exc()
            return {'success': False, 'error': str(e), 'found_id': None, 'matches': []}
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def update_found_item(self, uid, found_id, **fields):
        """更新拾物记录"""
        try:
            self.find_db.update_found_item(found_id, uid, **fields)
            return {'success': True, 'error': None}
        except Exception as e:
            return {'success': False, 'error': str(e)}

    def delete_report(self, uid, report_id):
        """删除拾物记录"""
        try:
            self.find_db.delete_found_item(report_id, uid=uid)
            return {'success': True, 'error': None}
        except Exception as e:
            return {'success': False, 'error': str(e)}