from flask import Blueprint, jsonify, session, request

from src.tools.home_tool import HomeTool

home_bp = Blueprint("home", __name__)
home_tool = HomeTool()


def required_login(func):
    """登录检查装饰器（API 版本，返回 JSON 错误）"""
    def wrapper(*args, **kwargs):
        if session.get("login") and session.get("uid"):
            return func(*args, **kwargs)
        else:
            return jsonify({"error": "未登录"}), 401
    wrapper.__name__ = func.__name__
    return wrapper


@home_bp.route("/dashboard")
@required_login
def dashboard():
    """首页仪表盘 —— 我发现的 + 我遗失的 + 两库连接

    GET /api/home/dashboard

    返回:
    {
        "stats": {
            "found_count": 3,          // 我发现的失物数
            "lost_count": 2,           // 我遗失的物品数
            "pending_claims_on_my_found": 1,  // 待处理的认领（别人认领我发现的）
            "confirmed_handovers": 1,  // 已确认移交数
            "my_pending_claims": 0     // 我发起的待处理认领
        },
        "my_found_items": [...],       // 我发现的失物列表
        "my_lost_items": [...],        // 我遗失的物品列表
        "connections": {
            "found_claimed": [...],    // 我发现的 → 被别人认领
            "lost_claiming": [...]     // 我遗失的 → 我发起的认领
        }
    }
    """
    uid = session.get("uid")
    data = home_tool.get_user_dashboard(uid)
    return jsonify(data)


@home_bp.route("/found-library")
def found_library():
    """发现者失物库 —— 所有 pending 状态的 found_item

    GET /api/home/found-library?status=pending&campus=1&limit=20&offset=0

    参数:
        status  - 筛选状态，默认 pending
        campus  - 筛选校区（1=鼓楼,2=仙林,3=苏州,4=浦口），可选
        limit   - 每页条数，默认 20
        offset  - 偏移量，默认 0
    """
    uid = session.get("uid") if session.get("login") else None
    status = request.args.get("status", "pending")
    campus = request.args.get("campus", type=int)
    limit = request.args.get("limit", 20, type=int)
    offset = request.args.get("offset", 0, type=int)

    items = home_tool.get_found_library(uid=uid, campus=campus, status=status, limit=limit, offset=offset)
    return jsonify({"items": items, "count": len(items)})


@home_bp.route("/lost-library")
def lost_library():
    """失主失物库 —— 所有 searching 状态的 lost_item

    GET /api/home/lost-library?status=searching&campus=1&limit=20&offset=0

    参数:
        status  - 筛选状态，默认 searching
        campus  - 筛选校区（1=鼓楼,2=仙林,3=苏州,4=浦口），可选
        limit   - 每页条数，默认 20
        offset  - 偏移量，默认 0
    """
    uid = session.get("uid") if session.get("login") else None
    status = request.args.get("status", "searching")
    campus = request.args.get("campus", type=int)
    limit = request.args.get("limit", 20, type=int)
    offset = request.args.get("offset", 0, type=int)

    items = home_tool.get_lost_library(uid=uid, campus=campus, status=status, limit=limit, offset=offset)
    return jsonify({"items": items, "count": len(items)})


@home_bp.route("/item/<item_type>/<int:item_id>")
def item_detail(item_type, item_id):
    """物品详情（含跨库连接）

    GET /api/home/item/found/5   → found_item 详情 + 认领请求列表
    GET /api/home/item/lost/3    → lost_item 详情 + 潜在匹配 found_item + 已有认领

    返回结构见 HomeTool.get_item_detail()
    """
    if item_type not in ("found", "lost"):
        return jsonify({"error": "item_type 必须为 found 或 lost"}), 400

    data = home_tool.get_item_detail(item_type, item_id)
    if not data:
        return jsonify({"error": f"{item_type} item {item_id} 不存在"}), 404
    return jsonify(data)
