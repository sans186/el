import os
import tempfile
from datetime import datetime
from pathlib import Path

from flask import Blueprint, jsonify, session, request

from src.tools.home_tool import HomeTool
from src.tools.ai_tool import AITool
from src.tools.user_tool import User_tool
from src.tools.File_tool import GoodsFileTool
from src.tools.recommend import RecommendEngine, RECOMMEND_CONFIG
from SQL.Find_SQL import Find_SQL
from SQL.Feedback_SQL import Feedback_SQL
from SQL.Both_find_and_lost import Both_find_and_lost
from SQL.Goods_SQL import Goods

home_bp = Blueprint("home", __name__)
home_tool = HomeTool()
find_db = Find_SQL()
cross_db = Both_find_and_lost()
goods_db = Goods()
home_recommend_engine = RecommendEngine(goods_db)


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


@home_bp.route("/analyze-image", methods=["POST"])
def analyze_image():
    """AI 分析失物图片（1-3张），返回结构化 JSON 结果

    POST /api/home/analyze-image
    Content-Type: multipart/form-data
    参数: images（文件，最多3张，每张不超过20MB）

    返回:
    {
        "success": true,
        "result": {
            "category": "钱包",
            "colors": ["黑色", "棕色"],
            "brand_or_text": "COACH",
            "material": "皮革",
            "size_estimate": "12x8cm",
            "unique_details": "右下角有轻微磨损",
            "condition": "轻度使用",
            "summary": "黑色COACH皮质钱包，右下角轻微磨损"
        }
    }
    """
    images = request.files.getlist('images')
    if not images or not any(img.filename for img in images):
        return jsonify({"success": False, "detail": "请上传至少一张图片"}), 400

    # 过滤掉空文件
    valid_images = [img for img in images if img.filename]
    if len(valid_images) > 3:
        return jsonify({"success": False, "detail": "最多上传3张图片"}), 400

    saved_paths = []
    temp_dir = None
    try:
        # 保存到临时目录供 AI 分析
        temp_dir = tempfile.mkdtemp(prefix="jfoot_ai_")
        for img in valid_images:
            # 安全文件名
            safe_name = Path(img.filename).name
            img_path = os.path.join(temp_dir, safe_name)
            img.save(img_path)
            saved_paths.append(img_path)

        # 调用 AI 结构化分析（多张图片迭代优化）
        result = AITool.analyze_images_structured(saved_paths)

        if not result:
            return jsonify({"success": False, "detail": "AI 分析失败，请重试"}), 500

        return jsonify({"success": True, "result": result})

    except Exception as e:
        print(f"AI 分析接口异常: {e}")
        return jsonify({"success": False, "detail": f"AI 分析异常: {str(e)}"}), 500

    finally:
        # 清理临时文件
        if temp_dir and os.path.isdir(temp_dir):
            import shutil
            shutil.rmtree(temp_dir, ignore_errors=True)


@home_bp.route("/publish-found", methods=["POST"])
@required_login
def publish_found():
    """发布发现者失物（捡到物品上报）

    POST /api/home/publish-found
    Content-Type: multipart/form-data
    参数:
        images (文件, 1-3张)
        found_time (string, 可选，默认当前时间)
        location (string, 可选，默认"未知")
        category (string)
        colors (string)
        brand_or_text (string)
        material (string)
        size_estimate (string)
        unique_details (string)
        condition (string)
        note (string, 可选)

    返回:
    {
        "success": true,
        "found_id": 5,
        "message": "发布成功"
    }
    """
    uid = session.get("uid")
    # debug
    print(f"[DEBUG publish_found] uid = {uid}, type = {type(uid)}")  # ← 加这行
    print(f"[DEBUG] session keys: {list(session.keys())}")

    user_tool = User_tool(uid)

    images = request.files.getlist('images')
    if not images or not any(img.filename for img in images):
        return jsonify({"success": False, "message": "请上传至少一张图片"}), 400

    valid_images = [img for img in images if img.filename]
    if len(valid_images) > 3:
        return jsonify({"success": False, "message": "最多上传3张图片"}), 400

    found_time = request.form.get('found_time')
    location = request.form.get('location')
    category = request.form.get('category', '')
    colors = request.form.get('colors', '')
    brand_or_text = request.form.get('brand_or_text', '')
    material = request.form.get('material', '')
    size_estimate = request.form.get('size_estimate', '')
    unique_details = request.form.get('unique_details', '')
    condition = request.form.get('condition', '')
    note = request.form.get('note', '')

    # 拼接完整描述
    desc_parts = []
    if category:
        desc_parts.append(f"【类别】{category}")
    if colors:
        desc_parts.append(f"【颜色】{colors}")
    if brand_or_text and brand_or_text != 'null':
        desc_parts.append(f"【品牌/标识】{brand_or_text}")
    if material and material != 'null':
        desc_parts.append(f"【材质】{material}")
    if size_estimate and size_estimate != 'null':
        desc_parts.append(f"【尺寸】{size_estimate}")
    if unique_details and unique_details != 'null':
        desc_parts.append(f"【特征】{unique_details}")
    if condition:
        desc_parts.append(f"【成色】{condition}")
    if note:
        desc_parts.append(f"【备注】{note}")

    description = "；".join(desc_parts) if desc_parts else "无描述"

    if not found_time:
        found_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    if not location:
        location = "未知"

    try:
        # 1. 获取下一个 find ID（与文件目录 ID 保持一致）
        find_id = user_tool.get_next_find_id()

        # 2. 保存图片至 static/users/{uid}/upload/find/{find_id}/
        user_tool.insert_find_images(find_id, valid_images)

        # 3. 写入数据库
        find_db.report_found_item(uid, found_time, location, description, find_id)

        # 4. 自动匹配失主发布的失物库
        matches = cross_db.try_match_found_lost(find_id)

        return jsonify({
            "success": True,
            "found_id": find_id,
            "message": "发布成功",
            "matches": matches,
            "match_count": len(matches),
        })

    except Exception as e:
        print(f"发布失物失败: {e}")
        return jsonify({"success": False, "message": f"发布失败: {str(e)}"}), 500


