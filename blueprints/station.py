"""
station.py — 线下点管理者蓝图
"""
from functools import wraps

from flask import (Blueprint, render_template, session, redirect,
                   url_for, request, jsonify, flash)

from dal.Station_SQL import Station_SQL

station_bp = Blueprint("station", __name__)
station_db = Station_SQL()


# ------------------------------------------------------------------
# 权限装饰器
# ------------------------------------------------------------------

def required_station_manager(func):
    """校验当前用户是否为任何站点的管理者（页面路由）"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get("login") or not session.get("uid"):
            return redirect(url_for("auth.login"))
        if not session.get("is_station_manager"):
            flash("您没有站点管理权限", "error")
            return redirect(url_for("index"))
        return func(*args, **kwargs)
    return wrapper


def required_station_access(func):
    """校验当前用户是否有权管理指定站点（API路由）"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get("login") or not session.get("uid"):
            return jsonify({"code": -1, "message": "请先登录"}), 401
        uid = session.get("uid")
        station_id = kwargs.get("station_id")
        if not station_db.is_station_manager(uid, station_id):
            return jsonify({"code": -1, "message": "无权访问此站点"}), 403
        return func(*args, **kwargs)
    return wrapper


# ------------------------------------------------------------------
# 页面路由（HTML 渲染）
# ------------------------------------------------------------------

@station_bp.route("")
@required_station_manager
def index():
    """管理者入口：有多个站点则显示选择页，只有一个则直接跳转"""
    uid = session.get("uid")
    managed = station_db.get_managed_stations(uid)
    if not managed:
        flash("您没有管理任何站点", "error")
        return redirect(url_for("index"))
    if len(managed) == 1:
        return redirect(url_for("station.dashboard", station_id=managed[0]["id"]))
    return render_template("station/select.html", stations=managed)


@station_bp.route("/<int:station_id>")
@required_station_manager
def dashboard(station_id):
    """站点管理仪表盘"""
    uid = session.get("uid")
    if not station_db.is_station_manager(uid, station_id):
        flash("您没有此站点的管理权限", "error")
        return redirect(url_for("station.index"))

    station = station_db.get_station_by_id(station_id)
    if not station:
        return render_template("user/not_found.html", uid=0), 404

    stats = station_db.get_station_stats(station_id)
    pending_items = station_db.get_station_items(station_id, status="pending_review", limit=10)
    recent_logs = station_db.get_station_logs(station_id, limit=8)

    return render_template("station/dashboard.html",
                           station=station,
                           stats=stats,
                           pending_items=pending_items,
                           recent_logs=recent_logs)


@station_bp.route("/<int:station_id>/items")
@required_station_manager
def items(station_id):
    """站点物品列表页"""
    uid = session.get("uid")
    if not station_db.is_station_manager(uid, station_id):
        flash("您没有此站点的管理权限", "error")
        return redirect(url_for("station.index"))

    station = station_db.get_station_by_id(station_id)
    if not station:
        return render_template("user/not_found.html", uid=0), 404

    return render_template("station/items.html", station=station)


@station_bp.route("/<int:station_id>/items/<int:found_id>")
@required_station_manager
def item_detail(station_id, found_id):
    """站点端物品详情页"""
    uid = session.get("uid")
    if not station_db.is_station_manager(uid, station_id):
        flash("您没有此站点的管理权限", "error")
        return redirect(url_for("station.index"))

    station = station_db.get_station_by_id(station_id)
    item = station_db.get_station_item_detail(found_id)
    if not item or item.get("station_id") != station_id:
        return render_template("user/not_found.html", uid=0), 404

    logs = station_db.get_item_logs(found_id)
    return render_template("station/item_detail.html",
                           station=station, item=item, logs=logs)


@station_bp.route("/<int:station_id>/register")
@required_station_manager
def register_page(station_id):
    """站点端直接登记物品页"""
    uid = session.get("uid")
    if not station_db.is_station_manager(uid, station_id):
        flash("您没有此站点的管理权限", "error")
        return redirect(url_for("station.index"))

    station = station_db.get_station_by_id(station_id)
    if not station:
        return render_template("user/not_found.html", uid=0), 404

    return render_template("station/register.html", station=station)


