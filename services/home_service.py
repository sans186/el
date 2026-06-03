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


class HomeService:
    def __init__(self):
        self.home_tool = HomeTool()
        self.find_db = Find_SQL()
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
                raise RuntimeError("AI 分析失败，请重试")
            return result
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
        if category: desc_parts.append(f"【类别】{category}")
        if colors: desc_parts.append(f"【颜色】{colors}")
        if brand_or_text and brand_or_text != 'null': desc_parts.append(f"【品牌/标识】{brand_or_text}")
        if material and material != 'null': desc_parts.append(f"【材质】{material}")
        if size_estimate and size_estimate != 'null': desc_parts.append(f"【尺寸】{size_estimate}")
        if unique_details and unique_details != 'null': desc_parts.append(f"【特征】{unique_details}")
        if condition: desc_parts.append(f"【成色】{condition}")
        if note: desc_parts.append(f"【备注】{note}")
        description = "；".join(desc_parts) if desc_parts else "无描述"

        if not found_time:
            found_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        if not location:
            location = "未知"

        find_id = user_tool.get_next_find_id()
        user_tool.insert_find_images(find_id, valid_images)
        self.find_db.report_found_item(uid, found_time, location, description, find_id)
        matches = self.cross_db.try_match_found_lost(find_id)
        return {'found_id': find_id, 'matches': matches}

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