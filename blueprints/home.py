from flask import Blueprint, jsonify, session, request
from services.home_service import HomeService
from utils.auth_decorators import required_login, login_required_api

home_bp = Blueprint("home", __name__)
service = HomeService()

# ---------- 首页仪表盘 ----------
@home_bp.route("/dashboard")
@login_required_api
def dashboard():
    uid = session.get("uid")
    data = service.dashboard(uid)
    return jsonify(data)


# ---------- 失物库 ----------
@home_bp.route("/found-library")
def found_library():
    uid = session.get("uid") if session.get("login") else None
    status = request.args.get("status", "pending")
    campus = request.args.get("campus", type=int)
    limit = request.args.get("limit", 20, type=int)
    offset = request.args.get("offset", 0, type=int)
    items = service.found_library(uid, status, campus, limit, offset)
    return jsonify({"items": items, "count": len(items)})


@home_bp.route("/lost-library")
def lost_library():
    uid = session.get("uid") if session.get("login") else None
    status = request.args.get("status", "searching")
    campus = request.args.get("campus", type=int)
    limit = request.args.get("limit", 20, type=int)
    offset = request.args.get("offset", 0, type=int)
    items = service.lost_library(uid, status, campus, limit, offset)
    return jsonify({"items": items, "count": len(items)})


@home_bp.route("/item/<item_type>/<int:item_id>")
def item_detail(item_type, item_id):
    if item_type not in ("found", "lost"):
        return jsonify({"error": "item_type 必须为 found 或 lost"}), 400
    data = service.item_detail(item_type, item_id)
    if not data:
        return jsonify({"error": f"{item_type} item {item_id} 不存在"}), 404
    return jsonify(data)


# ---------- AI 分析 ----------
@home_bp.route("/analyze-image", methods=["POST"])
def analyze_image():
    try:
        result = service.analyze_image(request.files.getlist('images'))
        return jsonify({"success": True, "result": result})
    except ValueError as e:
        # 客户端错误：参数不合法（如图片数量不对）
        return jsonify({"success": False, "detail": str(e)}), 400
    except RuntimeError as e:
        # 服务端错误：AI 调用失败（如 API 密钥无效、网络不通、模型返回异常）
        return jsonify({"success": False, "detail": str(e)}), 502
    except Exception as e:
        # 其他未预期的错误
        return jsonify({"success": False, "detail": f"服务器内部错误: {e}"}), 500


# ---------- 发布拾物 ----------
@home_bp.route("/publish-found", methods=["POST"])
@login_required_api
def publish_found():
    uid = session.get("uid")
    try:
        data = service.publish_found(uid, request.form, request.files)
        return jsonify({
            "success": True,
            "found_id": data['found_id'],
            "message": "发布成功",
            "matches": data['matches'],
            "match_count": len(data['matches']),
        })
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 400


# ---------- 发布寻物启事 ----------
@home_bp.route("/publish-lost", methods=["POST"])
@login_required_api
def publish_lost():
    """JSON API：发布寻物启事（供 publish-lost.js 调用）。"""
    uid = session.get("uid")
    try:
        data = service.publish_lost(uid, request.form, request.files)
        return jsonify({
            "success": True,
            "lost_id": data['lost_id'],
            "message": "发布成功",
            "matches": data['matches'],
            "match_count": len(data['matches']),
        })
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 400


# ---------- 匹配决策 ----------
@home_bp.route("/match-decision", methods=["POST"])
@login_required_api
def match_decision():
    uid = session.get("uid")
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"success": False, "message": "请提供操作数据"}), 400
    try:
        result = service.match_decision(uid, data)
        if 'claim_request_id' in result:
            return jsonify({"success": True, "claim_request_id": result['claim_request_id'], "message": result['message']})
        return jsonify({"success": True, "message": result['message']})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 400


# ---------- 待处理匹配（从session取，不需要服务） ----------
@home_bp.route("/pending-matches")
def pending_matches():
    match_results = session.pop('match_results', None)
    if match_results and match_results.get('matches'):
        return jsonify({
            "success": True,
            "source_type": match_results['source_type'],
            "source_id": match_results['source_id'],
            "matches": match_results['matches'],
            "match_count": len(match_results['matches']),
        })
    return jsonify({"success": True, "matches": [], "match_count": 0})


# ---------- 反馈 ----------
@home_bp.route("/feedback", methods=["POST"])
@login_required_api
def submit_feedback():
    uid = session.get("uid")
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"success": False, "message": "请提供反馈内容"}), 400
    title = (data.get("title") or "").strip()
    content = (data.get("content") or "").strip()
    fb_type = (data.get("type") or "other").strip()
    if not title:
        return jsonify({"success": False, "message": "反馈标题不能为空"}), 400
    if not content:
        return jsonify({"success": False, "message": "反馈内容不能为空"}), 400
    if fb_type not in ("bug", "suggestion", "complaint", "other"):
        return jsonify({"success": False, "message": "type 不合法"}), 400
    try:
        feedback_id = service.submit_feedback(uid, title, content, fb_type)
        return jsonify({"success": True, "feedback_id": feedback_id, "message": "反馈提交成功"})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@home_bp.route("/feedback", methods=["GET"])
@login_required_api
def list_feedbacks():
    uid = session.get("uid")
    limit = request.args.get("limit", 20, type=int)
    offset = request.args.get("offset", 0, type=int)
    rows = service.list_feedbacks(uid, limit, offset)
    feedbacks = [{"feedback_id": r['feedback_id'], "title": r['title'], "content": r['content'],
                  "type": r['type'], "status": r['status'],
                  "created_at": str(r['created_at']) if r['created_at'] else None,
                  "updated_at": str(r['updated_at']) if r['updated_at'] else None} for r in rows]
    return jsonify({"success": True, "feedbacks": feedbacks, "count": len(feedbacks)})


@home_bp.route("/feedback/<int:feedback_id>", methods=["GET"])
@login_required_api
def feedback_detail(feedback_id):
    row = service.feedback_detail(feedback_id)
    if not row:
        return jsonify({"success": False, "message": "反馈记录不存在"}), 404
    fb = {"feedback_id": row['feedback_id'], "uid": row['uid'], "username": row['username'],
          "title": row['title'], "content": row['content'],
          "type": row['type'], "status": row['status'],
          "created_at": str(row['created_at']) if row['created_at'] else None,
          "updated_at": str(row['updated_at']) if row['updated_at'] else None}
    return jsonify({"success": True, "feedback": fb})


# ---------- 平台统计 ----------
@home_bp.route("/platform-stats")
def platform_stats():
    """全平台统计数据（用于首页 hero 展示）"""
    from dal.main import MySQL
    from dal.Find_SQL import Find_SQL
    from dal.Lost_SQL import Lost_SQL
    db = MySQL()
    find_db = Find_SQL()
    lost_db = Lost_SQL()
    try:
        total_points = db.get_total_platform_points()
        claimed_items = find_db.get_found_library(status='claimed')
        searching_items = lost_db.get_lost_library(status='searching')
        return jsonify({
            "code": 0,
            "data": {
                "total_points": total_points,
                "claimed_count": len(claimed_items),
                "searching_count": len(searching_items),
            }
        })
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)}), 500


# ---------- 二手推荐 ----------
@home_bp.route("/goods-recommend")
@login_required_api
def goods_recommend():
    uid = session.get("uid")
    top_n = request.args.get("top_n", None, type=int)
    try:
        data = service.goods_recommend(uid, top_n)
        return jsonify({"code": 0, "message": "查询成功", "data": data})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)}), 500