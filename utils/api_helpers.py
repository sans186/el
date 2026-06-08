# utils/api_helpers.py
import logging
from functools import wraps
from flask import session, request, jsonify, current_app

logger = logging.getLogger(__name__)

# ---------- 装饰器 ----------
def api_error_handler(f):
    """自动捕获异常，统一返回 {'code': -1, 'message': str(e)}"""
    @wraps(f)
    def wrapper(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except Exception as e:
            current_app.logger.exception(f"[API] {request.path}: {e}")
            return jsonify({"code": -1, "message": str(e)})
    return wrapper


# ---------- 参数获取工具 ----------
def get_uid():
    """统一获取当前用户 uid"""
    return session.get("uid")


def get_pagination():
    """获取并清洗分页参数，返回 (page, per_page)"""
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 20, type=int)
    page = max(page, 1)
    per_page = max(1, min(per_page, 100))   # 限制 1～100
    return page, per_page


# ---------- 响应封装 ----------
def success(data=None, message="ok", **extra):
    """成功响应"""
    resp = {"code": 0, "message": message}
    if data is not None:
        resp["data"] = data
    resp.update(extra)          # 支持 total / keyword 等额外字段
    return jsonify(resp)


def fail(message="error", code=-1):
    """失败响应"""
    return jsonify({"code": code, "message": message})