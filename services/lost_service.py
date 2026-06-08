from datetime import datetime
from dal.Lost_SQL import Lost_SQL
from dal.Both_find_and_lost import Both_find_and_lost
from utils.normalize import normalize_lost_item
from utils.similarity import (
    calculate_similarity, is_match, parse_fields_from_description,
    MATCH_THRESHOLD
)


class LostService:
    def __init__(self):
        self.lost_db = Lost_SQL()
        self.cross_db = Both_find_and_lost()

    def upload_lost_item(self, uid, form, files):
        """发布寻物启事，返回 {'success':bool, 'lost_id':int, 'matches':list, 'error':str}"""
        last_seen_time = form.get('last_seen_time')
        last_seen_location = form.get('last_seen_location')
        description = form.get('description')
        images = files.getlist('images')

        if not all([last_seen_time, last_seen_location, description]):
            return {'success': False, 'error': '请完整填写所有字段'}

        try:
            last_seen_dt = datetime.strptime(last_seen_time, '%Y-%m-%dT%H:%M')
        except ValueError:
            return {'success': False, 'error': '时间格式不正确'}

        try:
            lost_id = self.lost_db.report_lost_item(
                uid, last_seen_dt, last_seen_location, description, images
            )

            # ── 新 AI 相似度匹配流程 ──
            # 0. 先清除 lost_id 的旧匹配，确保不会残留过期记录
            try:
                deleted = self.cross_db.delete_match_results_for_lost(lost_id)
                if deleted:
                    print(f"[lost_service] 已清除 lost_id={lost_id} 的 {deleted} 条旧匹配")
            except Exception as e:
                import traceback
                print(f"[lost_service] ⚠️ 清除旧匹配失败 lost_id={lost_id}: {e}")
                traceback.print_exc()

            # 1. 解析当前 lost_item 的字段
            lost_fields = parse_fields_from_description(description)
            lost_item = {
                "category": lost_fields.get("category", ""),
                "color": lost_fields.get("color", ""),
                "brand": lost_fields.get("brand", ""),
                "material": lost_fields.get("material", ""),
                "size": lost_fields.get("size", ""),
                "features": lost_fields.get("features", ""),
                "condition": lost_fields.get("condition", ""),
                "location": last_seen_location or "",
                "time": last_seen_time or "",
            }

            # 2. 遍历同校区所有 pending 的 found_item，计算相似度
            from dal.Find_SQL import Find_SQL
            find_db = Find_SQL()

            # 获取当前用户所在校区
            from dal.User_SQL import User_SQL
            user_db = User_SQL()
            campus = user_db.get_user_campus(uid)

            # 查询所有 pending 状态的 found_item（同校区）
            all_found = find_db.get_found_library(status='pending', campus=campus, limit=500, offset=0)

            saved_matches = []
            for found_row in all_found:
                found_id = found_row.get('found_id', 0) if hasattr(found_row, 'get') else found_row[0]
                finder_uid = found_row.get('finder_uid', '') if hasattr(found_row, 'get') else found_row[1]
                found_desc = found_row.get('description', '') if hasattr(found_row, 'get') else found_row[4]
                found_time = found_row.get('found_time', '') if hasattr(found_row, 'get') else found_row[2]
                found_location = found_row.get('found_location', '') if hasattr(found_row, 'get') else found_row[3]

                # 排除自己的物品（除非测试开关开启）
                if not Both_find_and_lost.ENABLE_SELF_MATCH and finder_uid == uid:
                    continue

                # 时间逻辑：found_time >= last_seen_time（招领时间应在丢失之后）
                try:
                    ft = found_time
                    if hasattr(ft, 'strftime'):
                        ft = ft.strftime('%Y-%m-%d %H:%M:%S')
                    if ft and last_seen_time and str(ft) < str(last_seen_time):
                        continue
                except Exception:
                    pass

                # 解析 found_item 的字段
                found_fields = parse_fields_from_description(found_desc)
                found_item = {
                    "category": found_fields.get("category", ""),
                    "color": found_fields.get("color", ""),
                    "brand": found_fields.get("brand", ""),
                    "material": found_fields.get("material", ""),
                    "size": found_fields.get("size", ""),
                    "features": found_fields.get("features", ""),
                    "condition": found_fields.get("condition", ""),
                    "location": found_location or "",
                    "time": str(ft) if ft else "",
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
                        print(f"[lost_service] ❌ save_match_result 失败 (lost={lost_id}, found={found_id}):")
                        traceback.print_exc()

                    finder_name = found_row.get('username', '') if hasattr(found_row, 'get') else ''
                    saved_matches.append({
                        "found_id": found_id,
                        "finder_uid": finder_uid,
                        "finder_name": finder_name,
                        "found_time": str(ft) if ft else None,
                        "found_location": found_location,
                        "description": found_desc,
                        "score": score,
                    })

            # 排序并取 TOP N
            saved_matches.sort(key=lambda x: x["score"], reverse=True)
            top_matches = saved_matches[:Both_find_and_lost.MAX_MATCHES]

            if top_matches:
                print(f"[lost_service] lost_id={lost_id} 匹配到 {len(top_matches)} 个 found_item")

            return {'success': True, 'lost_id': lost_id, 'matches': top_matches, 'error': None}
        except Exception as e:
            import traceback
            traceback.print_exc()
            return {'success': False, 'error': str(e)}

    def update_lost_item(self, uid, lost_id, **fields):
        """更新寻物启事"""
        try:
            self.lost_db.update_lost_item(lost_id, uid, **fields)
            return {'success': True, 'error': None}
        except Exception as e:
            return {'success': False, 'error': str(e)}

    def delete_report(self, uid, report_id):
        try:
            self.lost_db.delete_lost_item(report_id, uid=uid)
            return {'success': True, 'error': None}
        except Exception as e:
            return {'success': False, 'error': str(e)}