@home_bp.route("/match-decision", methods=["POST"])
@required_login
def match_decision():
    """发布者对待匹配结果的确认/拒绝

    POST /api/home/match-decision
    Content-Type: application/json

    请求体 JSON:
    {
        "action": "confirm",       // "confirm" 确认匹配 或 "reject" 不是同一物品
        "source_type": "found",    // "found" 发现者发布 或 "lost" 失主发布
        "source_id": 5,            // 刚发布的物品 ID（found_id 或 lost_id）
        "match_id": 3              // 匹配到的物品 ID（lost_id 或 found_id）
    }

    当 action="confirm" 时，自动创建 claim_request 连接双方。
    当 action="reject" 时，仅记录，物品已入库。

    返回:
    {
        "success": true,
        "claim_request_id": 1,     // 仅 confirm 时返回
        "message": "已关联成功"
    }
    """
    uid = session.get("uid")
    data = request.get_json(silent=True)

    if not data:
        return jsonify({"success": False, "message": "请提供操作数据"}), 400

    action = (data.get("action") or "").strip()
    source_type = (data.get("source_type") or "").strip()
    source_id = data.get("source_id")
    match_id = data.get("match_id")

    if not all([action, source_type, source_id, match_id]):
        return jsonify({"success": False, "message": "参数不完整"}), 400

    if action not in ("confirm", "reject"):
        return jsonify({"success": False, "message": "action 必须为 confirm 或 reject"}), 400

    if source_type not in ("found", "lost"):
        return jsonify({"success": False, "message": "source_type 必须为 found 或 lost"}), 400

    if action == "reject":
        print(f"用户 {uid} 拒绝了匹配: source_type={source_type} "
              f"source_id={source_id} match_id={match_id}")
        return jsonify({
            "success": True,
            "message": "已确认不匹配，物品已正常入库",
        })

    # action == "confirm": 创建 claim_request 关联双方
    try:
        if source_type == "found":
            # 发现者确认匹配 → owner_uid 来自 lost_item, found_id = source_id
            lost_id = match_id
            found_id = source_id
            # 查找 lost_item 的 owner_uid
            conn = cross_db.connect()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT owner_uid FROM lost_item WHERE lost_id = %s",
                        (lost_id,)
                    )
                    row = cur.fetchone()
                    if not row:
                        return jsonify({"success": False, "message": f"失物记录 {lost_id} 不存在"}), 404
                    owner_uid = row[0]
            finally:
                conn.close()

            request_id = cross_db.create_claim_request(owner_uid, found_id, lost_id)

        else:  # source_type == "lost"
            # 失主确认匹配 → found_id = match_id, owner_uid = uid, lost_id = source_id
            found_id = match_id
            lost_id = source_id
            request_id = cross_db.create_claim_request(uid, found_id, lost_id)

        return jsonify({
            "success": True,
            "claim_request_id": request_id,
            "message": "匹配确认成功，已发起认领请求，等待对方确认",
        })

    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    except Exception as e:
        print(f"匹配确认失败: {e}")
        return jsonify({"success": False, "message": f"操作失败: {str(e)}"}), 500


