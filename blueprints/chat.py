from flask import Blueprint, request, render_template, redirect, session, url_for, flash, jsonify

from SQL.Chat_SQL import Chat_SQL

chat_db = Chat_SQL()
chat_bp = Blueprint("chat", __name__)


def required_login(func):
    def wrapper(*args, **kwargs):
        if session.get("login") and session.get("uid"):
            return func(*args, **kwargs)
        else:
            return redirect(url_for("auth.login"))
    return wrapper


@required_login
@chat_bp.route("/start/<int:item_id>")
def start_conversation(item_id):
    """
    从失物详情页发起聊天。
    根据 item_id 找到物品所有者，与当前用户创建/获取会话，跳转至聊天页。
    """
    uid = session.get("uid")

    # 尝试从 lost_item 找所有者；若找不到则尝试 found_item
    owner_uid = chat_db.get_lost_item_owner(item_id)
    if owner_uid is None:
        owner_uid = chat_db.get_found_item_owner(item_id)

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

    return redirect(url_for("chat.room", conversation_id=conv_id))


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
    user_sql = None
    try:
        from SQL.User_SQL import User_SQL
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


@required_login
@chat_bp.route("/<int:conversation_id>")
def room(conversation_id):
    """聊天页面"""
    uid = session.get("uid")
    messages = chat_db.get_messages(conversation_id)

    # 确定对方用户名（从消息中找第一条例外的发送者）
    other_name = "对方"
    other_uid = None
    for m in messages:
        if m['sender_uid'] != uid:
            other_name = m.get('username', '对方')
            other_uid = m['sender_uid']
            break

    return render_template("chat/room.html",
                           conversation_id=conversation_id,
                           messages=messages,
                           current_uid=uid,
                           other_name=other_name,
                           other_uid=other_uid,
                           active_tab="lost",
                           default_route="lost")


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
        chat_db.send_message(conversation_id, uid, content)
    except Exception as e:
        if request.is_json:
            return jsonify({"error": str(e)}), 500
        flash(f"发送失败: {e}", "error")
        return redirect(url_for("chat.room", conversation_id=conversation_id))

    if request.is_json:
        return jsonify({"success": True})

    return redirect(url_for("chat.room", conversation_id=conversation_id))


@required_login
@chat_bp.route("/<int:conversation_id>/messages")
def get_messages(conversation_id):
    """获取消息列表 JSON（供轮询/刷新使用）。"""
    messages = chat_db.get_messages(conversation_id)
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