# ------------------------------------------------------------------
# API 路由（JSON）
# ------------------------------------------------------------------

@station_bp.route("/api/<int:station_id>/dashboard")
@required_station_access
def api_dashboard(station_id):
    """仪表盘数据API"""
    stats = station_db.get_station_stats(station_id)
    pending_items = station_db.get_station_items(station_id, status="pending_review", limit=10)
    recent_logs = station_db.get_station_logs(station_id, limit=8)
    # 转换时间为字符串
    for item in pending_items:
        for key in ('found_time', 'station_received_at', 'create_time'):
            if item.get(key):
                item[key] = str(item[key])
    for log in recent_logs:
        if log.get('created_at'):
            log['created_at'] = str(log['created_at'])
    return jsonify({
        "code": 0,
        "data": {"stats": stats, "pending_items": pending_items, "recent_logs": recent_logs}
    })


@station_bp.route("/api/<int:station_id>/items")
@required_station_access
def api_items(station_id):
    """分页获取站点物品列表"""
    status = request.args.get("status")
    page = request.args.get("page", 1, type=int)
    limit = request.args.get("limit", 20, type=int)
    offset = (page - 1) * limit

    items = station_db.get_station_items(station_id, status=status, limit=limit, offset=offset)
    total = station_db.get_station_items_count(station_id, status=status)
    for item in items:
        for key in ('found_time', 'station_received_at', 'create_time'):
            if item.get(key):
                item[key] = str(item[key])

    return jsonify({
        "code": 0,
        "data": {"items": items, "total": total, "page": page, "limit": limit}
    })


@station_bp.route("/api/<int:station_id>/items/<int:found_id>")
@required_station_access
def api_item_detail(station_id, found_id):
    """物品详情+日志"""
    item = station_db.get_station_item_detail(found_id)
    if not item or item.get("station_id") != station_id:
        return jsonify({"code": -1, "message": "物品不存在"}), 404
    for key in ('found_time', 'station_received_at', 'create_time'):
        if item.get(key):
            item[key] = str(item[key])

    logs = station_db.get_item_logs(found_id)
    for log in logs:
        if log.get('created_at'):
            log['created_at'] = str(log['created_at'])

    return jsonify({"code": 0, "data": {"item": item, "logs": logs}})


@station_bp.route("/api/<int:station_id>/items/<int:found_id>/receive", methods=["POST"])
@required_station_access
def api_receive_item(station_id, found_id):
    """确认接收物品: pending_review → available"""
    uid = session.get("uid")
    try:
        station_db.receive_item(found_id, station_id, uid)
        return jsonify({"code": 0, "message": "已确认接收"})
    except ValueError as e:
        return jsonify({"code": -1, "message": str(e)}), 400
    except Exception as e:
        return jsonify({"code": -1, "message": f"操作失败: {e}"}), 500


@station_bp.route("/api/<int:station_id>/items/<int:found_id>/release", methods=["POST"])
@required_station_access
def api_release_item(station_id, found_id):
    """确认发放/领取物品: available → claimed"""
    uid = session.get("uid")
    data = request.get_json() or {}
    detail = data.get("detail", "确认领取")
    try:
        station_db.release_item(found_id, station_id, uid, detail)
        return jsonify({"code": 0, "message": "已确认领取"})
    except ValueError as e:
        return jsonify({"code": -1, "message": str(e)}), 400
    except Exception as e:
        return jsonify({"code": -1, "message": f"操作失败: {e}"}), 500


@station_bp.route("/api/<int:station_id>/items/<int:found_id>/reject", methods=["POST"])
@required_station_access
def api_reject_item(station_id, found_id):
    """退回物品"""
    uid = session.get("uid")
    data = request.get_json() or {}
    reason = data.get("reason", "").strip()
    if not reason:
        return jsonify({"code": -1, "message": "请填写退回原因"}), 400
    try:
        station_db.reject_item(found_id, station_id, uid, reason)
        return jsonify({"code": 0, "message": "已退回"})
    except ValueError as e:
        return jsonify({"code": -1, "message": str(e)}), 400
    except Exception as e:
        return jsonify({"code": -1, "message": f"操作失败: {e}"}), 500


