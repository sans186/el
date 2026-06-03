"""
认证装饰器 —— 统一的登录验证装饰器
"""
from functools import wraps
from flask import session, redirect, url_for, jsonify


def required_login(func):
    """页面路由：未登录重定向到登录页"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if session.get("login") and session.get("uid"):
            return func(*args, **kwargs)
        return redirect(url_for("auth.login"))
    return wrapper


def login_required_api(func):
    """API 路由：未登录返回 401 JSON"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if session.get("login") and session.get("uid"):
            return func(*args, **kwargs)
        return jsonify({"code": -1, "message": "请先登录"}), 401
    return wrapper