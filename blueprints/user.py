from flask import render_template, session, redirect, url_for
from flask.blueprints import Blueprint

user_bp = Blueprint("user", __name__)


@user_bp.route("/page")
def user_page():
    """个人中心页面"""
    if not session.get('login'):
        return redirect(url_for('index'))
    return render_template('user/profile.html', active_tab='user', default_route='personal')


@user_bp.route("/settings")
def settings():
    """设置页面"""
    return render_template('user/settings.html', active_tab='user', default_route='profile')