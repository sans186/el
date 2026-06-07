import traceback

from flask import Blueprint, request, render_template, redirect, session, url_for, flash, jsonify

from dal.Chat_SQL import Chat_SQL
from utils.auth_decorators import required_login

chat_db = Chat_SQL()
chat_bp = Blueprint("chat", __name__)


# ------------------------------------------------------------------
#  会话列表页面
# ------------------------------------------------------------------

@required_login
@chat_bp.route("/list")
def list_conversations():
    """聊天列表页面

    Query params:
        type: 可选 'lost_found' | 'goods'，不传默认 'lost_found'
    """
    uid = session.get("uid")
    source_type = request.args.get("type") or "lost_found"
    if source_type not in ("lost_found", "goods"):
        source_type = "lost_found"
    conversations = chat_db.get_user_conversations(uid, source_type=source_type)
    return render_template("chat/list.html",
                           conversations=conversations,
                           current_uid=uid,
                           current_type=source_type,
                           active_tab="lost",
                           default_route="home")


# ------------------------------------------------------------------
#  会话列表 API
# ------------------------------------------------------------------

@required_login
@chat_bp.route("/api/conversations")
def api_conversations():
    """获取当前用户的会话列表 JSON

    Query params:
        type: 可选 'lost_found' | 'goods'，不传则返回全部
    """
    uid = session.get("uid")
    source_type = request.args.get("type") or None
    if source_type not in (None, "lost_found", "goods"):
        source_type = None
    conversations = chat_db.get_user_conversations(uid, source_type=source_type)
    result = []
    for c in conversations:
        result.append({
            "id": c["id"],
            "item_id": c["item_id"],
            "created_at": str(c["created_at"]) if c["created_at"] else None,
            "last_msg": c["last_msg"],
            "last_msg_time": str(c["last_msg_time"]) if c["last_msg_time"] else None,
            "other_uid": c["other_uid"],
            "other_name": c["other_name"] or "对方",
            "is_pinned": bool(c.get("is_pinned", 0)),
            "source_type": c.get("source_type", "direct"),
        })
    return jsonify(result)


# ------------------------------------------------------------------
#  置顶 / 取消置顶
# ------------------------------------------------------------------

@required_login
@chat_bp.route("/<int:conversation_id>/pin", methods=["POST"])
def pin_conversation(conversation_id):
    """置顶会话"""
    uid = session.get("uid")
    ok = chat_db.pin_conversation(conversation_id, uid)
    if ok:
        return jsonify({"success": True})
    return jsonify({"success": False, "message": "会话不存在或无权操作"}), 404


@required_login
@chat_bp.route("/<int:conversation_id>/unpin", methods=["POST"])
def unpin_conversation(conversation_id):
    """取消置顶会话"""
    uid = session.get("uid")
    ok = chat_db.unpin_conversation(conversation_id, uid)
    if ok:
        return jsonify({"success": True})
    return jsonify({"success": False, "message": "会话不存在或无权操作"}), 404


# ------------------------------------------------------------------
#  删除会话
# ------------------------------------------------------------------

@required_login
@chat_bp.route("/<int:conversation_id>", methods=["DELETE"])
def delete_conversation(conversation_id):
    """软删除会话"""
    uid = session.get("uid")
    ok = chat_db.soft_delete_conversation(conversation_id, uid)
    if ok:
        return jsonify({"success": True})
    return jsonify({"success": False, "message": "会话不存在或无权操作"}), 404


# ------------------------------------------------------------------
#  发起会话
# ------------------------------------------------------------------

@required_login
@chat_bp.route("/start/<int:item_id>")
def start_conversation(item_id):
    """
    从失物详情页发起聊天。
    根据 item_id 找到物品所有者，与当前用户创建/获取会话，跳转至聊天页。
    """
    uid = session.get("uid")

    # 依次尝试 lost_item → found_item → goods 找所有者
    owner_uid = chat_db.get_lost_item_owner(item_id)
    if owner_uid is None:
        owner_uid = chat_db.get_found_item_owner(item_id)
    if owner_uid is None:
        owner_uid = chat_db.get_goods_owner(item_id)

    if owner_uid is None:
        flash("物品不存在或已被删除", "error")
        return redirect(url_for("home"))

    if owner_uid == uid:
        flash("不能与自己聊天", "warning")
        return redirect(url_for("lost.lost_page"))

    try:
        conv_id = chat_db.get_or_create_conversation(item_id, uid, owner_uid)
    except Exception as e:
        flash(f"创建会话失败: {e}", "error")
        return redirect(url_for("home"))

    # AJAX 请求返回 JSON，浏览器直接请求则重定向
    if request.headers.get("Accept", "").startswith("application/json"):
        return jsonify({"success": True, "conv_id": conv_id})

    return redirect(url_for("chat.room", conversation_id=conv_id))


# ------------------------------------------------------------------
#  发起会话 API（JSON，供 AJAX 使用）
# ------------------------------------------------------------------

