from functools import wraps

from flask import Blueprint, request, session, jsonify, render_template

from SQL.Goods_SQL import Goods
from src.tools.user_tool import User_tool

# ============================================================
# 常量定义
# ============================================================
MAX_GOODS_IMAGES = 3  # 商品图片最大上传数量，方便后期修改

goods_bp = Blueprint("goods", __name__)
goods_db = Goods()


# ============================================================
# 登录验证装饰器（API 版，返回 JSON 401）
# ============================================================
def api_login_required(func):
    """API 登录验证装饰器，未登录返回 401 JSON"""

    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get("login") or not session.get("uid"):
            return jsonify({"code": -1, "message": "请先登录"}), 401
        return func(*args, **kwargs)

    return wrapper


# ============================================================
# 页面路由
# ============================================================
@goods_bp.route("/page")
def goods_page():
    """二手市场页面"""
    return render_template('goods.html', active_tab='goods', default_route='market')


# ============================================================
# 1. 发布商品  POST /goods/create
# ============================================================
@goods_bp.route("/create", methods=["POST"])
@api_login_required
def create_goods():
    """发布新商品"""
    try:
        uid = session.get("uid")
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        price = request.form.get("price", "").strip()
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

        # 图片数量校验
        valid_images = [img for img in images if img and img.filename]
        if len(valid_images) > MAX_GOODS_IMAGES:
            return jsonify({"code": -1, "message": f"图片数量不能超过{MAX_GOODS_IMAGES}张"})

        # 写入数据库
        goods_id = goods_db.add_goods(uid, title, description, price)

        # 保存图片
        user_tool = User_tool(uid)
        if valid_images:
            user_tool.insert_goods_images(goods_id, valid_images)

        return jsonify({"code": 0, "message": "发布成功", "goods_id": goods_id})

    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


# ============================================================
# 2. 编辑商品  PUT /goods/<int:goods_id>
# ============================================================
@goods_bp.route("/<int:goods_id>", methods=["PUT"])
@api_login_required
def edit_goods(goods_id):
    """编辑商品信息"""
    try:
        uid = session.get("uid")

        # 查询商品，校验所有权
        goods = goods_db.get_goods_by_id(goods_id)
        if not goods:
            return jsonify({"code": -1, "message": "商品不存在"})
        if goods["seller_uid"] != uid:
            return jsonify({"code": -1, "message": "只能编辑自己的商品"})

        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        price = request.form.get("price", "").strip()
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

        # 图片数量校验
        valid_images = [img for img in images if img and img.filename]
        if len(valid_images) > MAX_GOODS_IMAGES:
            return jsonify({"code": -1, "message": f"图片数量不能超过{MAX_GOODS_IMAGES}张"})

        # 更新数据库
        goods_db.update_goods_info(goods_id, title, description, price)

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
@api_login_required
def off_shelf_goods(goods_id):
    """下架商品"""
    try:
        uid = session.get("uid")

        # 查询商品，校验所有权
        goods = goods_db.get_goods_by_id(goods_id)
        if not goods:
            return jsonify({"code": -1, "message": "商品不存在"})
        if goods["seller_uid"] != uid:
            return jsonify({"code": -1, "message": "只能下架自己的商品"})

        # 更新状态为下架
        goods_db.update_goods_status(goods_id, "off_shelf")

        # 删除图片目录
        user_tool = User_tool(uid)
        user_tool.delete_goods_images(goods_id)

        return jsonify({"code": 0, "message": "下架成功"})

    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


# ============================================================
# 4. 商品列表  GET /goods/list
# ============================================================
@goods_bp.route("/list", methods=["GET"])
@api_login_required
def list_goods():
    """商品分页列表"""
    try:
        status = request.args.get("status", "on_sale")
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 20, type=int)

        if page < 1:
            page = 1
        if per_page < 1 or per_page > 100:
            per_page = 20

        offset = (page - 1) * per_page
        goods_list = goods_db.get_goods_list(status, per_page, offset)

        # 为每个商品附加第一张图片 URL 和截断描述
        for goods in goods_list:
            seller_uid = goods["seller_uid"]
            goods_id = goods["goods_id"]
            user_tool = User_tool(seller_uid)
            goods["first_image"] = user_tool.get_goods_first_image(goods_id)

            # 描述截断 50 字
            desc = goods.get("description") or ""
            goods["description"] = desc[:50]

        return jsonify({"code": 0, "message": "查询成功", "data": goods_list})

    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


# ============================================================
# 5. 商品详情  GET /goods/<int:goods_id>
# ============================================================
@goods_bp.route("/<int:goods_id>", methods=["GET"])
@api_login_required
def detail_goods(goods_id):
    """商品详情"""
    try:
        goods = goods_db.get_goods_detail(goods_id)
        if not goods:
            return jsonify({"code": -1, "message": "商品不存在"})

        # 获取所有图片 URL
        seller_uid = goods["seller_uid"]
        user_tool = User_tool(seller_uid)
        goods["images"] = user_tool.get_goods_all_images(goods_id)

        return jsonify({"code": 0, "message": "查询成功", "data": goods})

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