@home_bp.route("/pending-matches")
def pending_matches():
    """获取当前会话中待处理的匹配结果（传统表单流程使用）

    失主/发现者通过传统表单发布物品后，匹配结果暂存 session，
    前端加载首页时调用此接口获取并清除。
    """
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


# ==================== 用户反馈 ====================

feedback_db = Feedback_SQL()


@home_bp.route("/feedback", methods=["POST"])
@required_login
def submit_feedback():
    """提交用户反馈/建议/投诉

    POST /api/home/feedback
    Content-Type: application/json

    请求体 JSON:
    {
        "title": "反馈标题",
        "content": "反馈内容详情",
        "type": "bug"           // 可选: bug(问题反馈), suggestion(建议), complaint(投诉), other(其他)，默认 other
    }

    返回:
    {
        "success": true,
        "feedback_id": 1,
        "message": "反馈提交成功"
    }
    """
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
        return jsonify({"success": False, "message": "type 必须为 bug / suggestion / complaint / other"}), 400

    try:
        feedback_id = feedback_db.submit_feedback(uid, title, content, fb_type)
        return jsonify({
            "success": True,
            "feedback_id": feedback_id,
            "message": "反馈提交成功"
        })
    except Exception as e:
        print(f"提交反馈失败: {e}")
        return jsonify({"success": False, "message": f"提交失败: {str(e)}"}), 500


@home_bp.route("/feedback", methods=["GET"])
@required_login
def list_feedbacks():
    """获取当前用户的反馈列表

    GET /api/home/feedback?limit=20&offset=0

    返回:
    {
        "success": true,
        "feedbacks": [
            {
                "feedback_id": 1,
                "title": "无法上传图片",
                "content": "点击上传按钮没反应...",
                "type": "bug",
                "status": "pending",
                "created_at": "2026-05-25 10:30:00",
                "updated_at": "2026-05-25 10:30:00"
            }
        ],
        "count": 1
    }
    """
    uid = session.get("uid")
    limit = request.args.get("limit", 20, type=int)
    offset = request.args.get("offset", 0, type=int)

    rows = feedback_db.get_user_feedbacks(uid, limit=limit, offset=offset)

    feedbacks = [
        {
            "feedback_id": r[0],
            "title": r[1],
            "content": r[2],
            "type": r[3],
            "status": r[4],
            "created_at": str(r[5]) if r[5] else None,
            "updated_at": str(r[6]) if r[6] else None,
        }
        for r in rows
    ]

    return jsonify({"success": True, "feedbacks": feedbacks, "count": len(feedbacks)})


@home_bp.route("/feedback/<int:feedback_id>", methods=["GET"])
@required_login
def feedback_detail(feedback_id):
    """获取单条反馈详情

    GET /api/home/feedback/1

    返回:
    {
        "success": true,
        "feedback": {
            "feedback_id": 1,
            "uid": 5,
            "username": "张三",
            "title": "无法上传图片",
            "content": "点击上传按钮没反应...",
            "type": "bug",
            "status": "pending",
            "created_at": "2026-05-25 10:30:00",
            "updated_at": "2026-05-25 10:30:00"
        }
    }
    """
    row = feedback_db.get_feedback_detail(feedback_id)
    if not row:
        return jsonify({"success": False, "message": "反馈记录不存在"}), 404

    feedback = {
        "feedback_id": row[0],
        "uid": row[1],
        "username": row[2],
        "title": row[3],
        "content": row[4],
        "type": row[5],
        "status": row[6],
        "created_at": str(row[7]) if row[7] else None,
        "updated_at": str(row[8]) if row[8] else None,
    }

    return jsonify({"success": True, "feedback": feedback})


# ==================== 二手推荐 ====================

@home_bp.route("/goods-recommend")
@required_login
def goods_recommend():
    """首页二手商品推荐

    GET /api/home/goods-recommend?top_n=4

    返回与用户兴趣最相似的商品列表
    """
    uid = session.get("uid")
    top_n = request.args.get("top_n", RECOMMEND_CONFIG['home_top_n'], type=int)

    try:
        goods_list = home_recommend_engine.recommend_for_home(uid, top_n=top_n)

        for goods in goods_list:
            goods["first_image"] = GoodsFileTool.get_first_image(
                goods["seller_uid"], goods["goods_id"]
            )
            desc = goods.get("description") or ""
            goods["description"] = desc[:50]

        return jsonify({
            "code": 0,
            "message": "查询成功",
            "data": goods_list
        })
    except Exception as e:
        print(f"首页推荐失败: {e}")
        return jsonify({"code": -1, "message": str(e)}), 500
