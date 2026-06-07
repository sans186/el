from flask import Blueprint, request, render_template, redirect, session, url_for, flash

from dal.Feedback_SQL import Feedback_SQL
from utils.auth_decorators import required_login

feedback_db = Feedback_SQL()
feedback_bp = Blueprint("feedback", __name__)


@required_login
@feedback_bp.route("/")
def list_feedbacks():
    """我的反馈列表"""
    uid = session.get("uid")
    feedbacks = feedback_db.get_user_feedbacks(uid)
    return render_template("feedback/list.html",
                           feedbacks=feedbacks,
                           active_tab="user",
                           default_route="profile")


@required_login
@feedback_bp.route("/create", methods=["GET", "POST"])
def create_feedback():
    """提交新反馈"""
    if request.method == "POST":
        uid = session.get("uid")
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        fb_type = request.form.get("type", "other").strip()

        if not title or not content:
            flash("请填写反馈标题和内容", "error")
            return render_template("feedback/create.html",
                                   active_tab="user",
                                   default_route="profile")

        try:
            feedback_id = feedback_db.submit_feedback(uid, title, content, fb_type)
            flash(f"反馈 #{feedback_id} 已提交，客服将尽快回复", "success")
            return redirect(url_for("feedback.list_feedbacks"))
        except Exception as e:
            flash(f"提交失败: {e}", "error")
            return render_template("feedback/create.html",
                                   active_tab="user",
                                   default_route="profile")

    return render_template("feedback/create.html",
                           active_tab="user",
                           default_route="profile")


@required_login
@feedback_bp.route("/<int:feedback_id>")
def detail(feedback_id):
    """反馈详情（含回复时间线）"""
    fb = feedback_db.get_feedback_detail(feedback_id)
    if not fb:
        flash("反馈不存在", "error")
        return redirect(url_for("feedback.list_feedbacks"))

    replies = feedback_db.get_feedback_replies(feedback_id)
    return render_template("feedback/detail.html",
                           feedback=fb,
                           replies=replies,
                           active_tab="user",
                           default_route="profile")


@required_login
@feedback_bp.route("/<int:feedback_id>/reply", methods=["POST"])
def add_reply(feedback_id):
    """用户追加回复"""
    uid = session.get("uid")
    content = request.form.get("content", "").strip()
    if not content:
        flash("回复内容不能为空", "error")
        return redirect(url_for("feedback.detail", feedback_id=feedback_id))

    try:
        feedback_db.add_feedback_reply(feedback_id, uid, content, is_staff=False)
        flash("回复已发送", "success")
    except Exception as e:
        flash(f"回复失败: {e}", "error")

    return redirect(url_for("feedback.detail", feedback_id=feedback_id))


@required_login
@feedback_bp.route("/<int:feedback_id>/convert-to-chat", methods=["POST"])
def convert_to_chat(feedback_id):
    """将反馈转为在线客服对话"""
    uid = session.get("uid")
    fb = feedback_db.get_feedback_detail(feedback_id)
    if not fb or fb["uid"] != uid:
        flash("反馈不存在或无权操作", "error")
        return redirect(url_for("feedback.list_feedbacks"))

    from dal.Chat_SQL import Chat_SQL
    chat_db = Chat_SQL()

    try:
        conv_id = chat_db.get_or_create_support_conversation(uid)
        chat_db.link_conversation_to_feedback(conv_id, feedback_id)
        auto_msg = f"【来自反馈 #{feedback_id}】\n标题: {fb['title']}\n类型: {fb['type']}\n\n{fb['content']}"
        chat_db.send_message(conv_id, uid, auto_msg)
        flash("已转为在线客服对话", "success")
        return redirect(url_for("chat.room", conversation_id=conv_id))
    except Exception as e:
        flash(f"转换失败: {e}", "error")
        return redirect(url_for("feedback.detail", feedback_id=feedback_id))
