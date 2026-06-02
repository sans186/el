"""
admin.py — 系统管理员后台蓝图
"""
from functools import wraps

from flask import (Blueprint, render_template, session, redirect,
                   url_for, request, jsonify, flash)

from SQL.Admin_SQL import Admin_SQL
from SQL.Station_SQL import Station_SQL

admin_bp = Blueprint("admin", __name__)
admin_db = Admin_SQL()
station_db = Station_SQL()


# ------------------------------------------------------------------
# 权限装饰器
# ------------------------------------------------------------------

def required_admin(func):
    """校验当前用户是否为系统管理员"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get("login") or not session.get("uid"):
            return redirect(url_for("auth.login"))
        if not session.get("is_admin"):
            flash("您没有管理员权限", "error")
            return redirect(url_for("index"))
        return func(*args, **kwargs)
    return wrapper


def required_admin_api(func):
    """API路由管理员校验"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get("login") or not session.get("uid"):
            return jsonify({"code": -1, "message": "请先登录"}), 401
        if not session.get("is_admin"):
            return jsonify({"code": -1, "message": "无权访问"}), 403
        return func(*args, **kwargs)
    return wrapper


# ------------------------------------------------------------------
# 页面路由（HTML 渲染）
# ------------------------------------------------------------------

@admin_bp.route("")
@required_admin
def dashboard():
    """管理员仪表盘"""
    stats = admin_db.get_system_stats()
    pending_feedbacks = admin_db.get_all_feedbacks(status='pending', limit=5)
    return render_template("admin/dashboard.html", stats=stats,
                           pending_feedbacks=pending_feedbacks)


@admin_bp.route("/users")
@required_admin
def users():
    """用户管理页"""
    return render_template("admin/users.html")


@admin_bp.route("/users/<int:uid>")
@required_admin
def user_detail(uid):
    """用户详情页"""
    user = admin_db.get_user_detail(uid)
    if not user:
        return render_template("user/not_found.html", uid=uid), 404
    return render_template("admin/user_detail.html", user=user)


@admin_bp.route("/stations")
@required_admin
def stations():
    """站点管理页"""
    all_stations = station_db.get_all_stations(active_only=False)
    # 补充管理者信息
    for s in all_stations:
        s['managers'] = station_db.get_station_managers(s['id'])
    return render_template("admin/stations.html", stations=all_stations)


@admin_bp.route("/feedbacks")
@required_admin
def feedbacks():
    """反馈管理页"""
    return render_template("admin/feedbacks.html")


@admin_bp.route("/feedbacks/<int:feedback_id>")
@required_admin
def feedback_detail(feedback_id):
    """反馈详情+处理页"""
    fb = admin_db.get_feedback_detail(feedback_id)
    if not fb:
        return render_template("user/not_found.html", uid=0), 404
    return render_template("admin/feedback_detail.html", feedback=fb)


@admin_bp.route("/config")
@required_admin
def config_page():
    """系统参数配置页"""
    configs = admin_db.get_configs_by_category()
    return render_template("admin/config.html", configs=configs)


# ------------------------------------------------------------------
# API 路由（JSON）
# ------------------------------------------------------------------

@admin_bp.route("/api/stats")
@required_admin_api
def api_stats():
    """系统统计数据"""
    stats = admin_db.get_system_stats()
    return jsonify({"code": 0, "data": stats})


@admin_bp.route("/api/users")
@required_admin_api
def api_users():
    """用户列表"""
    page = request.args.get("page", 1, type=int)
    limit = request.args.get("limit", 20, type=int)
    search = request.args.get("search", "").strip() or None
    users = admin_db.get_all_users(page=page, limit=limit, search=search)
    total = admin_db.get_user_count(search=search)
    return jsonify({"code": 0, "data": {"users": users, "total": total,
                                         "page": page, "limit": limit}})


@admin_bp.route("/api/users/<int:uid>")
@required_admin_api
def api_user_detail(uid):
    """用户详情"""
    user = admin_db.get_user_detail(uid)
    if not user:
        return jsonify({"code": -1, "message": "用户不存在"}), 404
    for key in ('found_time', 'create_time', 'created_at', 'updated_at',
                'station_received_at'):
        if key in user and user[key] is not None:
            user[key] = str(user[key])
    return jsonify({"code": 0, "data": user})


