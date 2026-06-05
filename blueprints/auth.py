from flask import Blueprint, render_template, request, redirect, url_for, flash, session
import re
import bcrypt

from dal.Account_SQL import Account_SQL
from utils.email_utils import EmailVerification

auth_bp = Blueprint("auth", __name__)
account_db = Account_SQL()


class Tools:
    @staticmethod
    def get_hash_password(password):
        salt = bcrypt.gensalt()
        hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
        return hashed.decode('utf-8')

    @staticmethod
    def check_phone_number(phone_number):
        return re.match(r"^1[3-9]\d{9}$", phone_number)

    @staticmethod
    def check_email(email):
        return re.match(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", email)

    @staticmethod
    def check_password(password):
        return re.match(r"^[a-zA-Z0-9]{6,20}$", password)

    @staticmethod
    def verify_password(stored_password, password):
        return bcrypt.checkpw(password.encode(), stored_password.encode())


# ─── 注册 ───────────────────────────────────────────────
@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password")
        password_again = request.form.get("password_again")
        code = request.form.get("code")

        if not Tools.check_email(email):
            flash("邮箱格式错误", "error")
            return render_template("auth/register.html")
        if not Tools.check_password(password):
            flash("密码格式错误（6-20位字母或数字）", "error")
            return render_template("auth/register.html")
        if password != password_again:
            flash("两次密码不一致", "error")
            return render_template("auth/register.html")

        if not EmailVerification.verify_code(email, code):
            flash("验证码错误或已过期", "error")
            return render_template("auth/register.html")

        db = account_db
        existing = db.find_account("email", email)
        if existing:
            flash("该邮箱已注册", "error")
            return render_template("auth/register.html")

        hashed_pwd = Tools.get_hash_password(password)
        db.create_account(email, hashed_pwd)
        flash("注册成功，请登录", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/register.html")


# ─── 登录 ───────────────────────────────────────────────
@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        login_id = request.form.get("login_id", "").strip()
        password = request.form.get("password")

        if not login_id:
            flash("请输入邮箱或手机号", "error")
            return render_template("auth/login.html")

        db = account_db
        account = db.find_account_by_login(login_id)
        if not account:
            flash("用户不存在", "error")
            return render_template("auth/login.html")

        if Tools.verify_password(account.password, password):
            try:
                session["uid"] = account.uid
                session["login"] = True
                session["phone_number"] = account.phone_number or ""
                session["email"] = account.email or ""

                try:
                    from dal.Station_SQL import Station_SQL
                    station_sql = Station_SQL()
                    session["is_station_manager"] = station_sql.has_role(account.uid, "station_manager")
                    session["is_admin"] = station_sql.has_role(account.uid, "admin")
                except Exception:
                    session["is_station_manager"] = False
                    session["is_admin"] = False

                flash("登录成功", "success")
                return redirect(url_for("index"))
            except Exception as e:
                flash(f"登录失败: {e}", "error")
                print(e)
        else:
            flash("密码错误", "error")
            return render_template("auth/login.html")
    return render_template("auth/login.html")


# ─── 退出 ───────────────────────────────────────────────
@auth_bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


# ─── 发送邮箱验证码 ──────────────────────────────────────
@auth_bp.route("/send_email_code", methods=["POST"])
def send_email_code():
    email = request.form.get("email", "").strip().lower()

    if not email:
        return {"success": False, "message": "邮箱不能为空"}, 400

    is_limited, msg = EmailVerification.is_rate_limited(email)
    if is_limited:
        return {"success": False, "message": msg}, 429

    code = EmailVerification.generate_code()
    success, result = EmailVerification.send_verification_email(email, code)

    if success:
        EmailVerification.save_code(email, code)
        EmailVerification.increment_rate_limit(email)
        return {"success": True, "message": "验证码已发送"}
    else:
        return {"success": False, "message": f"发送失败: {result}"}, 500


# ─── 通过邮箱重置密码 ────────────────────────────────────
@auth_bp.route("/reset_pwd", methods=["GET", "POST"])
def reset_pwd():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        code = request.form.get("code")
        password = request.form.get("password")
        password_again = request.form.get("password_again")

        if not Tools.check_email(email):
            flash("邮箱格式错误", "error")
            return render_template("auth/reset_pwd.html")

        db = account_db
        account = db.find_account("email", email)
        if not account:
            flash("该邮箱未注册", "error")
            return render_template("auth/reset_pwd.html")

        if not EmailVerification.verify_code(email, code):
            flash("验证码错误或已过期", "error")
            return render_template("auth/reset_pwd.html")

        if not Tools.check_password(password):
            flash("密码格式错误（6-20位字母或数字）", "error")
            return render_template("auth/reset_pwd.html")
        if password != password_again:
            flash("两次密码不一致", "error")
            return render_template("auth/reset_pwd.html")

        db.change_pwd(account.uid, Tools.get_hash_password(password))
        flash("密码重置成功，请登录", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/reset_pwd.html")
