"""
商品服务层 —— 封装商品相关的所有业务逻辑
"""

import os
import tempfile
import shutil
from datetime import datetime
from typing import List, Optional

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
        try:
            from utils.config_loader import ConfigLoader
            return ConfigLoader.get_int('upload_max_goods_images', 3)
        except Exception:
            return 3

    def _attach_first_image(self, goods_list: list) -> list:
        for g in goods_list:
            g['first_image'] = g.get('first_image') or GoodsFileTool.get_first_image(
                g['seller_uid'], g['goods_id']
            )
        return goods_list

    # ==================== AI 图片分析 ====================

    @staticmethod
    def _get_ai_strictness() -> int:
        try:
            val = int(os.environ.get("GOODS_AI_STRICTNESS", "1"))
            if val < 0:
                return 0
            if val > 2:
                return 2
            return val
        except ValueError:
            return 1

    @staticmethod
    def _validate_goods_ai_result(result: dict) -> tuple:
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

    def create_goods(self, uid: int, form: dict, files) -> int:
        title = form.get("title", "").strip()
        description = form.get("description", "").strip()
        price = form.get("price", "").strip()
        purchase_price = self._parse_optional_decimal(form.get("purchase_price"))
        images = files.getlist("images")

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

        valid_images = [img for img in images if img.filename]
        max_images = self._get_max_images()
        if not valid_images:
            raise ValueError("请至少上传一张图片")
        if len(valid_images) > max_images:
            raise ValueError(f"图片数量不能超过{max_images}张")

        goods_id = self.goods_db.add_goods(uid, title, description, price, purchase_price)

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

        ai_tags = None
        embedding = None
        if saved_paths:
            try:
                ai_tags = AITool.analyze_goods_images_structured(saved_paths)
                if ai_tags:
                    valid, reason = self._validate_goods_ai_result(ai_tags)
                    if not valid:
                        user_tool.delete_goods_images(goods_id)
                        self.goods_db.delete_goods(goods_id)
                        raise ValueError(reason)
                    desc_parts = []
                    for field in ('category', 'brand', 'condition_grade', 'ai_summary'):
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
                print(f"AI 分析或 embedding 生成失败，降级发布: {e}")

        if ai_tags:
            colors_str = ','.join(ai_tags.get('colors', [])) if ai_tags.get('colors') else None
            keywords_str = ','.join(ai_tags.get('keywords', [])) if ai_tags.get('keywords') else None
            self.goods_db.update_goods_ai_tags(
                goods_id,
                category=ai_tags.get('category'),
                brand=ai_tags.get('brand'),
                condition_grade=ai_tags.get('condition_grade'),
                colors=colors_str,
                keywords=keywords_str,
                ai_summary=ai_tags.get('ai_summary'),
                embedding=embedding
            )

        return goods_id

    def edit_goods(self, uid: int, goods_id: int, form: dict, files) -> None:
        goods = self.goods_db.get_goods_by_id(goods_id)
        if not goods:
            raise ValueError("商品不存在")
        if goods["seller_uid"] != uid:
            raise PermissionError("只能编辑自己的商品")

        title = form.get("title", "").strip()
        description = form.get("description", "").strip()
        price = form.get("price", "").strip()
        purchase_price = self._parse_optional_decimal(form.get("purchase_price"))
        images = files.getlist("images")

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

        valid_images = [img for img in images if img.filename]
        max_images = self._get_max_images()
        if len(valid_images) > max_images:
            raise ValueError(f"图片数量不能超过{max_images}张")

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
        goods = self.goods_db.get_goods_by_id(goods_id)
        if not goods:
            raise ValueError("商品不存在")
        if goods["seller_uid"] != uid:
            raise PermissionError("只能下架自己的商品")
        if goods["status"] != "on_sale":
            raise ValueError("只能下架在售商品")
        self.goods_db.update_goods_status(goods_id, "off_shelf")

    def relist_goods(self, uid: int, goods_id: int) -> None:
        goods = self.goods_db.get_goods_by_id(goods_id)
        if not goods:
            raise ValueError("商品不存在")
        if goods["seller_uid"] != uid:
            raise PermissionError("只能操作自己的商品")
        if goods["status"] != "off_shelf":
            raise ValueError("只能上架已下架的商品")
        self.goods_db.update_goods_status(goods_id, "on_sale")

    def mark_as_sold(self, uid: int, goods_id: int) -> None:
        goods = self.goods_db.get_goods_by_id(goods_id)
        if not goods:
            raise ValueError("商品不存在")
        if goods["seller_uid"] != uid:
            raise PermissionError("只能操作自己的商品")
        if goods["status"] != "on_sale":
            raise ValueError("只能标记在售商品为已售出")
        self.goods_db.update_goods_status(goods_id, "sold")

    def delete_goods(self, uid: int, goods_id: int) -> None:
        goods = self.goods_db.get_goods_by_id(goods_id)
        if not goods:
            raise ValueError("商品不存在")
        if goods["seller_uid"] != uid:
            raise PermissionError("只能删除自己的商品")
        if goods["status"] != "off_shelf":
            raise ValueError("只能删除已下架的商品，请先下架")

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
                   campus: Optional[int] = None) -> dict:
        offset = (page - 1) * per_page
        goods_list = self.goods_db.get_goods_list(
            status='on_sale', campus=campus, limit=per_page, offset=offset
        )
        total = self.goods_db.get_goods_count('on_sale', campus)

        for goods in goods_list:
            goods["first_image"] = goods.get("first_image") or GoodsFileTool.get_first_image(
                goods["seller_uid"], goods["goods_id"]
            )
            goods["is_owner"] = (goods["seller_uid"] == uid)
            desc = goods.get("description") or ""
            goods["description"] = desc[:50]

        return {"data": goods_list, "total": total}

    def recommend_goods(self, uid: int, page: int = 1, per_page: int = None,
                        campus: Optional[int] = None) -> list:
        if per_page is None:
            per_page = RECOMMEND_CONFIG.get('market_page_size', 20)

        goods_list = self.recommend_engine.recommend_for_market(
            uid, page=page, per_page=per_page, campus=campus, exclude_uid=None
        )

        for goods in goods_list:
            goods["first_image"] = goods.get("first_image") or GoodsFileTool.get_first_image(
                goods["seller_uid"], goods["goods_id"]
            )
            goods["is_owner"] = (goods["seller_uid"] == uid)
            desc = goods.get("description") or ""
            goods["description"] = desc[:50]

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

        for goods in result:
            goods["first_image"] = GoodsFileTool.get_first_image(
                goods["seller_uid"], goods["goods_id"]
            )
            desc = goods.get("description") or ""
            goods["description"] = desc[:50]

        return result

    def my_goods(self, uid: int, status: Optional[str] = None,
                 page: int = 1, per_page: int = 20) -> list:
        offset = (page - 1) * per_page
        goods_list = self.goods_db.get_user_goods(uid, status, per_page, offset)
        self._attach_first_image(goods_list)
        for g in goods_list:
            g['description'] = (g.get('description') or '')[:50]
        return goods_list

    def my_wanted_goods(self, uid: int, page: int = 1, per_page: int = 20) -> list:
        offset = (page - 1) * per_page
        goods_list = self.goods_db.get_user_wanted_goods(uid, per_page, offset)
        self._attach_first_image(goods_list)
        for g in goods_list:
            g['description'] = (g.get('description') or '')[:50]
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
                print(f"保存搜索历史失败: {e}")

    def clear_search_history(self, uid: int) -> None:
        self.goods_db.clear_user_search_history(uid)

    # ==================== 搜索（重写，高性能） ====================
    def search_goods(self, keyword: str, uid: int, page: int = 1,
                     per_page: int = 20) -> dict:
        """关键词搜索 + 推荐排序（批量优化版）"""
        import math

        # 1. 从数据库获取候选集（限制最多 500 条，按相关度排序）
        #    embedding 已在 DB 层预解析为 list，first_image 已包含在查询结果中
        candidates = self.goods_db.search_goods_by_keyword(keyword, limit=500)
        if not candidates:
            return {"data": [], "total": 0, "keyword": keyword}

        total = len(candidates)

        # 2. 准备推荐引擎所需数据（一次性查询）
        engine = self.recommend_engine
        user_vec = engine.user_interest_vector(uid)
        user_campus = engine._get_user_campus(uid)

        # 3. 批量预加载协同相似度（一次 DB 查询替代 N 次单条查询）
        collab_sims = {}
        if RECOMMEND_CONFIG.get('use_collaborative'):
            wanted_ids = self.goods_db.get_user_wanted_goods_ids(uid)
            if wanted_ids:
                seed_id = wanted_ids[0]
                candidate_ids = [g['goods_id'] for g in candidates]
                try:
                    collab_sims = self.goods_db.get_collaborative_similarities_batch(seed_id, candidate_ids)
                except Exception:
                    pass  # goods_similarity 表不存在时降级，不影响搜索

        # 归一化准备
        max_wants = max((g.get('likes_count', 0) for g in candidates), default=1) or 1
        now = datetime.now()

        # 4. 计算分数（纯 CPU，无 DB 调用）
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
            rec_score = total_sim + campus_weight * campus_bonus + want_weight * want_score + time_decay * time_score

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
            # 优先使用 DB 中的 first_image 列，fallback 到文件系统扫描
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
            print(f"记录浏览失败: {e}")

        return goods

    # ==================== 相似商品 ====================

    def _get_similar_goods(self, goods_id: int, uid: int, top_n: int = 4) -> list:
        try:
            target_emb = self.goods_db.get_goods_embedding(goods_id)
            if not target_emb:
                return []

            all_goods = self.goods_db.get_all_on_sale_embeddings(exclude_uid=None)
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
            print(f"相似商品查询失败: {e}")
            return []