@admin_bp.route("/api/users/<int:uid>/roles", methods=["POST"])
@required_admin_api
def api_user_roles(uid):
    """分配/撤销角色 {role, action: 'assign'/'revoke'}"""
    data = request.get_json() or {}
    role = (data.get("role") or "").strip()
    action = (data.get("action") or "").strip()

    if not role or action not in ("assign", "revoke"):
        return jsonify({"code": -1, "message": "参数无效"}), 400

    try:
        if action == "assign":
            admin_db.assign_role(uid, role)
            return jsonify({"code": 0, "message": f"已分配 {role} 角色"})
        else:
            admin_db.revoke_role(uid, role)
            return jsonify({"code": 0, "message": f"已撤销 {role} 角色"})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)}), 500


@admin_bp.route("/api/stations/<int:station_id>/managers", methods=["POST"])
@required_admin_api
def api_station_managers(station_id):
    """添加/移除站点管理者 {uid, action: 'add'/'remove'}"""
    data = request.get_json() or {}
    uid = data.get("uid")
    action = (data.get("action") or "").strip()

    if not uid or action not in ("add", "remove"):
        return jsonify({"code": -1, "message": "参数无效"}), 400

    try:
        if action == "add":
            station_db.add_manager(station_id, uid)
            # 同时确保有 station_manager 角色
            try:
                admin_db.assign_role(uid, "station_manager")
            except Exception:
                pass
            return jsonify({"code": 0, "message": "管理者已添加"})
        else:
            station_db.remove_manager(station_id, uid)
            return jsonify({"code": 0, "message": "管理者已移除"})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)}), 500


@admin_bp.route("/api/feedbacks")
@required_admin_api
def api_feedbacks():
    """反馈列表"""
    status = request.args.get("status") or None
    page = request.args.get("page", 1, type=int)
    limit = request.args.get("limit", 20, type=int)
    fbs = admin_db.get_all_feedbacks(status=status, page=page, limit=limit)
    total = admin_db.get_feedback_count(status=status)
    for fb in fbs:
        for k in ('created_at', 'updated_at'):
            if fb.get(k):
                fb[k] = str(fb[k])
    return jsonify({"code": 0, "data": {"feedbacks": fbs, "total": total,
                                         "page": page, "limit": limit}})


@admin_bp.route("/api/feedbacks/<int:feedback_id>")
@required_admin_api
def api_feedback_detail(feedback_id):
    """反馈详情"""
    fb = admin_db.get_feedback_detail(feedback_id)
    if not fb:
        return jsonify({"code": -1, "message": "反馈不存在"}), 404
    for k in ('created_at', 'updated_at'):
        if fb.get(k):
            fb[k] = str(fb[k])
    for r in fb.get('replies', []):
        if r.get('created_at'):
            r['created_at'] = str(r['created_at'])
    return jsonify({"code": 0, "data": fb})


@admin_bp.route("/api/feedbacks/<int:feedback_id>/status", methods=["POST"])
@required_admin_api
def api_feedback_status(feedback_id):
    """更新反馈状态"""
    data = request.get_json() or {}
    new_status = (data.get("status") or "").strip()
    if new_status not in ("pending", "processing", "resolved"):
        return jsonify({"code": -1, "message": "无效的状态"}), 400
    try:
        admin_db.update_feedback_status(feedback_id, new_status)
        return jsonify({"code": 0, "message": "状态已更新"})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)}), 500


@admin_bp.route("/api/feedbacks/<int:feedback_id>/reply", methods=["POST"])
@required_admin_api
def api_feedback_reply(feedback_id):
    """管理员回复反馈（is_staff=True）"""
    uid = session.get("uid")
    data = request.get_json() or {}
    content = (data.get("content") or "").strip()
    if not content:
        return jsonify({"code": -1, "message": "回复内容不能为空"}), 400
    try:
        admin_db.add_staff_reply(feedback_id, uid, content)
        return jsonify({"code": 0, "message": "回复成功"})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)}), 500


@admin_bp.route("/api/config")
@required_admin_api
def api_get_config():
    """获取所有系统配置"""
    configs = admin_db.get_configs_by_category()
    return jsonify({"code": 0, "data": configs})


@admin_bp.route("/api/config", methods=["POST"])
@required_admin_api
def api_set_config():
    """批量更新配置 {configs: [{key, value}, ...]}"""
    data = request.get_json() or {}
    configs = data.get("configs", [])
    if not configs:
        return jsonify({"code": -1, "message": "无配置数据"}), 400
    try:
        admin_db.batch_set_configs(configs)
        # 清除 ConfigLoader 缓存
        try:
            from src.tools.config_loader import ConfigLoader
            ConfigLoader.invalidate_cache()
        except Exception:
            pass
        return jsonify({"code": 0, "message": "配置已保存"})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)}), 500
