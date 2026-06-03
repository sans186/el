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

        # ---------- AI 分析与 embedding（失败不影响发布） ----------
        ai_tags = None
        embedding = None
        if saved_paths:
            try:
                ai_tags = AITool.analyze_goods_images_structured(saved_paths)
                if ai_tags:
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
        """下架商品"""
        goods = self.goods_db.get_goods_by_id(goods_id)
        if not goods:
            raise ValueError("商品不存在")
        if goods["seller_uid"] != uid:
            raise PermissionError("只能下架自己的商品")
        self.goods_db.update_goods_status(goods_id, "off_shelf")

    def relist_goods(self, uid: int, goods_id: int) -> None:
        """重新上架商品"""
        goods = self.goods_db.get_goods_by_id(goods_id)
        if not goods:
            raise ValueError("商品不存在")
        if goods["seller_uid"] != uid:
            raise PermissionError("只能操作自己的商品")
        self.goods_db.update_goods_status(goods_id, "on_sale")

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

    def search_goods(self, keyword: str, page: int = 1,
                     per_page: int = 20) -> dict:
        """关键词搜索商品"""
        offset = (page - 1) * per_page
        like = f"%{keyword}%"

        with self.goods_db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT g.goods_id, g.seller_uid, g.title, g.description, g.price,
                           g.status, g.likes_count, g.create_time,
                           u.username, u.campus
                    FROM goods g
                    JOIN user u ON g.seller_uid = u.uid
                    WHERE g.status = 'on_sale'
                      AND (g.title LIKE %s OR g.description LIKE %s)
                    ORDER BY
                        CASE WHEN g.title LIKE %s THEN 1 ELSE 2 END,
                        g.create_time DESC
                    LIMIT %s OFFSET %s
                """, (like, like, like, per_page, offset))
                rows = cur.fetchall()

                cur.execute("""
                    SELECT COUNT(*) FROM goods g
                    WHERE g.status = 'on_sale'
                      AND (g.title LIKE %s OR g.description LIKE %s)
                """, (like, like))
                total = cur.fetchone()[0]

        goods_list = []
        for row in rows:
            goods_list.append({
                "goods_id": row[0],
                "seller_uid": row[1],
                "title": row[2],
                "description": row[3][:50] if row[3] else "",
                "price": float(row[4]) if row[4] else 0,
                "status": row[5],
                "likes_count": row[6],
                "create_time": row[7].strftime("%Y-%m-%d %H:%M:%S") if row[7] else "",
                "seller_name": row[8],
                "campus": row[9],
                "first_image": GoodsFileTool.get_first_image(row[1], row[0])
            })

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