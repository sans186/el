"""
商品服务层 —— 封装商品相关的所有业务逻辑
"""

import json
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
        """解析可选的小数字段，空字符串返回 None"""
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
        """获取最大上传图片数量配置"""
        try:
            from utils.config_loader import ConfigLoader
            return ConfigLoader.get_int('upload_max_goods_images', 3)
        except Exception:
            return 3

    def _attach_first_image(self, goods_list: list) -> list:
        """为商品列表附加首张图片 URL"""
        for g in goods_list:
            g['first_image'] = GoodsFileTool.get_first_image(
                g['seller_uid'], g['goods_id']
            )
        return goods_list

    # ==================== AI 图片分析 ====================

    @staticmethod
    def _get_ai_strictness() -> int:
        """读取 AI 严格程度：0=关闭, 1=中等(默认), 2=严格，由环境变量 GOODS_AI_STRICTNESS 控制"""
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
        """
        校验 AI 分析结果是否为合法二手商品。
        返回 (is_valid: bool, reject_reason: str | None)
        """
        if not result:
            return False, "AI 分析失败，请重试"

        strictness = GoodsService._get_ai_strictness()
        if strictness == 0:
            return True, None

        is_goods = result.get("is_goods")
        category = result.get("category", "")

        # 中等及以上：AI 明确标记为非商品则拒绝
        if strictness >= 1 and is_goods is False:
            return False, "图片识别为非二手商品，请上传真实的商品照片"

        # 严格模式：类别无法归类或 is_goods 缺失也拒绝
        if strictness >= 2:
            if is_goods is None:
                return False, "AI 无法确定图片是否为商品，请重新拍摄上传"
            if category == "其他":
                return False, "无法识别商品类别，请上传更清晰的商品照片"

        return True, None

    def analyze_images(self, files) -> dict:
        """
        AI 结构化分析商品图片
        返回结构化 dict，失败抛出异常
        """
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
        """
        发布商品
        返回 goods_id，失败抛出异常
        """
        title = form.get("title", "").strip()
        description = form.get("description", "").strip()
        price = form.get("price", "").strip()
        purchase_price = self._parse_optional_decimal(form.get("purchase_price"))
        images = files.getlist("images")

        # ---------- 参数校验 ----------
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

        # ---------- 插入数据库 ----------
        goods_id = self.goods_db.add_goods(uid, title, description, price, purchase_price)

        # ---------- 保存图片 ----------
        user_tool = User_tool(uid)
        user_tool.ensure_upload_dirs()
        saved_paths = []
        if valid_images:
            try:
                saved_paths = user_tool.insert_goods_images(goods_id, valid_images)
            except Exception as e:
                # 图片保存失败 → 补偿删除商品记录
                self.goods_db.delete_goods(goods_id)
                raise ValueError(f"图片保存失败: {str(e)}")

        # ---------- AI 分析与 embedding ----------
        ai_tags = None
        embedding = None
        if saved_paths:
            try:
                ai_tags = AITool.analyze_goods_images_structured(saved_paths)
                if ai_tags:
                    # 校验是否为合法二手商品（严格模式下拒绝非商品图片）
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
                raise  # 校验失败直接抛出，不降级
            except Exception as e:
                print(f"AI 分析或 embedding 生成失败，降级发布: {e}")

        # ---------- 更新 AI 标签 ----------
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
        """编辑商品，失败抛出异常"""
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

        # 更新数据库
        self.goods_db.update_goods_info(goods_id, title, description, price, purchase_price)

        # 图片处理：有上传则全量替换
        if valid_images:
            user_tool = User_tool(uid)
            user_tool.delete_goods_images(goods_id)
            user_tool.insert_goods_images(goods_id, valid_images)

    def off_shelf_goods(self, uid: int, goods_id: int) -> None:
        """下架商品（仅限在售商品）"""
        goods = self.goods_db.get_goods_by_id(goods_id)
        if not goods:
            raise ValueError("商品不存在")
        if goods["seller_uid"] != uid:
            raise PermissionError("只能下架自己的商品")
        if goods["status"] != "on_sale":
            raise ValueError("只能下架在售商品")
        self.goods_db.update_goods_status(goods_id, "off_shelf")

    def relist_goods(self, uid: int, goods_id: int) -> None:
        """重新上架商品（仅限已下架的商品）"""
        goods = self.goods_db.get_goods_by_id(goods_id)
        if not goods:
            raise ValueError("商品不存在")
        if goods["seller_uid"] != uid:
            raise PermissionError("只能操作自己的商品")
        if goods["status"] != "off_shelf":
            raise ValueError("只能上架已下架的商品")
        self.goods_db.update_goods_status(goods_id, "on_sale")

    def mark_as_sold(self, uid: int, goods_id: int) -> None:
        """标记商品为已售出（仅限在售商品）"""
        goods = self.goods_db.get_goods_by_id(goods_id)
        if not goods:
            raise ValueError("商品不存在")
        if goods["seller_uid"] != uid:
            raise PermissionError("只能操作自己的商品")
        if goods["status"] != "on_sale":
            raise ValueError("只能标记在售商品为已售出")
        self.goods_db.update_goods_status(goods_id, "sold")

    def delete_goods(self, uid: int, goods_id: int) -> None:
        """永久删除商品（仅限已下架）"""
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
        """
        标记想要商品，返回是否首次标记（True=新增，False=已存在）
        """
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
        """商品分页列表（按时间倒序）"""
        offset = (page - 1) * per_page
        goods_list = self.goods_db.get_goods_list(
            status='on_sale', campus=campus, limit=per_page, offset=offset
        )
        total = self.goods_db.get_goods_count('on_sale', campus)

        for goods in goods_list:
            goods["first_image"] = GoodsFileTool.get_first_image(
                goods["seller_uid"], goods["goods_id"]
            )
            goods["is_owner"] = (goods["seller_uid"] == uid)
            desc = goods.get("description") or ""
            goods["description"] = desc[:50]

        return {"data": goods_list, "total": total}

    def recommend_goods(self, uid: int, page: int = 1, per_page: int = None,
                        campus: Optional[int] = None) -> list:
        """推荐排序的商品分页列表"""
        if per_page is None:
            per_page = RECOMMEND_CONFIG.get('market_page_size', 20)

        goods_list = self.recommend_engine.recommend_for_market(
            uid, page=page, per_page=per_page, campus=campus, exclude_uid=None
        )

        for goods in goods_list:
            goods["first_image"] = GoodsFileTool.get_first_image(
                goods["seller_uid"], goods["goods_id"]
            )
            goods["is_owner"] = (goods["seller_uid"] == uid)
            desc = goods.get("description") or ""
            goods["description"] = desc[:50]

        return goods_list

    def hybrid_recommend(self, uid: int, page: int = 1, per_page: int = 20,
                         campus: Optional[int] = None) -> list:
        """混合推荐：个性化 + 热门"""
        personal = self.recommend_engine.recommend_for_market(
            uid, page=1, per_page=per_page, campus=campus
        )
        hot_goods = self.goods_db.get_goods_list(
            status='on_sale', campus=campus, limit=per_page, offset=0
        )
        hot_goods.sort(key=lambda x: x.get('likes_count', 0), reverse=True)

        # 合并去重
        seen_ids = {g['goods_id'] for g in personal}
        for g in hot_goods:
            if g['goods_id'] not in seen_ids:
                personal.append(g)

        # 分页截取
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
        """我的商品列表"""
        offset = (page - 1) * per_page
        goods_list = self.goods_db.get_user_goods(uid, status, per_page, offset)
        self._attach_first_image(goods_list)
        for g in goods_list:
            g['description'] = (g.get('description') or '')[:50]
        return goods_list

    def my_wanted_goods(self, uid: int, page: int = 1, per_page: int = 20) -> list:
        """我想要的商品列表"""
        offset = (page - 1) * per_page
        goods_list = self.goods_db.get_user_wanted_goods(uid, per_page, offset)
        self._attach_first_image(goods_list)
        for g in goods_list:
            g['description'] = (g.get('description') or '')[:50]
        return goods_list

    # ==================== 搜索建议 ====================

    def get_search_suggestions(self, uid: int, limit: int = 10) -> dict:
        """获取搜索建议：热门搜索 + 用户历史搜索"""
        hot_keywords = self.goods_db.get_hot_keywords(limit=min(limit, 10))
        history = self.goods_db.get_user_search_history(uid, limit=min(limit, 10))
        return {
            "hot": [h["keyword"] for h in hot_keywords],
            "history": history
        }

    def save_search_history(self, uid: int, keyword: str) -> None:
        """保存搜索记录"""
        if keyword and keyword.strip():
            try:
                self.goods_db.save_search_history(uid, keyword.strip())
            except Exception as e:
                print(f"保存搜索历史失败: {e}")

    def clear_search_history(self, uid: int) -> None:
        """清空搜索历史"""
        self.goods_db.clear_user_search_history(uid)

    def search_goods(self, keyword: str, uid: int, page: int = 1,
                     per_page: int = 20) -> dict:
        """关键词搜索 + 推荐排序：
        1. 先按关键词过滤在售商品
        2. 对过滤结果用推荐引擎打分排序（内容相似度 + 协同过滤 + 校区 + 热度 + 时间新鲜度）
        3. 标题命中加权，确保标题匹配优先于仅描述匹配
        """
        import math
        like = f"%{keyword}%"

        # ── 1. 查出所有匹配商品（含 embedding） ──
        with self.goods_db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT g.goods_id, g.seller_uid, g.title, g.description, g.price,
                           g.purchase_price, g.status, g.likes_count, g.create_time,
                           g.embedding, u.username, u.campus
                    FROM goods g
                    JOIN user u ON g.seller_uid = u.uid
                    WHERE g.status = 'on_sale'
                      AND (g.title LIKE %s OR g.description LIKE %s)
                """, (like, like))
                all_rows = cur.fetchall()

        if not all_rows:
            return {"data": [], "total": 0, "keyword": keyword}

        def _get(row, idx, name):
            try:
                return row[name]
            except (KeyError, TypeError):
                return row[idx]

        def _parse_ct(ct):
            if ct is None:
                return "", None
            if hasattr(ct, 'strftime'):
                return ct.strftime("%Y-%m-%d %H:%M:%S"), ct
            s = str(ct)[:19]
            return s, s

        # ── 2. 解析匹配商品 ──
        matched = []
        keyword_lower = keyword.lower()
        for row in all_rows:
            title = _get(row, 2, 'title') or ""
            desc = _get(row, 3, 'description') or ""
            title_match = keyword_lower in title.lower()
            ct_str, ct_val = _parse_ct(_get(row, 8, 'create_time'))
            emb_raw = _get(row, 9, 'embedding')
            embedding = None
            if emb_raw:
                if isinstance(emb_raw, str):
                    try:
                        embedding = json.loads(emb_raw)
                    except (json.JSONDecodeError, TypeError):
                        pass
                elif isinstance(emb_raw, list):
                    embedding = emb_raw

            matched.append({
                "goods_id": _get(row, 0, 'goods_id'),
                "seller_uid": _get(row, 1, 'seller_uid'),
                "title": title,
                "description": desc[:50],
                "price": float(_get(row, 4, 'price')) if _get(row, 4, 'price') else 0,
                "purchase_price": float(_get(row, 5, 'purchase_price')) if _get(row, 5, 'purchase_price') else None,
                "status": _get(row, 6, 'status'),
                "likes_count": _get(row, 7, 'likes_count') or 0,
                "create_time": ct_str,
                "_ct_val": ct_val,
                "seller_name": _get(row, 10, 'username'),
                "campus": int(_get(row, 11, 'campus')) if _get(row, 11, 'campus') is not None else None,
                "embedding": embedding,
                "title_match": title_match,
            })

        total = len(matched)

        # ── 3. 推荐引擎打分 ──
        engine = self.recommend_engine
        user_vec = engine.user_interest_vector(uid)

        # 归一化准备
        max_wants = max((g['likes_count'] for g in matched), default=1) or 1
        now = datetime.now()
        user_campus = engine._get_user_campus(uid)

        scored = []
        for g in matched:
            # 内容相似度
            content_sim = engine.cosine_similarity(user_vec, g['embedding']) if user_vec and g['embedding'] else 0.0

            # 协同相似度
            collab_sim = 0.0
            if RECOMMEND_CONFIG.get('use_collaborative'):
                wanted_ids = self.goods_db.get_user_wanted_goods_ids(uid)
                if wanted_ids:
                    collab_sim = engine.get_collaborative_similarity(wanted_ids[0], g['goods_id'])

            # 混合相似度
            alpha = RECOMMEND_CONFIG.get('content_weight', 0.7)
            beta = RECOMMEND_CONFIG.get('collaborative_weight', 0.3)
            total_sim = (alpha * content_sim + beta * collab_sim) / (alpha + beta) if (alpha + beta) > 0 else 0.0

            # 校区加成
            campus_bonus = 1.0 if (user_campus is not None and g['campus'] == user_campus) else 0.0

            # 想要数归一化
            want_score = g['likes_count'] / max_wants

            # 时间新鲜度
            ct_val = g.pop('_ct_val', None)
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

            # 关键词相关性加权：标题命中 > 仅描述命中
            keyword_bonus = 0.3 if g['title_match'] else 0.0

            final_score = rec_score + keyword_bonus
            scored.append((final_score, total_sim, g))

        # ── 4. 排序 + 分页 ──
        scored.sort(key=lambda x: x[0], reverse=True)
        offset = (page - 1) * per_page
        page_items = scored[offset:offset + per_page]

        goods_list = []
        for final_score, sim, g in page_items:
            g['similarity'] = round(sim, 4)
            g['score'] = round(final_score, 4)
            g['first_image'] = GoodsFileTool.get_first_image(g['seller_uid'], g['goods_id'])
            goods_list.append(g)

        return {"data": goods_list, "total": total, "keyword": keyword}

    # ==================== 详情 ====================

    def detail_goods(self, uid: int, goods_id: int) -> Optional[dict]:
        """商品详情"""
        goods = self.goods_db.get_goods_by_id(goods_id)
        if not goods:
            return None

        seller_uid = goods["seller_uid"]
        user_tool = User_tool(seller_uid)
        goods["images"] = user_tool.get_goods_all_images(goods_id)
        goods["is_wanted"] = self.goods_db.check_user_wanted(uid, goods_id)
        goods["is_owner"] = (uid == seller_uid)
        goods["similar_goods"] = self._get_similar_goods(goods_id, uid, top_n=4)

        # 记录浏览行为（异步，不影响主流程）
        try:
            self.goods_db.log_user_goods_action(uid, goods_id, 'view')
        except Exception as e:
            print(f"记录浏览失败: {e}")

        return goods

    # ==================== 相似商品 ====================

    def _get_similar_goods(self, goods_id: int, uid: int, top_n: int = 4) -> list:
        """基于当前商品向量推荐相似商品"""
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