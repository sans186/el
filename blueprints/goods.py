from functools import wraps
from flask import Blueprint, request, session, jsonify, render_template
from services.goods_service import GoodsService
from utils.auth_decorators import required_login

goods_bp = Blueprint("goods", __name__)
service = GoodsService()

@goods_bp.route("/page")
def goods_page():
    return render_template('goods/page.html', active_tab='goods', default_route='market')


@goods_bp.route("/ai_analyze", methods=["POST"])
@required_login
def ai_analyze():
    try:
        result = service.analyze_images(request.files.getlist("images"))
        return jsonify({"code": 0, "data": result})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


@goods_bp.route("/create", methods=["POST"])
@required_login
def create_goods():
    try:
        uid = session.get("uid")
        goods_id = service.create_goods(uid, request.form, request.files)
        return jsonify({"code": 0, "message": "发布成功", "goods_id": goods_id})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


@goods_bp.route("/<int:goods_id>", methods=["PUT"])
@required_login
def edit_goods(goods_id):
    try:
        uid = session.get("uid")
        service.edit_goods(uid, goods_id, request.form, request.files)
        return jsonify({"code": 0, "message": "编辑成功"})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


@goods_bp.route("/<int:goods_id>/off_shelf", methods=["POST"])
@required_login
def off_shelf_goods(goods_id):
    try:
        uid = session.get("uid")
        service.off_shelf_goods(uid, goods_id)
        return jsonify({"code": 0, "message": "下架成功"})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


@goods_bp.route("/<int:goods_id>/relist", methods=["POST"])
@required_login
def relist_goods(goods_id):
    try:
        uid = session.get("uid")
        service.relist_goods(uid, goods_id)
        return jsonify({"code": 0, "message": "上架成功"})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


@goods_bp.route("/<int:goods_id>/delete", methods=["POST"])
@required_login
def delete_goods(goods_id):
    try:
        uid = session.get("uid")
        service.delete_goods(uid, goods_id)
        return jsonify({"code": 0, "message": "删除成功"})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


@goods_bp.route("/<int:goods_id>/want", methods=["POST"])
@required_login
def want_goods(goods_id):
    try:
        uid = session.get("uid")
        already = service.want_goods(uid, goods_id)
        msg = "已标记过想要" if already is False else "已标记想要"
        return jsonify({"code": 0, "message": msg, "already": already is False})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


@goods_bp.route("/list", methods=["GET"])
@required_login
def list_goods():
    try:
        uid = session.get("uid")
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 20, type=int)
        campus = request.args.get("campus", type=int)
        if page < 1: page = 1
        if per_page < 1 or per_page > 100: per_page = 20
        result = service.list_goods(uid, page, per_page, campus)
        return jsonify({"code": 0, "message": "查询成功", "data": result['data'], "total": result['total']})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


@goods_bp.route("/recommend", methods=["GET"])
@required_login
def recommend_goods():
    try:
        uid = session.get("uid")
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", None, type=int)
        campus = request.args.get("campus", type=int)
        if page < 1: page = 1
        data = service.recommend_goods(uid, page, per_page, campus)
        return jsonify({"code": 0, "message": "查询成功", "data": data})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


@goods_bp.route("/<int:goods_id>", methods=["GET"])
@required_login
def detail_goods(goods_id):
    try:
        uid = session.get("uid")
        data = service.detail_goods(uid, goods_id)
        if not data:
            return jsonify({"code": -1, "message": "商品不存在"})
        return jsonify({"code": 0, "message": "查询成功", "data": data})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


@goods_bp.route("/my", methods=["GET"])
@required_login
def my_goods():
    try:
        uid = session.get("uid")
        status = request.args.get("status")
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 20, type=int)
        if page < 1: page = 1
        if per_page < 1 or per_page > 100: per_page = 20
        data = service.my_goods(uid, status, page, per_page)
        return jsonify({"code": 0, "message": "查询成功", "data": data})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


@goods_bp.route("/my/wanted", methods=["GET"])
@required_login
def my_wanted_goods():
    try:
        uid = session.get("uid")
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 20, type=int)
        if page < 1: page = 1
        if per_page < 1 or per_page > 100: per_page = 20
        data = service.my_wanted_goods(uid, page, per_page)
        return jsonify({"code": 0, "message": "查询成功", "data": data})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


@goods_bp.route("/search", methods=["GET"])
@required_login
def search_goods():
    try:
        keyword = request.args.get("q", "").strip()
        if not keyword:
            return jsonify({"code": -1, "message": "请输入搜索关键词"})
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 20, type=int)
        if page < 1: page = 1
        if per_page < 1 or per_page > 100: per_page = 20
        result = service.search_goods(keyword, page, per_page)
        return jsonify({"code": 0, "message": "搜索成功", "data": result['data'], "total": result['total'], "keyword": result['keyword']})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


@goods_bp.route("/hybrid", methods=["GET"])
@required_login
def hybrid_recommend():
    try:
        uid = session.get("uid")
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 20, type=int)
        campus = request.args.get("campus", type=int)
        if page < 1: page = 1
        if per_page < 1 or per_page > 100: per_page = 20
        data = service.hybrid_recommend(uid, page, per_page, campus)
        return jsonify({"code": 0, "data": data})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})