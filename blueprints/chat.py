import traceback

from flask import Blueprint, request, render_template, redirect, session, url_for, flash, jsonify

from services.chat_service import ChatService
from utils.auth_decorators import required_login

chat_service = ChatService()
chat_bp = Blueprint("chat", __name__)


# ══════════════════════════════════════════════════════════════════
#  会话列表（页面 + API）
# ══════════════════════════════════════════════════════════════════

@required_login
@chat_bp.route("/list")
def list_conversations():
    uid = session.get("uid")
    source_type = request.args.get("type") or "lost_found"
    if source_type not in ("lost_found", "goods"):
        source_type = "lost_found"
    conversations = chat_service.get_conversations(uid, source_type=source_type)
    return render_template("chat/list.html",
                           conversations=conversations,
                           current_uid=uid,
                           current_type=source_type,
                           active_tab="lost",
                           default_route="home")


@required_login
@chat_bp.route("/api/conversations")
def api_conversations():
    uid = session.get("uid")
    source_type = request.args.get("type") or None
    if source_type not in (None, "lost_found", "goods"):
        source_type = None
    return jsonify(chat_service.get_conversations(uid, source_type=source_type))


# ══════════════════════════════════════════════════════════════════
#  置顶 / 取消置顶
# ══════════════════════════════════════════════════════════════════

@required_login
@chat_bp.route("/<int:conversation_id>/pin", methods=["POST"])
def pin_conversation(conversation_id):
    uid = session.get("uid")
    ok = chat_service.pin_conversation(conversation_id, uid)
    if ok:
        return jsonify({"success": True})
    return jsonify({"success": False, "message": "会话不存在或无权操作"}), 404


@required_login
@chat_bp.route("/<int:conversation_id>/unpin", methods=["POST"])
def unpin_conversation(conversation_id):
    uid = session.get("uid")
    ok = chat_service.unpin_conversation(conversation_id, uid)
    if ok:
        return jsonify({"success": True})
    return jsonify({"success": False, "message": "会话不存在或无权操作"}), 404


# ══════════════════════════════════════════════════════════════════
#  删除会话
# ══════════════════════════════════════════════════════════════════

@required_login
@chat_bp.route("/<int:conversation_id>", methods=["DELETE"])
def delete_conversation(conversation_id):
    uid = session.get("uid")
    ok = chat_service.soft_delete_conversation(conversation_id, uid)
    if ok:
        return jsonify({"success": True})
    return jsonify({"success": False, "message": "会话不存在或无权操作"}), 404


# ══════════════════════════════════════════════════════════════════
#  发起会话
# ══════════════════════════════════════════════════════════════════

@required_login
@chat_bp.route("/start/<int:item_id>")
def start_conversation(item_id):
    uid = session.get("uid")
    item_type = request.args.get("type")  # 'seeking' | 'found' | 'goods'
    result = chat_service.start_conversation(uid, item_id, item_type=item_type)

    if not result["success"]:
        flash(result["error"], "error")
        if "自己" in result["error"]:
            return redirect(url_for("lost.lost_page"))
        return redirect(url_for("home"))

    # AJAX 请求返回 JSON，浏览器直接请求则重定向
    if request.headers.get("Accept", "").startswith("application/json"):
        return jsonify({"success": True, "conv_id": result["conv_id"]})

    return redirect(url_for("chat.room", conversation_id=result["conv_id"]))


@required_login
@chat_bp.route("/api/start/<int:item_id>")
def api_start_conversation(item_id):
    uid = session.get("uid")
    item_type = request.args.get("type")  # 'seeking' | 'found' | 'goods'
    result = chat_service.start_conversation(uid, item_id, item_type=item_type)
    if result["success"]:
        return jsonify({"success": True, "conv_id": result["conv_id"]})
    status = 404 if "不存在" in result["error"] else 400
    return jsonify({"success": False, "message": result["error"]}), status


@required_login
@chat_bp.route("/start-with-user", methods=["POST"])
def start_conversation_with_user():
    uid = session.get("uid")
    data = request.get_json() or {}
    target_uid = data.get("target_uid")

    if not target_uid:
        return jsonify({"success": False, "message": "缺少目标用户"}), 400
    try:
        target_uid = int(target_uid)
    except (TypeError, ValueError):
        return jsonify({"success": False, "message": "无效的用户ID"}), 400

    result = chat_service.start_direct_conversation(uid, target_uid)
    if result["success"]:
        return jsonify({"success": True, "conv_id": result["conv_id"]})
    return jsonify({"success": False, "message": result["error"]}), 400


@required_login
@chat_bp.route("/start-support", methods=["POST"])
def start_support_chat():
    uid = session.get("uid")
    result = chat_service.start_support_conversation(uid)
    if result["success"]:
        return jsonify({"success": True, "conv_id": result["conv_id"]})
    return jsonify({"success": False, "message": result["error"]}), 500


# ══════════════════════════════════════════════════════════════════
#  聊天室
# ══════════════════════════════════════════════════════════════════

@required_login
@chat_bp.route("/<int:conversation_id>")
def room(conversation_id):
    uid = session.get("uid")
    result = chat_service.get_room_data(uid, conversation_id)

    if not result["success"]:
        flash(result["error"], "error")
        return redirect(url_for("chat.list_conversations"))

    return render_template("chat/room.html",
                           conversation_id=conversation_id,
                           messages=result["messages"],
                           current_uid=uid,
                           other_name=result["other_name"],
                           other_uid=result["other_uid"],
                           conv_context=result["context"],
                           active_tab="lost",
                           default_route="home")


@required_login
@chat_bp.route("/<int:conversation_id>/info")
def conversation_info(conversation_id):
    uid = session.get("uid")
    result = chat_service.get_conversation_info(uid, conversation_id)
    if result["success"]:
        return jsonify({"other_uid": result["other_uid"], "other_name": result["other_name"]})
    return jsonify({"error": result["error"]}), result.get("status", 403)


# ══════════════════════════════════════════════════════════════════
#  发送 & 接收消息
# ══════════════════════════════════════════════════════════════════

@required_login
@chat_bp.route("/<int:conversation_id>/send", methods=["POST"])
def send_message(conversation_id):
    uid = session.get("uid")

    if request.is_json:
        content = (request.get_json() or {}).get("content", "").strip()
    else:
        content = request.form.get("content", "").strip()

    result = chat_service.send_message(uid, conversation_id, content)

    if not result["success"]:
        if request.is_json:
            return jsonify({"error": result["error"]}), result.get("status", 400)
        flash(result["error"], "error")
        return redirect(url_for("chat.room", conversation_id=conversation_id))

    if request.is_json:
        return jsonify({"success": True, "message_id": result["message_id"]})

    return redirect(url_for("chat.room", conversation_id=conversation_id))


@required_login
@chat_bp.route("/<int:conversation_id>/messages")
def get_messages(conversation_id):
    uid = session.get("uid")
    try:
        return jsonify(chat_service.get_messages(uid, conversation_id))
    except PermissionError:
        return jsonify({"error": "无权查看此会话"}), 403
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500