@station_bp.route("/api/<int:station_id>/items/<int:found_id>/remark", methods=["POST"])
@required_station_access
def api_add_remark(station_id, found_id):
    """添加备注"""
    uid = session.get("uid")
    data = request.get_json() or {}
    detail = data.get("detail", "").strip()
    if not detail:
        return jsonify({"code": -1, "message": "备注不能为空"}), 400
    try:
        station_db.add_remark(found_id, station_id, uid, detail)
        return jsonify({"code": 0, "message": "备注已添加"})
    except Exception as e:
        return jsonify({"code": -1, "message": f"操作失败: {e}"}), 500


@station_bp.route("/api/<int:station_id>/register", methods=["POST"])
@required_station_access
def api_register_item(station_id):
    """站点端直接登记物品"""
    uid = session.get("uid")
    data = request.get_json() or {}
    description = data.get("description", "").strip()
    found_location = data.get("found_location", "").strip()
    found_time = data.get("found_time", "").strip()

    if not description:
        return jsonify({"code": -1, "message": "请填写物品描述"}), 400
    if not found_location:
        return jsonify({"code": -1, "message": "请填写发现地点"}), 400
    if not found_time:
        return jsonify({"code": -1, "message": "请填写发现时间"}), 400

    try:
        found_id = station_db.register_item_direct(
            station_id=station_id,
            operator_uid=uid,
            description=description,
            found_location=found_location,
            found_time=found_time,
        )
        return jsonify({"code": 0, "message": "物品已登记", "found_id": found_id})
    except Exception as e:
        return jsonify({"code": -1, "message": f"登记失败: {e}"}), 500


@station_bp.route("/api/<int:station_id>/stats")
@required_station_access
def api_stats(station_id):
    """站点统计数据"""
    stats = station_db.get_station_stats(station_id)
    return jsonify({"code": 0, "data": stats})


@station_bp.route("/api/<int:station_id>/search")
@required_station_access
def api_search_items(station_id):
    """搜索站点物品（关键词搜索描述）"""
    keyword = request.args.get("q", "").strip()
    status = request.args.get("status")
    page = request.args.get("page", 1, type=int)
    limit = request.args.get("limit", 20, type=int)
    offset = (page - 1) * limit

    items = station_db.search_station_items(station_id, keyword=keyword, status=status,
                                             limit=limit, offset=offset)
    total = station_db.search_station_items_count(station_id, keyword=keyword, status=status)
    for item in items:
        for key in ('found_time', 'station_received_at', 'create_time'):
            if item.get(key):
                item[key] = str(item[key])

    return jsonify({
        "code": 0,
        "data": {"items": items, "total": total, "page": page, "limit": limit}
    })


@station_bp.route("/api/<int:station_id>/batch-receive", methods=["POST"])
@required_station_access
def api_batch_receive(station_id):
    """批量确认接收物品"""
    uid = session.get("uid")
    data = request.get_json() or {}
    found_ids = data.get("found_ids", [])
    if not found_ids:
        return jsonify({"code": -1, "message": "请选择物品"}), 400
    success = 0
    errors = []
    for fid in found_ids:
        try:
            station_db.receive_item(int(fid), station_id, uid)
            success += 1
        except Exception as e:
            errors.append(f"#{fid}: {e}")
    return jsonify({"code": 0, "message": f"已接收 {success} 件物品" + (f"，{len(errors)} 失败" if errors else ""),
                    "data": {"success": success, "errors": errors}})


@station_bp.route("/api/<int:station_id>/logs")
@required_station_access
def api_logs(station_id):
    """操作日志分页列表"""
    page = request.args.get("page", 1, type=int)
    limit = request.args.get("limit", 20, type=int)
    offset = (page - 1) * limit
    logs = station_db.get_station_logs(station_id, limit=limit, offset=offset)
    for log in logs:
        if log.get('created_at'):
            log['created_at'] = str(log['created_at'])
    return jsonify({"code": 0, "data": logs})
