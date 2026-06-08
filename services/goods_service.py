"""
商品服务层 —— 封装商品相关的所有业务逻辑=
"""

import os
import math
import tempfile
import shutil
from datetime import datetime
from typing import List, Optional, Dict, Any

from flask import current_app

from dal.Goods_SQL import Goods
from utils.file_utils import GoodsFileTool
from utils.user_tool import User_tool
from utils.ai_tool import AITool
from utils.recommend import RecommendEngine, RECOMMEND_CONFIG


class GoodsService:
    """商品业务逻辑服务"""

    def __init__(self):
        self.goods_db = Goods()
        self.recommend_engine = RecommendEngine(self.goods_db)

    # ==================== 辅助方法 ====================

    @staticmethod
    def _parse_optional_decimal(value) -> Optional[float]:
        """安全地将字符串/None 转为 float，失败返回 None"""
        if value is None:
            return None
        s = str(value).strip()
        if not s:
            return None
        try:
            return float(s)
        except ValueError:
            return None

    def _get_max_images(self) -> int:
        """读取配置的最大上传图片数量"""
        try:
            from utils.config_loader import ConfigLoader
            return ConfigLoader.get_int('upload_max_goods_images', 3)
        except Exception:
            return 3

    @staticmethod
    def _get_ai_strictness() -> int:
        """获取 AI 严格程度 (0:宽松, 1:默认, 2:严格)"""
        try:
            val = int(os.environ.get("GOODS_AI_STRICTNESS", "1"))
            return max(0, min(val, 2))
        except ValueError:
            return 1

    @staticmethod
    def _validate_goods_ai_result(result: dict) -> tuple:
        """验证 AI 分析结果是否满足商品条件
        返回 (is_valid, reason)
        """
        if not result:
            return False, "AI 分析失败，请重试"
        strictness = GoodsService._get_ai_strictness()
        if strictness == 0:
            return True, None
        is_goods = result.get("is_goods")
        category = result.get("category", "")
        if strictness >= 1 and is_goods is False:
            return False, "图片识别为非二手商品，请上传真实的商品照片"
        if strictness >= 2:
            if is_goods is None:
                return False, "AI 无法确定图片是否为商品，请重新拍摄上传"
            if category == "其他":
                return False, "无法识别商品类别，请上传更清晰的商品照片"
        return True, None

    # ───────────────── 所有权/状态校验模板 ─────────────────
    def _get_and_check_ownership(self, uid: int, goods_id: int, action_desc: str) -> dict:
        """校验商品存在性及所有权，返回 goods 字典；失败自动抛异常"""
        goods = self.goods_db.get_goods_by_id(goods_id)
        if not goods:
            raise ValueError("商品不存在")
        if goods["seller_uid"] != uid:
            raise PermissionError(f"只能{action_desc}自己的商品")
        return goods

    def _check_status(self, goods: dict, expected_status: str, action_desc: str) -> None:
        """校验商品状态是否为期望值"""
        if goods.get("status") != expected_status:
            raise ValueError(f"只能{action_desc}{expected_status}状态的商品")

    # ───────────────── 商品参数校验与提取 ─────────────────
    def _validate_goods_params(self, form: Dict[str, Any], files, require_images: bool = True):
        """
        校验并提取商品表单参数。返回 (title, description, price, purchase_price, valid_images)
        """
        title = form.get("title", "").strip()
        description = form.get("description", "").strip()
        price = form.get("price", "").strip()
        purchase_price = self._parse_optional_decimal(form.get("purchase_price"))
        images = files.getlist("images") if files else []

        if not title:
            raise ValueError("商品标题不能为空")
        if not price:
            raise ValueError("商品价格不能为空")
        try:
            price_val = float(price)
            if price_val < 0:
                raise ValueError("商品价格不能为负数")
        except ValueError:
            raise ValueError("商品价格格式不正确")
        price = str(price_val)  # 规范化为数值字符串，防止日期等异常值进入 DB

        valid_images = [img for img in images if img.filename]
        max_images = self._get_max_images()
        if require_images and not valid_images:
            raise ValueError("请至少上传一张图片")
        if len(valid_images) > max_images:
            raise ValueError(f"图片数量不能超过{max_images}张")

        return title, description, price, purchase_price, valid_images

    # ───────────────── 列表项统一格式化 ─────────────────
    def _format_goods_list(self, goods_list: list, uid: int, trunc_desc: int = 50) -> list:
        """为列表中的每条商品填充首图、描述截断、是否自己的商品"""
        for g in goods_list:
            g['first_image'] = g.get('first_image') or GoodsFileTool.get_first_image(
                g['seller_uid'], g['goods_id']
            )
            g['is_owner'] = (g['seller_uid'] == uid)
            g['description'] = (g.get('description') or '')[:trunc_desc]
        return goods_list

    # ==================== AI 图片分析 ====================

    def analyze_images(self, files) -> dict:
        valid_images = [img for img in files if img and img.filename]
        max_images = self._get_max_images()
        if not valid_images:
            raise ValueError("请上传至少一张图片")
        if len(valid_images) > max_images:
            raise ValueError(f"图片数量不能超过{max_images}张")
        tmp_dir = None
        try:
            tmp_dir = tempfile.mkdtemp(prefix="goods_ai_")
            saved_paths = []
            for img in valid_images:
                img_path = os.path.join(tmp_dir, img.filename)
                img.save(img_path)
                saved_paths.append(img_path)
            result = AITool.analyze_goods_images_structured(saved_paths)
            if not result:
                raise RuntimeError("AI 分析失败，请重试")
            valid, reason = self._validate_goods_ai_result(result)
            if not valid:
                raise ValueError(reason)
            return result
        finally:
            if tmp_dir:
                shutil.rmtree(tmp_dir, ignore_errors=True)

    # ==================== 商品 CRUD ====================

    def create_goods(self, uid: int, form: dict, files, ai_result: dict = None) -> int:
        title, description, price, purchase_price, valid_images = \
            self._validate_goods_params(form, files, require_images=True)

        # 写入数据库
        goods_id = self.goods_db.add_goods(uid, title, description, price, purchase_price)

        # 图片保存
        user_tool = User_tool(uid)
        user_tool.ensure_upload_dirs()
        saved_paths = []
        if valid_images:
            try:
                saved_paths = user_tool.insert_goods_images(goods_id, valid_images)
                if saved_paths:
                    from pathlib import Path
                    from urllib.parse import quote
                    first_filename = Path(saved_paths[0]).name
                    first_image_url = f"/static/users/{uid}/upload/goods/{goods_id}/{quote(first_filename)}"
                    self.goods_db.update_goods_first_image(goods_id, first_image_url)
            except Exception as e:
                self.goods_db.delete_goods(goods_id)
                raise ValueError(f"图片保存失败: {str(e)}")

        # AI 分析：优先使用前端传入的缓存结果，避免重复调用
        ai_tags = None
        embedding = None
        if saved_paths:
            try:
                if ai_result:
                    ai_tags = ai_result
                else:
                    ai_tags = AITool.analyze_goods_images_structured(saved_paths)
                if ai_tags:
                    valid, reason = self._validate_goods_ai_result(ai_tags)
                    if not valid:
                        user_tool.delete_goods_images(goods_id)
                        self.goods_db.delete_goods(goods_id)
                        raise ValueError(reason)
                    # 生成 embedding 文本（包含更多字段以提升搜索精度）
                    desc_parts = []
                    for field in ('category', 'brand', 'model', 'condition_grade',
                                  'condition_detail', 'ai_summary'):
                        val = ai_tags.get(field)
                        if val:
                            desc_parts.append(str(val))
                    colors = ai_tags.get('colors')
                    if colors and isinstance(colors, list):
                        desc_parts.append(' '.join(colors))
                    keywords = ai_tags.get('keywords')
                    if keywords and isinstance(keywords, list):
                        desc_parts.append(' '.join(keywords))
                    goods_text = ". ".join(desc_parts)
                    embedding = AITool.generate_embedding(goods_text)
            except ValueError:
                raise
            except Exception as e:
                current_app.logger.warning(f"AI 分析或 embedding 生成失败，降级发布: {e}")
                # 即使失败也不影响发布，仅缺少 AI 标签

        # 更新 AI 标签
        if ai_tags:
            colors_str = ','.join(ai_tags.get('colors', [])) if ai_tags.get('colors') else None
            # 将 model 和 condition_detail 融入 keywords 以增强搜索
            keywords = list(ai_tags.get('keywords', []))
            model_val = ai_tags.get('model')
            if model_val and model_val not in keywords:
                keywords.insert(0, model_val)
            keywords_str = ','.join(keywords) if keywords else None
            # 将 model 和 condition_detail 融入 ai_summary
            summary_parts = []
            if model_val:
                summary_parts.append(model_val)
            ai_summary = ai_tags.get('ai_summary')
            if ai_summary:
                summary_parts.append(ai_summary)
            cond_detail = ai_tags.get('condition_detail')
            if cond_detail:
                summary_parts.append(cond_detail)
            enriched_summary = ' | '.join(summary_parts) if summary_parts else None
            self.goods_db.update_goods_ai_tags(
                goods_id,
                category=ai_tags.get('category'),
                brand=ai_tags.get('brand'),
                condition_grade=ai_tags.get('condition_grade'),
                colors=colors_str,
                keywords=keywords_str,
                ai_summary=enriched_summary,
                embedding=embedding
            )

        return goods_id

    def edit_goods(self, uid: int, goods_id: int, form: dict, files) -> None:
        goods = self._get_and_check_ownership(uid, goods_id, "编辑")
        title, description, price, purchase_price, valid_images = \
            self._validate_goods_params(form, files, require_images=False)

        self.goods_db.update_goods_info(goods_id, title, description, price, purchase_price)

        if valid_images:
            user_tool = User_tool(uid)
            user_tool.delete_goods_images(goods_id)
            saved_paths = user_tool.insert_goods_images(goods_id, valid_images)
            if saved_paths:
                from pathlib import Path
                from urllib.parse import quote
                first_filename = Path(saved_paths[0]).name
                first_image_url = f"/static/users/{uid}/upload/goods/{goods_id}/{quote(first_filename)}"
                self.goods_db.update_goods_first_image(goods_id, first_image_url)

    def off_shelf_goods(self, uid: int, goods_id: int) -> None:
        goods = self._get_and_check_ownership(uid, goods_id, "下架")
        self._check_status(goods, "on_sale", "下架")
        self.goods_db.update_goods_status(goods_id, "off_shelf")

    def relist_goods(self, uid: int, goods_id: int) -> None:
        goods = self._get_and_check_ownership(uid, goods_id, "操作")
        self._check_status(goods, "off_shelf", "上架")
        self.goods_db.update_goods_status(goods_id, "on_sale")

    def mark_as_sold(self, uid: int, goods_id: int) -> None:
        goods = self._get_and_check_ownership(uid, goods_id, "操作")
        self._check_status(goods, "on_sale", "标记售出")
        self.goods_db.update_goods_status(goods_id, "sold")

    def delete_goods(self, uid: int, goods_id: int) -> None:
        goods = self._get_and_check_ownership(uid, goods_id, "删除")
        self._check_status(goods, "off_shelf", "删除")
        user_tool = User_tool(uid)
        user_tool.delete_goods_images(goods_id)
        self.goods_db.delete_goods(goods_id)

    # ==================== 想要商品 ====================

    def want_goods(self, uid: int, goods_id: int) -> bool:
        goods = self.goods_db.get_goods_by_id(goods_id)
        if not goods:
            raise ValueError("商品不存在")
        if goods["seller_uid"] == uid:
            raise ValueError("不能想要自己的商品")

        already = self.goods_db.check_user_wanted(uid, goods_id)
        if already:
            return False

        self.goods_db.increment_likes(goods_id)
        self.goods_db.add_wanted_goods(uid, goods_id)
        self.goods_db.log_user_goods_action(uid, goods_id, 'want')
        return True

    # ==================== 列表查询 ====================

    def list_goods(self, uid: int, page: int = 1, per_page: int = 20,
                   campus: Optional[int] = None, category: Optional[str] = None) -> dict:
        offset = (page - 1) * per_page
        goods_list = self.goods_db.get_goods_list(
            status='on_sale', campus=campus, category=category, limit=per_page, offset=offset
        )
        # 当返回数 < per_page 时，无需额外 COUNT 查询即可推算总数
        if len(goods_list) < per_page:
            total = offset + len(goods_list)
        else:
            total = self.goods_db.get_goods_count('on_sale', campus, category)
        goods_list = self._format_goods_list(goods_list, uid)
        return {"data": goods_list, "total": total}

    def recommend_goods(self, uid: int, page: int = 1, per_page: int = None,
                        campus: Optional[int] = None) -> list:
        if per_page is None:
            per_page = RECOMMEND_CONFIG.get('market_page_size', 20)

        goods_list = self.recommend_engine.recommend_for_market(
            uid, page=page, per_page=per_page, campus=campus, exclude_uid=None
        )
        goods_list = self._format_goods_list(goods_list, uid)
        return goods_list

    def hybrid_recommend(self, uid: int, page: int = 1, per_page: int = 20,
                         campus: Optional[int] = None) -> list:
        personal = self.recommend_engine.recommend_for_market(
            uid, page=1, per_page=per_page, campus=campus
        )
        hot_goods = self.goods_db.get_goods_list(
            status='on_sale', campus=campus, limit=per_page, offset=0
        )
        hot_goods.sort(key=lambda x: x.get('likes_count', 0), reverse=True)

        seen_ids = {g['goods_id'] for g in personal}
        for g in hot_goods:
            if g['goods_id'] not in seen_ids:
                personal.append(g)

        start = (page - 1) * per_page
        end = start + per_page
        result = personal[start:end]

        # 因为不需要 is_owner，用基础版格式化
        for g in result:
            g['first_image'] = GoodsFileTool.get_first_image(
                g['seller_uid'], g['goods_id']
            )
            g['description'] = (g.get('description') or '')[:50]
        return result

    def my_goods(self, uid: int, status: Optional[str] = None,
                 page: int = 1, per_page: int = 20) -> list:
        offset = (page - 1) * per_page
        goods_list = self.goods_db.get_user_goods(uid, status, per_page, offset)
        self._format_goods_list(goods_list, uid)
        return goods_list

    def my_wanted_goods(self, uid: int, page: int = 1, per_page: int = 20) -> list:
        offset = (page - 1) * per_page
        goods_list = self.goods_db.get_user_wanted_goods(uid, per_page, offset)
        self._format_goods_list(goods_list, uid)
        return goods_list

    # ==================== 搜索建议 ====================

    def get_search_suggestions(self, uid: int, limit: int = 10) -> dict:
        hot_keywords = self.goods_db.get_hot_keywords(limit=min(limit, 10))
        history = self.goods_db.get_user_search_history(uid, limit=min(limit, 10))
        return {
            "hot": [h["keyword"] for h in hot_keywords],
            "history": history
        }

    def save_search_history(self, uid: int, keyword: str) -> None:
        if keyword and keyword.strip():
            try:
                self.goods_db.save_search_history(uid, keyword.strip())
            except Exception as e:
                current_app.logger.warning(f"保存搜索历史失败: {e}")

    def clear_search_history(self, uid: int) -> None:
        self.goods_db.clear_user_search_history(uid)

    # ==================== 搜索（高性能混合排序） ====================

    def search_goods(self, keyword: str, uid: int, page: int = 1,
                     per_page: int = 20) -> dict:
        """关键词搜索 + 推荐排序（批量优化版）"""

        # 1. 从数据库获取候选集（限制最多 500 条）
        candidates = self.goods_db.search_goods_by_keyword(keyword, limit=500)
        if not candidates:
            return {"data": [], "total": 0, "keyword": keyword}

        total = len(candidates)

        # 2. 准备推荐引擎所需数据
        engine = self.recommend_engine
        user_vec = engine.user_interest_vector(uid)
        user_campus = engine._get_user_campus(uid)

        # 3. 批量获取协同相似度
        collab_sims = {}
        if RECOMMEND_CONFIG.get('use_collaborative'):
            wanted_ids = self.goods_db.get_user_wanted_goods_ids(uid)
            if wanted_ids:
                seed_id = wanted_ids[0]
                candidate_ids = [g['goods_id'] for g in candidates]
                try:
                    collab_sims = self.goods_db.get_collaborative_similarities_batch(seed_id, candidate_ids)
                except Exception as e:
                    current_app.logger.warning(f"协同相似度查询失败，降级处理: {e}")

        max_wants = max((g.get('likes_count', 0) for g in candidates), default=1) or 1
        max_credit = max((g.get('credit_score', 100) for g in candidates), default=100) or 100
        now = datetime.now()

        # 4. 计算分数
        scored = []
        for g in candidates:
            embedding = g.get('embedding')
            content_sim = engine.cosine_similarity(user_vec, embedding) if user_vec and embedding else 0.0
            collab_sim = collab_sims.get(g['goods_id'], 0.0)

            alpha = RECOMMEND_CONFIG.get('content_weight', 0.7)
            beta = RECOMMEND_CONFIG.get('collaborative_weight', 0.3)
            total_sim = (alpha * content_sim + beta * collab_sim) / (alpha + beta) if (alpha + beta) > 0 else 0.0

            campus_bonus = 1.0 if (user_campus is not None and g.get('campus') == user_campus) else 0.0
            want_score = g.get('likes_count', 0) / max_wants

            ct_val = g.get('create_time')
            if ct_val:
                if isinstance(ct_val, str):
                    try:
                        ct_val = datetime.strptime(ct_val, '%Y-%m-%d %H:%M:%S')
                    except ValueError:
                        ct_val = now
                days = (now - ct_val).days
            else:
                days = 30
            time_decay = RECOMMEND_CONFIG.get('time_decay', 0.08)
            time_score = math.exp(-time_decay * days)

            campus_weight = RECOMMEND_CONFIG.get('campus_weight', 0.4)
            want_weight = RECOMMEND_CONFIG.get('want_weight', 0.15)
            credit_weight = RECOMMEND_CONFIG.get('credit_weight', 0.08)
            credit_norm = g.get('credit_score', 100) / max_credit
            rec_score = (total_sim + campus_weight * campus_bonus + want_weight * want_score
                         + time_decay * time_score + credit_weight * credit_norm)

            keyword_bonus = 0.3 if g.get('title_match') else 0.0
            final_score = rec_score + keyword_bonus

            scored.append((final_score, total_sim, g))

        # 5. 排序 + 分页
        scored.sort(key=lambda x: x[0], reverse=True)
        offset = (page - 1) * per_page
        page_items = scored[offset:offset + per_page]

        goods_list = []
        for final_score, sim, g in page_items:
            g['similarity'] = round(sim, 4)
            g['score'] = round(final_score, 4)
            g['first_image'] = g.get('first_image') or GoodsFileTool.get_first_image(g['seller_uid'], g['goods_id'])
            goods_list.append(g)

        return {"data": goods_list, "total": total, "keyword": keyword}

    # ==================== 详情 ====================

    def detail_goods(self, uid: int, goods_id: int) -> Optional[dict]:
        goods = self.goods_db.get_goods_by_id(goods_id)
        if not goods:
            return None

        seller_uid = goods["seller_uid"]
        user_tool = User_tool(seller_uid)
        goods["images"] = user_tool.get_goods_all_images(goods_id)
        goods["is_wanted"] = self.goods_db.check_user_wanted(uid, goods_id)
        goods["is_owner"] = (uid == seller_uid)
        goods["similar_goods"] = self._get_similar_goods(goods_id, uid, top_n=4)

        try:
            self.goods_db.log_user_goods_action(uid, goods_id, 'view')
        except Exception as e:
            current_app.logger.warning(f"记录浏览失败: {e}")

        return goods

    # ==================== 相似商品 ====================

    def _get_similar_goods(self, goods_id: int, uid: int, top_n: int = 4) -> list:
        try:
            target_emb = self.goods_db.get_goods_embedding(goods_id)
            if not target_emb:
                return []

            # 限制最大候选数量，防止全表扫描
            all_goods = self.goods_db.get_all_on_sale_embeddings(exclude_uid=None, limit=500)
            scored = []
            for g in all_goods:
                if g['goods_id'] == goods_id:
                    continue
                emb = g.get('embedding')
                if not emb or len(emb) != 128:
                    continue
                sim = RecommendEngine.cosine_similarity(target_emb, emb)
                scored.append((sim, g))

            scored.sort(key=lambda x: x[0], reverse=True)
            result = []
            for sim, g in scored[:top_n]:
                g['similarity'] = round(sim, 4)
                g['first_image'] = GoodsFileTool.get_first_image(
                    g['seller_uid'], g['goods_id']
                )
                result.append(g)
            return result
        except Exception as e:
            current_app.logger.warning(f"相似商品查询失败: {e}")
            return []