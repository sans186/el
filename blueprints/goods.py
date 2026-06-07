# blueprints/goods.py
import json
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
from utils.api_helpers import api_error_handler, get_uid, get_pagination, success, fail

_executor = ThreadPoolExecutor(max_workers=4)
_tasks = {}
_TASK_TTL = 1800

goods_bp = Blueprint("goods", __name__)
service = GoodsService()


# ========== 页面 ==========
@goods_bp.route("/page")
def goods_page():
    return render_template('goods/page.html', active_tab='goods', default_route='market')


# ========== AI 分析（同步/异步） ==========
@goods_bp.route("/ai_analyze", methods=["POST"])
@required_login
@api_error_handler
def ai_analyze():
    result = service.analyze_images(request.files.getlist("images"))
    return success(data=result)


@goods_bp.route("/ai_analyze_async", methods=["POST"])
@required_login
@api_error_handler
def ai_analyze_async():
    files = request.files.getlist("images")
    if not files:
        return fail("请上传图片")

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
        return fail(f"保存图片失败: {str(e)}")

    task_id = str(uuid.uuid4())
    _tasks[task_id] = {"status": "pending", "result": None, "error": None, "created_at": time.time()}
    _executor.submit(_run_ai_task, task_id, tmp_dir, tmp_paths, current_app._get_current_object())
    return success(data={"task_id": task_id})


def _run_ai_task(task_id, tmp_dir, tmp_paths, app):
    """后台执行实际识别（不变）"""
    print(f"[AI_TASK:{task_id[:8]}] 线程启动, 图片数={len(tmp_paths)}")
    try:
        with app.app_context():
            files = []
            for path in tmp_paths:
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
            _tasks[task_id] = {"status": "done", "result": result, "error": None, "created_at": time.time()}
    except Exception as e:
        import traceback
        traceback.print_exc()
        _tasks[task_id] = {"status": "error", "result": None, "error": str(e), "created_at": time.time()}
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
        return fail("任务不存在")
    if task["status"] == "pending":
        return jsonify({"code": 0, "status": "pending"})
    elif task["status"] == "done":
        return jsonify({"code": 0, "status": "done", "data": task["result"]})
    else:
        return jsonify({"code": -1, "status": "error", "message": task["error"]})


# ========== 商品 CRUD ==========
@goods_bp.route("/create", methods=["POST"])
@required_login
@api_error_handler
def create_goods():
    uid = get_uid()
    ai_result = None
    ai_result_str = request.form.get('ai_result')
    if ai_result_str:
        try:
            ai_result = json.loads(ai_result_str)
        except (json.JSONDecodeError, TypeError):
            pass
    goods_id = service.create_goods(uid, request.form, request.files, ai_result=ai_result)
    return success(message="发布成功", goods_id=goods_id)


@goods_bp.route("/<int:goods_id>", methods=["PUT"])
@required_login
@api_error_handler
def edit_goods(goods_id):
    uid = get_uid()
    service.edit_goods(uid, goods_id, request.form, request.files)
    return success(message="编辑成功")


@goods_bp.route("/<int:goods_id>/off_shelf", methods=["POST"])
@required_login
@api_error_handler
def off_shelf_goods(goods_id):
    uid = get_uid()
    service.off_shelf_goods(uid, goods_id)
    return success(message="下架成功")


@goods_bp.route("/<int:goods_id>/relist", methods=["POST"])
@required_login
@api_error_handler
def relist_goods(goods_id):
    uid = get_uid()
    service.relist_goods(uid, goods_id)
    return success(message="上架成功")


@goods_bp.route("/<int:goods_id>/sold", methods=["POST"])
@required_login
@api_error_handler
def sold_goods(goods_id):
    uid = get_uid()
    service.mark_as_sold(uid, goods_id)
    return success(message="已标记为售出")


@goods_bp.route("/<int:goods_id>/delete", methods=["POST"])
@required_login
@api_error_handler
def delete_goods(goods_id):
    uid = get_uid()
    service.delete_goods(uid, goods_id)
    return success(message="删除成功")


@goods_bp.route("/<int:goods_id>/want", methods=["POST"])
@required_login
@api_error_handler
def want_goods(goods_id):
    uid = get_uid()
    already = service.want_goods(uid, goods_id)
    msg = "已标记过想要" if already is False else "已标记想要"
    return success(message=msg, already=(already is False))


# ========== 列表/详情/搜索 ==========
@goods_bp.route("/list", methods=["GET"])
@required_login
@api_error_handler
def list_goods():
    uid = get_uid()
    page, per_page = get_pagination()
    campus = request.args.get("campus", type=int)
    category = request.args.get("category", type=str)
    result = service.list_goods(uid, page, per_page, campus, category)
    return success(data=result['data'], message="查询成功", total=result['total'])


@goods_bp.route("/recommend", methods=["GET"])
@required_login
@api_error_handler
def recommend_goods():
    uid = get_uid()
    page, _ = get_pagination()
    per_page = request.args.get("per_page", None, type=int)   # 允许 None，保持原有逻辑
    campus = request.args.get("campus", type=int)
    data = service.recommend_goods(uid, page, per_page, campus)
    return success(data=data, message="查询成功")


@goods_bp.route("/<int:goods_id>", methods=["GET"])
@required_login
@api_error_handler
def detail_goods(goods_id):
    uid = get_uid()
    data = service.detail_goods(uid, goods_id)
    if not data:
        return fail("商品不存在")
    return success(data=data, message="查询成功")


@goods_bp.route("/my", methods=["GET"])
@required_login
@api_error_handler
def my_goods():
    uid = get_uid()
    status = request.args.get("status")
    page, per_page = get_pagination()
    data = service.my_goods(uid, status, page, per_page)
    return success(data=data, message="查询成功")


@goods_bp.route("/my/wanted", methods=["GET"])
@required_login
@api_error_handler
def my_wanted_goods():
    uid = get_uid()
    page, per_page = get_pagination()
    data = service.my_wanted_goods(uid, page, per_page)
    return success(data=data, message="查询成功")


@goods_bp.route("/search", methods=["GET"])
@required_login
@api_error_handler
def search_goods():
    uid = get_uid()
    keyword = request.args.get("q", "").strip()
    if not keyword:
        return fail("请输入搜索关键词")
    page, per_page = get_pagination()
    result = service.search_goods(keyword, uid, page, per_page)
    service.save_search_history(uid, keyword)
    print(f"[search] keyword={keyword} page={page} total={result.get('total')} items={len(result.get('data',[]))}")
    return success(data=result['data'], message="搜索成功", total=result['total'], keyword=result['keyword'])


@goods_bp.route("/search/suggestions", methods=["GET"])
@required_login
@api_error_handler
def search_suggestions():
    uid = get_uid()
    data = service.get_search_suggestions(uid)
    return success(data=data)


@goods_bp.route("/search/history", methods=["DELETE"])
@required_login
@api_error_handler
def clear_search_history():
    uid = get_uid()
    service.clear_search_history(uid)
    return success(message="已清空搜索历史")


@goods_bp.route("/hybrid", methods=["GET"])
@required_login
@api_error_handler
def hybrid_recommend():
    uid = get_uid()
    page, per_page = get_pagination()
    campus = request.args.get("campus", type=int)
    data = service.hybrid_recommend(uid, page, per_page, campus)
    return success(data=data)