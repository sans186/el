import traceback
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


# ==================== AI 智能匹配页面 ====================

@match_bp.route("/ai")
@required_login
def ai_match_page():
    """渲染 AI 智能匹配页面（需要登录）"""
    return render_template(
        "match/ai_match.html",
        active_tab="lost",
        default_route="match_ai",
    )


@match_bp.route("/api/paired")
@required_login_api
def api_paired():
    """
    获取当前用户已匹配的寻物启事与招领启事的配对结果（一对多结构）。

    数据源：仅从 match_result 表 JOIN 读取，不使用实时相似度计算。

    GET /match/api/paired
    返回格式：
      {
        "success": true,
        "paired": [
          {
            "lost": {"lost_id": 1, "title": "...", "location": "...", "time": "...", "image": "...", "is_new_match": false},
            "matches": [
              {"found_id": 10, "finder_uid": 2, "title": "...", "location": "...", "time": "...", "image": "...", "similarity": 0.92, "is_new_match": true}
            ],
            "top_similarity": 0.92
          }
        ]
      }
    """
    uid = session.get("uid")
    try:
        data = service.get_paired_matches(uid)
        return jsonify({"success": True, **data})
    except Exception as e:
        print(f"[match/api/paired] 错误 (uid={uid}): {e}")
        traceback.print_exc()
        return jsonify({"success": False, "message": str(e)}), 500


@match_bp.route("/api/unmatched")
@required_login_api
def api_unmatched():
    """
    获取当前用户尚未匹配到招领启事的寻物启事列表。
    GET /match/api/unmatched
    返回：{ "unmatched": [{ "lost_id": 5, "title": "...", "location": "...", "time": "...", "image": "..." }, ...] }
    """
    uid = session.get("uid")
    try:
        data = service.get_unmatched_lost(uid)
        return jsonify({"success": True, **data})
    except Exception as e:
        print(f"[match/api/unmatched] 错误 (uid={uid}): {e}")
        traceback.print_exc()
        return jsonify({"success": False, "message": str(e)}), 500


# ==================== 红点通知 API ====================

@match_bp.route("/api/has-new-matches")
@required_login_api
def api_has_new_matches():
    """
    检查是否有新的匹配候选（用于铃铛红点）。
    GET /match/api/has-new-matches
    返回：{ "success": true, "has_new": true|false }
    """
    uid = session.get("uid")
    try:
        has_new = service.has_new_matches(uid)
        return jsonify({"success": True, "has_new": has_new})
    except Exception as e:
        print(f"[match/api/has-new-matches] 错误 (uid={uid}): {e}")
        traceback.print_exc()
        return jsonify({"success": False, "message": str(e)}), 500


@match_bp.route("/api/mark-as-read", methods=["POST"])
@required_login_api
def api_mark_as_read():
    """
    标记用户已查看匹配页面（更新 last_match_view_time）。
    POST /match/api/mark-as-read
    返回：{ "success": true, "message": "已标记为已读" }
    """
    uid = session.get("uid")
    try:
        service.mark_as_read(uid)
        return jsonify({"success": True, "message": "已标记为已读"})
    except Exception as e:
        print(f"[match/api/mark-as-read] 错误 (uid={uid}): {e}")
        traceback.print_exc()
        return jsonify({"success": False, "message": str(e)}), 500


@match_bp.route("/api/mark-card-read", methods=["POST"])
@required_login_api
def api_mark_card_read():
    """
    标记单张卡片为已读（用于独立红点消失）。
    POST /match/api/mark-card-read
    参数（JSON）：
      - type: 'lost' 或 'found'
      - id: 物品 ID
    返回：{ "success": true, "message": "已标记为已读" }
    """
    uid = session.get("uid")
    try:
        data = request.get_json(silent=True) or {}
        item_type = (data.get('type') or '').strip()
        item_id = data.get('id')
        if not item_type or item_id is None:
            return jsonify({"success": False, "message": "参数不完整：需要 type 和 id"}), 400
        if item_type not in ('lost', 'found'):
            return jsonify({"success": False, "message": "type 必须为 lost 或 found"}), 400
        service.mark_card_read(uid, item_type, item_id)
        return jsonify({"success": True, "message": "已标记为已读"})
    except Exception as e:
        print(f"[match/api/mark-card-read] 错误 (uid={uid}): {e}")
        traceback.print_exc()
        return jsonify({"success": False, "message": str(e)}), 500


# ==================== 用户信息 API ====================

@match_bp.route("/api/me")
def api_me():
    """
    获取当前登录用户的基本信息。
    GET /match/api/me
    未登录时返回 401；已登录时返回 { "uid": 17, "username": "testuser" }
    """
    if not session.get("login") or not session.get("uid"):
        return jsonify({"success": False, "message": "请先登录"}), 401
    uid = session.get("uid")
    # 可选：从数据库查询用户名
    username = session.get("username", "")
    is_admin = session.get("is_admin", False)
    is_station_manager = session.get("is_station_manager", False)
    return jsonify({
        "success": True,
        "uid": uid,
        "username": username,
        "is_admin": is_admin,
        "is_station_manager": is_station_manager,
    })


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