@required_login
@chat_bp.route("/api/start/<int:item_id>")
def api_start_conversation(item_id):
    """通过物品 ID 创建/获取会话，返回 JSON。"""
    uid = session.get("uid")

    try:
        owner_uid = chat_db.get_lost_item_owner(item_id)
        if owner_uid is None:
            owner_uid = chat_db.get_found_item_owner(item_id)
        if owner_uid is None:
            owner_uid = chat_db.get_goods_owner(item_id)

        if owner_uid is None:
            return jsonify({"success": False, "message": "物品不存在或已被删除"}), 404

        if owner_uid == uid:
            return jsonify({"success": False, "message": "不能与自己聊天"}), 400

        conv_id = chat_db.get_or_create_conversation(item_id, uid, owner_uid)
        return jsonify({"success": True, "conv_id": conv_id})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "message": str(e)}), 500


@required_login
@chat_bp.route("/start-with-user", methods=["POST"])
def start_conversation_with_user():
    """直接与某用户发起对话（不通过具体物品）"""
    uid = session.get("uid")
    data = request.get_json() or {}
    target_uid = data.get("target_uid")

    if not target_uid:
        return jsonify({"success": False, "message": "缺少目标用户"}), 400
    try:
        target_uid = int(target_uid)
    except (TypeError, ValueError):
        return jsonify({"success": False, "message": "无效的用户ID"}), 400

    if target_uid == uid:
        return jsonify({"success": False, "message": "不能与自己聊天"}), 400

    # 验证目标用户存在
    try:
        from dal.User_SQL import User_SQL
        user_sql = User_SQL()
        if user_sql.find_user_public(target_uid) is None:
            return jsonify({"success": False, "message": "用户不存在"}), 404
    except Exception:
        pass

    try:
        conv_id = chat_db.get_or_create_direct_conversation(uid, target_uid)
        return jsonify({"success": True, "conv_id": conv_id})
    except Exception as e:
        return jsonify({"success": False, "message": f"创建会话失败: {e}"}), 500


# ------------------------------------------------------------------
#  聊天室页面
# ------------------------------------------------------------------

@required_login
@chat_bp.route("/<int:conversation_id>")
def room(conversation_id):
    """聊天页面"""
    uid = session.get("uid")
    try:
        messages = chat_db.get_messages(conversation_id, uid)
    except PermissionError:
        flash("无权访问此会话", "error")
        return redirect(url_for("chat.list_conversations"))

    # 从 participants 表获取对方用户信息
    other = chat_db.get_conversation_other_participant(conversation_id, uid)
    if other:
        other_uid = other["uid"]
        other_name = other["username"] or "对方"
    else:
        other_uid = None
        other_name = "对方"

    return render_template("chat/room.html",
                           conversation_id=conversation_id,
                           messages=messages,
                           current_uid=uid,
                           other_name=other_name,
                           other_uid=other_uid,
                           active_tab="lost",
                           default_route="home")


# ------------------------------------------------------------------
#  会话信息 API
# ------------------------------------------------------------------

@required_login
@chat_bp.route("/<int:conversation_id>/info")
def conversation_info(conversation_id):
    """获取会话信息 JSON（对方用户名等）"""
    uid = session.get("uid")
    try:
        # 先验证当前用户是会话参与者
        chat_db.get_messages(conversation_id, uid, limit=0)
    except PermissionError:
        return jsonify({"error": "无权访问此会话"}), 403
    other = chat_db.get_conversation_other_participant(conversation_id, uid)
    if other:
        return jsonify({
            "other_uid": other["uid"],
            "other_name": other["username"] or "对方",
        })
    return jsonify({"other_uid": None, "other_name": "对方"})


# ------------------------------------------------------------------
#  发送 & 接收消息
# ------------------------------------------------------------------

@required_login
@chat_bp.route("/<int:conversation_id>/send", methods=["POST"])
def send_message(conversation_id):
    """发送消息（支持传统表单和 AJAX JSON）。"""
    uid = session.get("uid")

    # 兼容 JSON 和 form 两种提交方式
    if request.is_json:
        content = (request.get_json() or {}).get("content", "").strip()
    else:
        content = request.form.get("content", "").strip()

    if not content:
        if request.is_json:
            return jsonify({"error": "消息不能为空"}), 400
        flash("消息不能为空", "error")
        return redirect(url_for("chat.room", conversation_id=conversation_id))

    try:
        msg_id = chat_db.send_message(conversation_id, uid, content)
    except PermissionError as e:
        if request.is_json:
            return jsonify({"error": str(e)}), 403
        flash(str(e), "error")
        return redirect(url_for("chat.room", conversation_id=conversation_id))
    except Exception as e:
        traceback.print_exc()
        if request.is_json:
            return jsonify({"error": str(e)}), 500
        flash(f"发送失败: {e}", "error")
        return redirect(url_for("chat.room", conversation_id=conversation_id))

    if request.is_json:
        return jsonify({"success": True, "message_id": msg_id})

    return redirect(url_for("chat.room", conversation_id=conversation_id))


@required_login
@chat_bp.route("/<int:conversation_id>/messages")
def get_messages(conversation_id):
    """获取消息列表 JSON（供轮询/刷新使用）。"""
    uid = session.get("uid")
    try:
        messages = chat_db.get_messages(conversation_id, uid)
    except PermissionError:
        return jsonify({"error": "无权查看此会话"}), 403
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500
    result = []
    for m in messages:
        result.append({
            "id": m["id"],
            "sender_uid": m["sender_uid"],
            "username": m.get("username", ""),
            "content": m["content"],
            "created_at": str(m.get("created_at", "")),
        })
    return jsonify(result)
