import os
import tempfile
import shutil
from datetime import datetime
from pathlib import Path

from dal.Find_SQL import Find_SQL
from dal.Lost_SQL import Lost_SQL
from dal.Both_find_and_lost import Both_find_and_lost
from dal.Goods_SQL import Goods
from dal.Feedback_SQL import Feedback_SQL
from utils.home_tool import HomeTool
from utils.ai_tool import AITool
from utils.user_tool import User_tool
from utils.file_utils import GoodsFileTool
from utils.recommend import RecommendEngine, RECOMMEND_CONFIG
from utils.normalize import normalize_found_item, normalize_lost_item, _parse_structured_desc


def _parse_datetime(value):
    """将各种格式的日期时间字符串统一转为 MySQL DATETIME 格式 'YYYY-MM-DD HH:MM:SS'。

    支持格式:
      - 'YYYY-MM-DDTHH:MM'       (datetime-local input)
      - 'YYYY-MM-DD HH:MM:SS'    (MySQL 标准格式)
      - 'Sat, 06 Jun 2026 16:51:00 GMT'  (JavaScript Date.toString())
      - 空值 → 当前时间
    """
    if not value or not str(value).strip():
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    s = str(value).strip()

    # 格式列表：(格式字符串, 是否使用 strptime)
    patterns = [
        '%Y-%m-%dT%H:%M',        # datetime-local input
        '%Y-%m-%dT%H:%M:%S',     # ISO with seconds
        '%Y-%m-%d %H:%M:%S',     # MySQL standard
        '%Y-%m-%d %H:%M',        # MySQL without seconds
        '%Y-%m-%d',              # date only
        # JavaScript Date 格式
        '%a, %d %b %Y %H:%M:%S GMT',     # toGMTString(): "Sat, 06 Jun 2026 16:51:00 GMT"
        '%a %b %d %Y %H:%M:%S GMT%z',    # toString() with timezone offset
        '%a %b %d %Y %H:%M:%S',          # toString() without timezone
        '%m/%d/%Y %H:%M:%S',             # US format
        '%m/%d/%Y %H:%M',                # US format without seconds
    ]

    for pat in patterns:
        try:
            dt = datetime.strptime(s, pat)
            return dt.strftime('%Y-%m-%d %H:%M:%S')
        except ValueError:
            continue

    # 正则回退：从任意字符串中提取日期时间数字
    import re
    m = re.search(r'(\d{4})[/-](\d{1,2})[/-](\d{1,2})[\sT](\d{1,2}):(\d{2})(?::(\d{2}))?', s)
    if not m:
        # 尝试英文月份格式: "Jun 06 2026 16:51:00"
        m = re.search(r'(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2})\s+(\d{4})\s+(\d{1,2}):(\d{2}):(\d{2})', s)
        if m:
            month_map = {'Jan':1,'Feb':2,'Mar':3,'Apr':4,'May':5,'Jun':6,'Jul':7,'Aug':8,'Sep':9,'Oct':10,'Nov':11,'Dec':12}
            return f'{int(m.group(3)):04d}-{month_map[m.group(1)]:02d}-{int(m.group(2)):02d} {int(m.group(4)):02d}:{int(m.group(5)):02d}:{int(m.group(6)):02d}'
    if m:
        y, mo, d, h, mi = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5))
        s_sec = int(m.group(6)) if m.lastindex and m.lastindex >= 6 and m.group(6) else 0
        return f'{y:04d}-{mo:02d}-{d:02d} {h:02d}:{mi:02d}:{s_sec:02d}'

    # 尝试用 dateutil 解析（需要 pip install python-dateutil）
    try:
        from dateutil.parser import parse as dateutil_parse
        dt = dateutil_parse(s)
        return dt.strftime('%Y-%m-%d %H:%M:%S')
    except (ImportError, ValueError):
        pass

    # 最终回退：当前时间
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


