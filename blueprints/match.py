from flask import Blueprint, request, render_template, redirect, session, url_for, flash, jsonify

from SQL.Both_find_and_lost import Both_find_and_lost

match_bp = Blueprint("match", __name__)
cross_db = Both_find_and_lost()


def required_login(func):
    """页面路由：未登录重定向到登录页"""
    def wrapper(*args, **kwargs):
        if session.get("login") and session.get("uid"):
            return func(*args, **kwargs)
        else:
            return redirect(url_for("auth.login"))
    return wrapper


def required_login_api(func):
    """API 路由：未登录返回 401 JSON"""
    def wrapper(*args, **kwargs):
        if session.get("login") and session.get("uid"):
            return func(*args, **kwargs)
        else:
            return jsonify({"success": False, "message": "请先登录"}), 401
    wrapper.__name__ = func.__name__
    return wrapper


@match_bp.route("/result")
@required_login
def result():
    """匹配结果展示页 —— 从 session 取出 match_results 并清除"""
    match_results = session.pop("match_results", None)
    if not match_results or not match_results.get("matches"):
        flash("暂无匹配结果", "info")
        return redirect(url_for("home"))

    source_type = match_results["source_type"]
    matches = match_results["matches"]

    return render_template(
        "match_result.html",
        source_type=source_type,
        source_id=match_results.get("source_id"),
        matches=matches,
        match_count=len(matches),
        active_tab="lost" if source_type == "lost" else "home",
        default_route="home",
    )


@match_bp.route("/claim/<int:found_id>", methods=["POST"])
@required_login_api
def claim(found_id):
    """失主对 found_item 发起认领请求"""
    uid = session.get("uid")

    try:
        request_id = cross_db.create_claim_request(uid, found_id)
        return jsonify({
            "success": True,
            "request_id": request_id,
            "message": "认领请求已发送，等待发现者确认",
        })
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    except Exception as e:
        print(f"发起认领失败: {e}")
        return jsonify({"success": False, "message": f"操作失败: {str(e)}"}), 500


@match_bp.route("/notify/<int:lost_id>", methods=["POST"])
@required_login_api
def notify(lost_id):
    """发现者通知失主 —— 当前为预留接口"""
    return jsonify({
        "success": True,
        "message": "通知功能开发中，我们将尽快上线",
    })
