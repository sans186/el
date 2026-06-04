import uuid
import os
import time
import tempfile
import shutil
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor
from werkzeug.datastructures import FileStorage
from flask import Blueprint, request, session, jsonify, render_template, current_app
from services.goods_service import GoodsService
from utils.auth_decorators import required_login

_executor = ThreadPoolExecutor(max_workers=4)
_tasks = {}
_TASK_TTL = 1800  # 任务结果保留 30 分钟后自动清理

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


@goods_bp.route("/<int:goods_id>/sold", methods=["POST"])
@required_login
def sold_goods(goods_id):
    """标记商品为已售出"""
    try:
        uid = session.get("uid")
        service.mark_as_sold(uid, goods_id)
        return jsonify({"code": 0, "message": "已标记为售出"})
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
        uid = session.get("uid")
        keyword = request.args.get("q", "").strip()
        if not keyword:
            return jsonify({"code": -1, "message": "请输入搜索关键词"})
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 20, type=int)
        if page < 1: page = 1
        if per_page < 1 or per_page > 100: per_page = 20
        result = service.search_goods(keyword, uid, page, per_page)
        # 保存搜索历史
        service.save_search_history(uid, keyword)
        print(f"[search] keyword={keyword} page={page} total={result.get('total')} items={len(result.get('data',[]))}")
        return jsonify({"code": 0, "message": "搜索成功", "data": result['data'], "total": result['total'], "keyword": result['keyword']})
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"code": -1, "message": str(e)})


@goods_bp.route("/search/suggestions", methods=["GET"])
@required_login
def search_suggestions():
    try:
        uid = session.get("uid")
        data = service.get_search_suggestions(uid)
        return jsonify({"code": 0, "data": data})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)})


@goods_bp.route("/search/history", methods=["DELETE"])
@required_login
def clear_search_history():
    try:
        uid = session.get("uid")
        service.clear_search_history(uid)
        return jsonify({"code": 0, "message": "已清空搜索历史"})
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


@goods_bp.route("/ai_analyze_async", methods=["POST"])
@required_login
def ai_analyze_async():
    files = request.files.getlist("images")
    if not files:
        return jsonify({"code": -1, "message": "请上传图片"})

    # 创建临时目录保存图片
    tmp_dir = tempfile.mkdtemp(prefix="goods_ai_async_")
    tmp_paths = []
    try:
        for i, f in enumerate(files):
            ext = os.path.splitext(f.filename)[1] or '.jpg'
            tmp_path = os.path.join(tmp_dir, f"img_{i}_{uuid.uuid4().hex}{ext}")
            f.save(tmp_path)
            tmp_paths.append(tmp_path)
    except Exception as e:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return jsonify({"code": -1, "message": f"保存图片失败: {str(e)}"})

    task_id = str(uuid.uuid4())
    _tasks[task_id] = {"status": "pending", "result": None, "error": None, "created_at": time.time()}
    _executor.submit(_run_ai_task, task_id, tmp_dir, tmp_paths, current_app._get_current_object())
    return jsonify({"code": 0, "task_id": task_id})

def _run_ai_task(task_id, tmp_dir, tmp_paths, app):
    """后台执行实际识别，使用临时文件重建 FileStorage 对象"""
    print(f"[AI_TASK:{task_id[:8]}] 线程启动, 图片数={len(tmp_paths)}")
    try:
        with app.app_context():
            files = []
            for path in tmp_paths:
                print(f"[AI_TASK:{task_id[:8]}] 读取临时文件: {path}")
                with open(path, 'rb') as f:
                    data = f.read()
                fs = FileStorage(
                    stream=BytesIO(data),
                    filename=os.path.basename(path),
                    content_type='image/jpeg'
                )
                files.append(fs)
            print(f"[AI_TASK:{task_id[:8]}] 开始调用 GLM API...")
            result = service.analyze_images(files)
            print(f"[AI_TASK:{task_id[:8]}] API 返回成功")
            _tasks[task_id] = {"status": "done", "result": result, "error": None, "created_at": time.time()}
    except Exception as e:
        import traceback
        traceback.print_exc()
        _tasks[task_id] = {"status": "error", "result": None, "error": str(e), "created_at": time.time()}
        print(f"[AI_TASK:{task_id[:8]}] 失败: {e}")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        print(f"[AI_TASK:{task_id[:8]}] 线程结束")

@goods_bp.route("/ai_task/<task_id>", methods=["GET"])
@required_login
def get_ai_task(task_id):
    # 清理过期任务
    now = time.time()
    expired = [tid for tid, t in _tasks.items() if now - t.get("created_at", 0) > _TASK_TTL]
    for tid in expired:
        _tasks.pop(tid, None)

    task = _tasks.get(task_id)
    if not task:
        return jsonify({"code": -1, "message": "任务不存在"})
    if task["status"] == "pending":
        return jsonify({"code": 0, "status": "pending"})
    elif task["status"] == "done":
        return jsonify({"code": 0, "status": "done", "data": task["result"]})
    else:
        return jsonify({"code": -1, "status": "error", "message": task["error"]})