class HomeService:
    def __init__(self):
        self.home_tool = HomeTool()
        self.find_db = Find_SQL()
        self.lost_db = Lost_SQL()
        self.cross_db = Both_find_and_lost()
        self.goods_db = Goods()
        self.recommend_engine = RecommendEngine(self.goods_db)
        self.feedback_db = Feedback_SQL()

    # ---------- 首页仪表盘 ----------
    def dashboard(self, uid):
        return self.home_tool.get_user_dashboard(uid)

    # ---------- 失物库 ----------
    def found_library(self, uid=None, status='pending', campus=None, limit=20, offset=0):
        items = self.home_tool.get_found_library(uid=uid, campus=campus, status=status, limit=limit, offset=offset)
        return items

    def lost_library(self, uid=None, status='searching', campus=None, limit=20, offset=0):
        items = self.home_tool.get_lost_library(uid=uid, campus=campus, status=status, limit=limit, offset=offset)
        return items

    def item_detail(self, item_type, item_id):
        return self.home_tool.get_item_detail(item_type, item_id)

    # ---------- AI 图片分析 ----------
    def analyze_image(self, files):
        valid_images = [img for img in files if img.filename]
        if not valid_images:
            raise ValueError("请上传至少一张图片")
        if len(valid_images) > 3:
            raise ValueError("最多上传3张图片")

        saved_paths = []
        temp_dir = None
        try:
            temp_dir = tempfile.mkdtemp(prefix="jfoot_ai_")
            for img in valid_images:
                safe_name = Path(img.filename).name
                img_path = os.path.join(temp_dir, safe_name)
                img.save(img_path)
                saved_paths.append(img_path)
            result = AITool.analyze_images_structured(saved_paths)
            if not result:
                raise RuntimeError("AI 分析失败：模型未能返回有效结果，请重试")
            valid, reason = AITool.validate_lost_ai_result(result)
            if not valid:
                raise ValueError(reason)
            return result
        except (ValueError, RuntimeError):
            # ValueError（参数/业务校验失败）和 RuntimeError（AI 调用失败）直接向上抛出
            raise
        except Exception as e:
            # 其他意外错误（如文件保存失败），包装后抛出
            raise RuntimeError(f"图片处理失败: {e}")
        finally:
            if temp_dir:
                shutil.rmtree(temp_dir, ignore_errors=True)

    # ---------- 发布拾物（使用结构化描述） ----------
    def publish_found(self, uid, form, files):
        user_tool = User_tool(uid)
        images = files.getlist('images')
        valid_images = [img for img in images if img.filename]
        if not valid_images:
            raise ValueError("请上传至少一张图片")
        if len(valid_images) > 3:
            raise ValueError("最多上传3张图片")

        found_time = form.get('found_time')
        location = form.get('location')
        category = form.get('category', '')
        colors = form.get('colors', '')
        brand_or_text = form.get('brand_or_text', '')
        material = form.get('material', '')
        size_estimate = form.get('size_estimate', '')
        unique_details = form.get('unique_details', '')
        condition = form.get('condition', '')
        note = form.get('note', '')

        # 拼接描述
        desc_parts = []
        if category: desc_parts.append(f"【物品名称】{category}")
        if category: desc_parts.append(f"【类别】{category}")
        if colors: desc_parts.append(f"【颜色】{colors}")
        if brand_or_text and brand_or_text != 'null': desc_parts.append(f"【品牌/标识】{brand_or_text}")
        if material and material != 'null': desc_parts.append(f"【材质】{material}")
        if size_estimate and size_estimate != 'null': desc_parts.append(f"【尺寸】{size_estimate}")
        if unique_details and unique_details != 'null': desc_parts.append(f"【特征】{unique_details}")
        if condition: desc_parts.append(f"【成色】{condition}")
        if note: desc_parts.append(f"【备注】{note}")
        description = "；".join(desc_parts) if desc_parts else "无描述"

        # 每日发布限制：最多3个（开发阶段暂时关闭）
        # today_count = self.find_db.count_today_found_items(uid)
        # if today_count >= 3:
        #     raise ValueError("今日发布次数已达上限（每日最多3次），请明天再来")

        if not found_time:
            found_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        else:
            found_time = _parse_datetime(found_time)
        if not location:
            location = "未知"

        # 先插入数据库，让 AUTO_INCREMENT 生成唯一 ID，避免 per-user 计数器导致主键重复
        found_id = self.find_db.report_found_item(uid, found_time, location, description)
        user_tool.insert_find_images(found_id, valid_images)

        # 生成规范化文本用于匹配（统一句式，提升 AI 匹配准确性）
        normalized_text = normalize_found_item(
            title=category if category else '',
            category=category if category else '',
            description=(unique_details or note or ''),
            color=colors if colors else '',
            brand=brand_or_text if brand_or_text and brand_or_text != 'null' else '',
            location=location if location else '',
            found_time=found_time if found_time else '',
        )
        matches = self.cross_db.try_match_found_lost(found_id, normalized_text=normalized_text)
        # 持久化到 match_result 表（供后续 paired API 直接读取，避免实时重算）
        if matches:
            try:
                self.cross_db.save_match_results_for_found(found_id, matches)
                print(f"[publish_found] ✅ found_id={found_id} 的 {len(matches)} 条匹配已保存到 match_result")
            except Exception:
                import traceback
                print(f"[publish_found] ❌ 保存 match_result 失败 found_id={found_id}:")
                traceback.print_exc()
                print("[publish_found] ⚠️ 匹配仅在内存中返回，不会被 paired API 查到!")
                print("[publish_found] 请确认 match_result 表已创建（见 dal/SQL_config.py）")
        else:
            print(f"[publish_found] ⚠️ found_id={found_id} 零匹配（阈值={self.cross_db.SIMILARITY_THRESHOLD}）")
        return {'found_id': found_id, 'matches': matches}

    # ---------- 发布寻物启事 ----------
    def publish_lost(self, uid, form, files):
        """处理寻物启事发布（与 publish_found 对称，供 /api/home/publish-lost 调用）。

        form 字段（来自 publish-lost.js）:
          itemName, itemCategory, lostTime, lostPlace, itemDesc
        files: 图片列表

        返回: {'lost_id': int, 'matches': list}
        """
        from utils.user_tool import User_tool

        images = files.getlist('images')
        valid_images = [img for img in images if img.filename]

        item_name = (form.get('itemName') or '').strip()
        item_category = (form.get('itemCategory') or '').strip()
        lost_time = (form.get('lostTime') or '').strip()
        lost_place = (form.get('lostPlace') or '').strip()
        item_desc = (form.get('itemDesc') or '').strip()

        # 拼接结构化描述（与 publish_found 保持对称，使用 ；分隔）
        desc_parts = []
        if item_name:
            desc_parts.append(f"【物品名称】{item_name}")
        if item_category:
            desc_parts.append(f"【类别】{item_category}")
        if item_desc:
            # 如果 item_desc 已包含结构化字段（【key】value），直接拼接而不要嵌套在【描述】内
            # 这样 _parse_structured_desc 能正确提取颜色、品牌、材质、特征等子字段
            if item_desc.strip().startswith('【'):
                desc_parts.append(item_desc.strip())
            else:
                desc_parts.append(f"【描述】{item_desc}")
        description = "；".join(desc_parts) if desc_parts else "无描述"

        if not lost_place:
            lost_place = "未知"

        # 将前端传来的 lost_time 统一转为数据库字符串格式
        lost_time = _parse_datetime(lost_time)

        lost_id = self.lost_db.report_lost_item(uid, lost_time, lost_place, description, valid_images)

        # 从 item_desc 中提取结构化字段（颜色、品牌、材质等），避免 norm 中全是"无"
        desc_fields = _parse_structured_desc(item_desc) if item_desc else {}
        lost_color = desc_fields.get('颜色', '')
        lost_brand = desc_fields.get('品牌/标识', '')
        lost_feature = desc_fields.get('特征', '') or desc_fields.get('描述', '') or item_desc

        print(f"[publish_lost] lost_id={lost_id} desc_fields keys={sorted(desc_fields.keys())} "
              f"color={lost_color!r} brand={lost_brand!r} feature={lost_feature[:30] if lost_feature else ''!r}")

        # 生成规范化文本用于匹配（统一句式，提升 AI 匹配准确性）
        normalized_text = normalize_lost_item(
            title=item_name if item_name else '',
            category=item_category if item_category else '',
            description=lost_feature if lost_feature else '',
            color=lost_color,
            brand=lost_brand,
            location=lost_place if lost_place else '',
            lost_time=lost_time if lost_time else '',
        )
        matches = self.cross_db.try_match_lost_found(lost_id, normalized_text=normalized_text)
        # 持久化到 match_result 表（供后续 paired API 直接读取，避免实时重算）
        if matches:
            try:
                self.cross_db.save_match_results_for_lost(lost_id, matches)
                print(f"[publish_lost] ✅ lost_id={lost_id} 的 {len(matches)} 条匹配已保存到 match_result")
            except Exception:
                import traceback
                print(f"[publish_lost] ❌ 保存 match_result 失败 lost_id={lost_id}:")
                traceback.print_exc()
                print("[publish_lost] ⚠️ 匹配仅在内存中返回，不会被 paired API 查到!")
                print("[publish_lost] 请确认 match_result 表已创建（见 dal/SQL_config.py）")
        else:
            print(f"[publish_lost] ⚠️ lost_id={lost_id} 零匹配（阈值={self.cross_db.SIMILARITY_THRESHOLD}）")
        return {'lost_id': lost_id, 'matches': matches}

    # ---------- 匹配决策 ----------
    def match_decision(self, uid, data):
        action = (data.get("action") or "").strip()
        source_type = (data.get("source_type") or "").strip()
        source_id = data.get("source_id")
        match_id = data.get("match_id")

        if not all([action, source_type, source_id, match_id]):
            raise ValueError("参数不完整")
        if action not in ("confirm", "reject"):
            raise ValueError("action 必须为 confirm 或 reject")
        if source_type not in ("found", "lost"):
            raise ValueError("source_type 必须为 found 或 lost")

        if action == "reject":
            return {'message': '已确认不匹配'}

        if source_type == "found":
            lost_id = match_id
            found_id = source_id
            conn = self.cross_db.connect()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT owner_uid FROM lost_item WHERE lost_id = %s", (lost_id,))
                    row = cur.fetchone()
                    if not row:
                        raise ValueError(f"失物记录 {lost_id} 不存在")
                    owner_uid = row[0]
            finally:
                conn.close()
            request_id = self.cross_db.create_claim_request(owner_uid, found_id, lost_id)
        else:  # lost
            found_id = match_id
            lost_id = source_id
            request_id = self.cross_db.create_claim_request(uid, found_id, lost_id)
        return {'claim_request_id': request_id, 'message': '匹配确认成功，已发起认领请求'}

    # ---------- 反馈 ----------
    def submit_feedback(self, uid, title, content, fb_type):
        return self.feedback_db.submit_feedback(uid, title, content, fb_type)

    def list_feedbacks(self, uid, limit=20, offset=0):
        return self.feedback_db.get_user_feedbacks(uid, limit, offset)

    def feedback_detail(self, feedback_id):
        return self.feedback_db.get_feedback_detail(feedback_id)

    # ---------- 二手推荐 ----------
    def goods_recommend(self, uid, top_n=None):
        top_n = top_n or RECOMMEND_CONFIG['home_top_n']
        goods_list = self.recommend_engine.recommend_for_home(uid, top_n=top_n)
        for g in goods_list:
            g['first_image'] = GoodsFileTool.get_first_image(g['seller_uid'], g['goods_id'])
            g['description'] = (g.get('description') or '')[:50]
        return goods_list