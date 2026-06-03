from flask import Blueprint, request, render_template, redirect, session, url_for, flash, jsonify
from services.match_service import MatchService
from utils.auth_decorators import required_login

match_bp = Blueprint("match", __name__)
service = MatchService()

def required_login_api(func):
    def wrapper(*args, **kwargs):
        if session.get("login") and session.get("uid"):
            return func(*args, **kwargs)
        return jsonify({"success": False, "message": "请先登录"}), 401
    wrapper.__name__ = func.__name__
    return wrapper


@match_bp.route("/result")
@required_login
def result():
    match_results = session.pop("match_results", None)
    if not match_results or not match_results.get("matches"):
        flash("暂无匹配结果", "info")
        return redirect(url_for("home"))
    return render_template(
        "match/result.html",
        source_type=match_results["source_type"],
        source_id=match_results.get("source_id"),
        matches=match_results["matches"],
        match_count=len(match_results["matches"]),
        active_tab="lost" if match_results["source_type"] == "lost" else "home",
        default_route="home",
    )


@match_bp.route("/claim/<int:found_id>", methods=["POST"])
@required_login_api
def claim(found_id):
    uid = session.get("uid")
    try:
        request_id = service.claim(uid, found_id)
        return jsonify({"success": True, "request_id": request_id, "message": "认领请求已发送，等待发现者确认"})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 400


@match_bp.route("/notify/<int:lost_id>", methods=["POST"])
@required_login_api
def notify(lost_id):
    return jsonify({"success": True, "message": "通知功能开发中，我们将尽快上线"})