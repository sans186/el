# blueprints/auth.py
import re
import bcrypt
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, current_app

from dal.Account_SQL import Account_SQL
from dal.Station_SQL import Station_SQL
from utils.email_utils import EmailVerification
from utils.api_helpers import success, fail          # 复用统一响应工具

auth_bp = Blueprint("auth", __name__)
account_db = Account_SQL()


# ─── 密码/邮箱工具 ─────────────────────────────────
def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')

def verify_password(stored: str, password: str) -> bool:
    return bcrypt.checkpw(password.encode(), stored.encode())

def is_valid_email(email: str) -> bool:
    return re.match(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", email) is not None

def is_valid_password(password: str) -> bool:
    return re.match(r"^\S{6,20}$", password) is not None


# ─── 公共校验（页面级）────────────────────────────
def validate_registration_form(email, password, password_again):
    """返回 (is_valid, error_flash_message) 用于页面表单"""
    if not is_valid_email(email):
        return False, "邮箱格式错误"
    if not is_valid_password(password):
        return False, "密码格式错误（6-20位，不能包含空格）"
    if password != password_again:
        return False, "两次密码不一致"
    return True, ""


# ─── 注册 ────────────────────────────────────────
@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password")
        password_again = request.form.get("password_again")
        code = request.form.get("code")

        # 表单校验
        valid, error_msg = validate_registration_form(email, password, password_again)
        if not valid:
            flash(error_msg, "error")
            return render_template("auth/register.html")

        # 验证码
        if not EmailVerification.verify_code(email, code):
            flash("验证码错误或已过期", "error")
            return render_template("auth/register.html")

        # 检查是否已注册
        if account_db.find_account("email", email):
            flash("该邮箱已注册", "error")
            return render_template("auth/register.html")

        # 创建账户
        account_db.create_account(email, hash_password(password))
        flash("注册成功，请登录", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html")


# ─── 登录 ────────────────────────────────────────
@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        login_id = request.form.get("login_id", "").strip()
        password = request.form.get("password")

        if not login_id:
            flash("请输入邮箱或手机号", "error")
            return render_template("auth/login.html")

        account = account_db.find_account_by_login(login_id)
        if not account:
            flash("用户不存在", "error")
            return render_template("auth/login.html")

        if not verify_password(account.password, password):
            flash("密码错误", "error")
            return render_template("auth/login.html")

        # 登录成功，设置会话
        session["uid"] = account.uid
        session["login"] = True
        session["phone_number"] = account.phone_number or ""
        session["email"] = account.email or ""

        # 查询角色（安全降级：如果查询失败，角色置为 False）
        try:
            station_sql = Station_SQL()
            is_station_mgr = station_sql.has_role(account.uid, "station_manager")
            if not is_station_mgr:
                # 回退检查：如果用户管理至少一个站点，自动授予角色
                managed = station_sql.get_managed_stations(account.uid)
                if managed:
                    station_sql.assign_role(account.uid, "station_manager")
                    is_station_mgr = True
                    current_app.logger.info(f"Auto-assigned station_manager role to uid={account.uid}")
            session["is_station_manager"] = is_station_mgr
            session["is_admin"] = station_sql.has_role(account.uid, "admin")
        except Exception as e:
            current_app.logger.warning(f"Failed to query roles for uid={account.uid}: {e}")
            session["is_station_manager"] = False
            session["is_admin"] = False

        flash("登录成功", "success")
        return redirect(url_for("index"))

    return render_template("auth/login.html")


# ─── 退出 ────────────────────────────────────────
@auth_bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


# ─── 发送邮箱验证码 ──────────────────────────────
@auth_bp.route("/send_email_code", methods=["POST"])
def send_email_code():
    email = request.form.get("email", "").strip().lower()
    if not email:
        return fail("邮箱不能为空", code=400)

    if not is_valid_email(email):
        return fail("邮箱格式错误", code=400)

    # 先检查邮箱是否已被注册
    if account_db.find_account("email", email):
        return fail("该邮箱已被注册", code=409)

    is_limited, msg = EmailVerification.is_rate_limited(email)
    if is_limited:
        return fail(msg, code=429)

    code = EmailVerification.generate_code()
    success_flag, result = EmailVerification.send_verification_email(email, code)
    if not success_flag:
        return fail(f"发送失败: {result}", code=500)

    EmailVerification.save_code(email, code)
    EmailVerification.increment_rate_limit(email)
    return success(message="验证码已发送")


# ─── 重置密码 ────────────────────────────────────
@auth_bp.route("/reset_pwd", methods=["GET", "POST"])
def reset_pwd():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        code = request.form.get("code")
        password = request.form.get("password")
        password_again = request.form.get("password_again")

        # 邮箱格式
        if not is_valid_email(email):
            flash("邮箱格式错误", "error")
            return render_template("auth/reset_pwd.html")

        account = account_db.find_account("email", email)
        if not account:
            flash("该邮箱未注册", "error")
            return render_template("auth/reset_pwd.html")

        if not EmailVerification.verify_code(email, code):
            flash("验证码错误或已过期", "error")
            return render_template("auth/reset_pwd.html")

        # 密码校验（复用与注册相同的逻辑）
        if not is_valid_password(password):
            flash("密码格式错误（6-20位，不能包含空格）", "error")
            return render_template("auth/reset_pwd.html")
        if password != password_again:
            flash("两次密码不一致", "error")
            return render_template("auth/reset_pwd.html")

        account_db.change_pwd(account.uid, hash_password(password))
        flash("密码重置成功，请登录", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/reset_pwd.html")