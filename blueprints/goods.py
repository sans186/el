import os
import shutil
import tempfile
from functools import wraps

from flask import Blueprint, request, session, jsonify, render_template

from SQL.Goods_SQL import Goods
from src.tools.ai_tool import AITool
from src.tools.File_tool import GoodsFileTool
from src.tools.user_tool import User_tool
from src.tools.recommend import RecommendEngine, RECOMMEND_CONFIG

# ============================================================
# 常量定义
# ============================================================
MAX_GOODS_IMAGES = 3  # 商品图片最大上传数量

goods_bp = Blueprint("goods", __name__)
goods_db = Goods()
recommend_engine = RecommendEngine(goods_db)


# ============================================================
# 工具函数
# ============================================================
def _parse_optional_decimal(value):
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


def _get_similar_goods(goods_id, uid, top_n=4):
    """基于当前商品向量推荐相似商品"""
    try:
        target_emb = goods_db.get_goods_embedding(goods_id)
        if not target_emb or len(target_emb) != 128:
            return []
        all_goods = goods_db.get_all_on_sale_embeddings(exclude_uid=None)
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

# 登录验证装饰器
def required_login(func):
    """API 登录验证装饰器，未登录返回 401 JSON"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get("login") or not session.get("uid"):
            return jsonify({"code": -1, "message": "请先登录"}), 401
        return func(*args, **kwargs)
    return wrapper

# 页面路由
@goods_bp.route("/page")
def goods_page():
    """二手市场页面"""
    return render_template('goods/index.html', active_tab='goods', default_route='market')


# ============================================================
# AI 图片分析  POST /goods/ai_analyze
# ============================================================
@goods_bp.route("/ai_analyze", methods=["POST"])
@required_login
def ai_analyze():
    """上传图片进行 AI 结构化分析，分析完成后删除临时图片"""
    images = request.files.getlist("images")
    valid_images = [img for img in images if img and img.filename]

    if not valid_images:
        return jsonify({"code": -1, "message": "请上传至少一张图片"})
    if len(valid_images) > MAX_GOODS_IMAGES:
        return jsonify({"code": -1, "message": f"图片数量不能超过{MAX_GOODS_IMAGES}张"})

    tmp_dir = None
    try:
        tmp_dir = tempfile.mkdtemp(prefix="goods_ai_")
        saved_paths = []
        for img in valid_images:
            img_path = os.path.join(tmp_dir, img.filename)
            img.save(img_path)
            saved_paths.append(img_path)

        result = AITool.analyze_images_structured(saved_paths)
        if not result:
            return jsonify({"code": -1, "message": "AI 分析失败，请重试"})

        return jsonify({"code": 0, "data": result})

    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})

    finally:
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)


# ============================================================
# 1. 发布商品  POST /goods/create
# ============================================================
@goods_bp.route("/create", methods=["POST"])
@required_login
def create_goods():
    """发布新商品"""
    try:
        uid = session.get("uid")
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        price = request.form.get("price", "").strip()
        purchase_price = _parse_optional_decimal(request.form.get("purchase_price"))
        images = request.files.getlist("images")

        # 参数校验（必须在写入数据库之前）
        if not title:
            return jsonify({"code": -1, "message": "商品标题不能为空"})
        if not price:
            return jsonify({"code": -1, "message": "商品价格不能为空"})
        try:
            price_val = float(price)
            if price_val < 0:
                return jsonify({"code": -1, "message": "商品价格不能为负数"})
        except ValueError:
            return jsonify({"code": -1, "message": "商品价格格式不正确"})

        # 图片数量校验
        valid_images = [img for img in images if img and img.filename]
        if len(valid_images) > MAX_GOODS_IMAGES:
            return jsonify({"code": -1, "message": f"图片数量不能超过{MAX_GOODS_IMAGES}张"})

        # 1. 写入数据库
        goods_id = GoodsFileTool.get_next_global_goods_id()
        goods_db.add_goods(uid, title, description, price, purchase_price, goods_id=goods_id)

        # 2. 保存图片到最终目录，获取已保存路径
        user_tool = User_tool(uid)
        user_tool.ensure_upload_dirs()
        saved_paths = []
        if valid_images:
            try:
                saved_paths = user_tool.insert_goods_images(goods_id, valid_images)
            except Exception:
                user_tool.delete_goods_images(goods_id)
                raise

        # 3. AI 分析图片 + 生成 embedding（失败不阻塞发布）
        ai_tags = None
        embedding = None
        if saved_paths:
            try:
                ai_tags = AITool.analyze_goods_images_structured(saved_paths)
                if ai_tags:
                    desc_parts = []
                    if ai_tags.get('category'):
                        desc_parts.append(f"category: {ai_tags['category']}")
                    if ai_tags.get('brand'):
                        desc_parts.append(f"brand: {ai_tags['brand']}")
                    if ai_tags.get('condition_grade'):
                        desc_parts.append(f"condition: {ai_tags['condition_grade']}")
                    colors = ai_tags.get('colors', [])
                    if colors:
                        desc_parts.append(f"colors: {', '.join(colors)}")
                    keywords = ai_tags.get('keywords', [])
                    if keywords:
                        desc_parts.append(f"keywords: {', '.join(keywords)}")
                    if ai_tags.get('ai_summary'):
                        desc_parts.append(f"summary: {ai_tags['ai_summary']}")
                    goods_text = ", ".join(desc_parts)
                    embedding = AITool.generate_embedding(goods_text)
            except Exception as e:
                print(f"AI 分析或 embedding 生成失败，降级发布: {e}")

        # 4. 写入 AI 标签和向量
        if ai_tags:
            colors_str = ','.join(ai_tags.get('colors', [])) if ai_tags.get('colors') else None
            keywords_str = ','.join(ai_tags.get('keywords', [])) if ai_tags.get('keywords') else None
            goods_db.update_goods_ai_tags(
                goods_id,
                category=ai_tags.get('category'),
                brand=ai_tags.get('brand'),
                condition_grade=ai_tags.get('condition_grade'),
                colors=colors_str,
                keywords=keywords_str,
                ai_summary=ai_tags.get('ai_summary'),
                embedding=embedding
            )

        return jsonify({"code": 0, "message": "发布成功", "goods_id": goods_id})

    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


# ============================================================
# 2. 编辑商品  PUT /goods/<int:goods_id>
# ============================================================
@goods_bp.route("/<int:goods_id>", methods=["PUT"])
@required_login
def edit_goods(goods_id):
    """编辑商品信息"""
    try:
        uid = session.get("uid")

        goods = goods_db.get_goods_by_id(goods_id)
        if not goods:
            return jsonify({"code": -1, "message": "商品不存在"})
        if goods["seller_uid"] != uid:
            return jsonify({"code": -1, "message": "只能编辑自己的商品"})

        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        price = request.form.get("price", "").strip()
        purchase_price = _parse_optional_decimal(request.form.get("purchase_price"))
        images = request.files.getlist("images")

        # 参数校验
        if not title:
            return jsonify({"code": -1, "message": "商品标题不能为空"})
        if not price:
            return jsonify({"code": -1, "message": "商品价格不能为空"})
        try:
            price_val = float(price)
            if price_val < 0:
                return jsonify({"code": -1, "message": "商品价格不能为负数"})
        except ValueError:
            return jsonify({"code": -1, "message": "商品价格格式不正确"})

        valid_images = [img for img in images if img and img.filename]
        if len(valid_images) > MAX_GOODS_IMAGES:
            return jsonify({"code": -1, "message": f"图片数量不能超过{MAX_GOODS_IMAGES}张"})

        # 更新数据库
        goods_db.update_goods_info(goods_id, title, description, price, purchase_price)

        # 图片处理：有上传则全量替换
        if valid_images:
            user_tool = User_tool(uid)
            user_tool.delete_goods_images(goods_id)
            user_tool.insert_goods_images(goods_id, valid_images)

        return jsonify({"code": 0, "message": "编辑成功"})

    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


# ============================================================
# 3. 下架商品  POST /goods/<int:goods_id>/off_shelf
# ============================================================
@goods_bp.route("/<int:goods_id>/off_shelf", methods=["POST"])
@required_login
def off_shelf_goods(goods_id):
    """下架商品"""
    try:
        uid = session.get("uid")

        goods = goods_db.get_goods_by_id(goods_id)
        if not goods:
            return jsonify({"code": -1, "message": "商品不存在"})
        if goods["seller_uid"] != uid:
            return jsonify({"code": -1, "message": "只能下架自己的商品"})

        goods_db.update_goods_status(goods_id, "off_shelf")

        return jsonify({"code": 0, "message": "下架成功"})

    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


# ============================================================
# 重新上架  POST /goods/<int:goods_id>/relist
# ============================================================
@goods_bp.route("/<int:goods_id>/relist", methods=["POST"])
@required_login
def relist_goods(goods_id):
    """将下架商品重新上架"""
    try:
        uid = session.get("uid")

        goods = goods_db.get_goods_by_id(goods_id)
        if not goods:
            return jsonify({"code": -1, "message": "商品不存在"})
        if goods["seller_uid"] != uid:
            return jsonify({"code": -1, "message": "只能操作自己的商品"})

        goods_db.update_goods_status(goods_id, "on_sale")

        return jsonify({"code": 0, "message": "上架成功"})

    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


# ============================================================
# 删除商品（硬删除）  POST /goods/<int:goods_id>/delete
# ============================================================
@goods_bp.route("/<int:goods_id>/delete", methods=["POST"])
@required_login
def delete_goods(goods_id):
    """永久删除商品（仅限已下架的商品，删除数据库记录和图片）"""
    try:
        uid = session.get("uid")

        goods = goods_db.get_goods_by_id(goods_id)
        if not goods:
            return jsonify({"code": -1, "message": "商品不存在"})
        if goods["seller_uid"] != uid:
            return jsonify({"code": -1, "message": "只能删除自己的商品"})
        if goods["status"] != "off_shelf":
            return jsonify({"code": -1, "message": "只能删除已下架的商品，请先下架"})

        user_tool = User_tool(uid)
        user_tool.delete_goods_images(goods_id)

        goods_db.delete_goods(goods_id)

        return jsonify({"code": 0, "message": "删除成功"})

    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


# ============================================================
# 想要商品  POST /goods/<int:goods_id>/want
# ============================================================
@goods_bp.route("/<int:goods_id>/want", methods=["POST"])
@required_login
def want_goods(goods_id):
    """标记想要该商品，自增喜欢数"""
    try:
        uid = session.get("uid")

        goods = goods_db.get_goods_by_id(goods_id)
        if not goods:
            return jsonify({"code": -1, "message": "商品不存在"})
        if goods["seller_uid"] == uid:
            return jsonify({"code": -1, "message": "不能想要自己的商品"})

        # 幂等：已想要则提示
        already = goods_db.check_user_wanted(uid, goods_id)
        if already:
            return jsonify({"code": 0, "message": "已标记过想要", "already": True})

        goods_db.increment_likes(goods_id)
        goods_db.add_wanted_goods(uid, goods_id)
        goods_db.log_user_goods_action(uid, goods_id, 'want')

        return jsonify({"code": 0, "message": "已标记想要"})

    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


# ============================================================
# 4. 商品列表  GET /goods/list
# ============================================================
@goods_bp.route("/list", methods=["GET"])
@required_login
def list_goods():
    """商品分页列表（推荐排序），支持校区筛选"""
    try:
        uid = session.get("uid")
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 20, type=int)
        campus = request.args.get("campus", type=int)

        if page < 1:
            page = 1
        if per_page < 1 or per_page > 100:
            per_page = 20

        goods_list = recommend_engine.recommend_for_market(
            uid, page=page, per_page=per_page, campus=campus
        )
        total = goods_db.get_goods_count('on_sale', campus)

        for goods in goods_list:
            goods["first_image"] = GoodsFileTool.get_first_image(
                goods["seller_uid"], goods["goods_id"]
            )
            desc = goods.get("description") or ""
            goods["description"] = desc[:50]

        return jsonify({
            "code": 0,
            "message": "查询成功",
            "data": goods_list,
            "total": total
        })

    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


# ============================================================
# 4b. 推荐商品列表  GET /goods/recommend
# ============================================================
@goods_bp.route("/recommend", methods=["GET"])
@required_login
def recommend_goods():
    """推荐排序的商品分页列表"""
    try:
        uid = session.get("uid")
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", RECOMMEND_CONFIG['market_page_size'], type=int)
        campus = request.args.get("campus", type=int)

        if page < 1:
            page = 1
        if per_page < 1 or per_page > 100:
            per_page = RECOMMEND_CONFIG['market_page_size']

        goods_list = recommend_engine.recommend_for_market(
            uid, page=page, per_page=per_page, campus=campus
        )

        for goods in goods_list:
            goods["first_image"] = GoodsFileTool.get_first_image(
                goods["seller_uid"], goods["goods_id"]
            )
            desc = goods.get("description") or ""
            goods["description"] = desc[:50]

        return jsonify({
            "code": 0,
            "message": "查询成功",
            "data": goods_list
        })

    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


# ============================================================
# 5. 商品详情  GET /goods/<int:goods_id>
# ============================================================
@goods_bp.route("/<int:goods_id>", methods=["GET"])
@required_login
def detail_goods(goods_id):
    """商品详情"""
    try:
        goods = goods_db.get_goods_by_id(goods_id)
        if not goods:
            return jsonify({"code": -1, "message": "商品不存在"})

        seller_uid = goods["seller_uid"]
        user_tool = User_tool(seller_uid)
        goods["images"] = user_tool.get_goods_all_images(goods_id)

        # 当前用户是否已想要
        uid = session.get("uid")
        goods["is_wanted"] = goods_db.check_user_wanted(uid, goods_id)
        goods["is_owner"] = (uid == seller_uid)

        # 相似商品推荐（基于当前商品向量）
        goods["similar_goods"] = _get_similar_goods(goods_id, uid, top_n=4)

        return jsonify({"code": 0, "message": "查询成功", "data": goods})

    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


# ============================================================
# 6. 我的商品  GET /goods/my
# ============================================================
@goods_bp.route("/my", methods=["GET"])
@required_login
def my_goods():
    """获取当前用户的商品列表"""
    try:
        uid = session.get("uid")
        status = request.args.get("status")
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 20, type=int)

        if page < 1:
            page = 1
        if per_page < 1 or per_page > 100:
            per_page = 20

        offset = (page - 1) * per_page
        goods_list = goods_db.get_user_goods(uid, status, per_page, offset)

        for goods in goods_list:
            goods["first_image"] = GoodsFileTool.get_first_image(
                goods["seller_uid"], goods["goods_id"]
            )
            desc = goods.get("description") or ""
            goods["description"] = desc[:50]

        return jsonify({
            "code": 0,
            "message": "查询成功",
            "data": goods_list
        })

    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


# ============================================================
# 7. 我想要的商品  GET /goods/my/wanted
# ============================================================
@goods_bp.route("/my/wanted", methods=["GET"])
@required_login
def my_wanted_goods():
    """获取当前用户标记想要的商品列表"""
    try:
        uid = session.get("uid")
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 20, type=int)

        if page < 1:
            page = 1
        if per_page < 1 or per_page > 100:
            per_page = 20

        offset = (page - 1) * per_page
        goods_list = goods_db.get_user_wanted_goods(uid, per_page, offset)

        for goods in goods_list:
            goods["first_image"] = GoodsFileTool.get_first_image(
                goods["seller_uid"], goods["goods_id"]
            )
            desc = goods.get("description") or ""
            goods["description"] = desc[:50]

        return jsonify({
            "code": 0,
            "message": "查询成功",
            "data": goods_list
        })

    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


# ============================================================
# 预留：搜索商品  GET /goods/search
# ============================================================
# 后续实现关键词搜索功能


# ============================================================
# 预留：下单  POST /goods/<int:goods_id>/order
# ============================================================
# 后续实现下单购买功能
