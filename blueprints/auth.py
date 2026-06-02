from flask import Blueprint, render_template, request, redirect, url_for, flash, session
import re
import bcrypt

from SQL.Account_SQL import Account_SQL

auth_bp = Blueprint("auth", __name__)
account_db = Account_SQL()


class Tools:
    @staticmethod
    def get_hash_answer(answer):
        salt = bcrypt.gensalt()
        hashed = bcrypt.hashpw(answer.encode('utf-8'), salt)
        return hashed.decode('utf-8')

    @staticmethod
    def get_hash_password(password):
        salt = bcrypt.gensalt()
        hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
        return hashed.decode('utf-8')

    @staticmethod
    def check_phone_number(phone_number):
        return re.match(r"^1[3-9]\d{9}$", phone_number)

    @staticmethod
    def check_password(password):
        return re.match(r"^[a-zA-Z0-9]{6,20}$", password)

    @staticmethod
    def verify_password(stored_password, password):
        return bcrypt.checkpw(password.encode(), stored_password.encode())


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        phone_number = request.form.get("phone_number")
        password = request.form.get("password")
        db = account_db

        # 增加手机号格式校验（可选，但更友好）
        if not Tools.check_phone_number(phone_number):
            flash("手机号格式错误", "error")
            return render_template("auth/login.html")

        account = db.find_account("phone_number", phone_number)
        if not account:
            flash("用户不存在", "error")
            return render_template("auth/login.html")

        if Tools.verify_password(account.password, password):
            try:
                session["phone_number"] = phone_number
                session["uid"] = account.uid
                session["login"] = True

                # 检查站点管理者角色
                try:
                    from SQL.Station_SQL import Station_SQL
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


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        phone_number = request.form.get("phone_number")
        password = request.form.get("password")
        password_again = request.form.get("password_again")
        answer = request.form.get("answer")
        db = account_db

        if not Tools.check_phone_number(phone_number):
            flash("手机号格式错误", "error")
            return render_template("auth/register.html")
        if not Tools.check_password(password):
            flash("密码格式错误（6-20位字母或数字）", "error")
            return render_template("auth/register.html")
        if password != password_again:
            flash("两次密码不一致", "error")
            return render_template("auth/register.html")
        # 增加密保答案非空校验
        if not answer or not answer.strip():
            flash("密保答案不能为空", "error")
            return render_template("auth/register.html")

        account = db.find_account("phone_number", phone_number)
        if account:
            flash("用户已存在", "error")
            return render_template("auth/register.html")

        hashed_pwd = Tools.get_hash_password(password)
        hashed_ans = Tools.get_hash_answer(answer)

        db.create_account(phone_number, hashed_pwd, hashed_ans)
        flash("注册成功", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/register.html")


@auth_bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@auth_bp.route("/find_pwd", methods=["GET", "POST"])
def find_pwd():
    if request.method == "POST":
        phone_number = request.form.get("phone_number")
        answer = request.form.get("answer")
        db = account_db
        account = db.find_account("phone_number", phone_number)
        if not account:
            flash("用户不存在", "error")
            return render_template("auth/forgot_password.html")
        if Tools.verify_password(account.answer, answer):
            session["reset_phone"] = phone_number
            return redirect(url_for("auth.change_pwd"))
        else:
            flash("答案错误", "error")
            return render_template("auth/forgot_password.html")
    return render_template("auth/forgot_password.html")


@auth_bp.route("/change_pwd", methods=["GET", "POST"])
def change_pwd():
    reset_phone = session.get("reset_phone")
    if not reset_phone:
        flash("请先验证密保问题", "error")
        return redirect(url_for("auth.find_pwd"))

    if request.method == "POST":
        password = request.form.get("password")
        password_again = request.form.get("password_again")
        if not Tools.check_password(password):
            flash("密码格式错误（6-20位字母或数字）", "error")
            return render_template("auth/reset_password.html")
        if password != password_again:
            flash("两次密码不一致", "error")
            return render_template("auth/reset_password.html")

        db = account_db
        account = db.find_account("phone_number", reset_phone)
        if account:
            db.change_pwd(account.uid, Tools.get_hash_password(password))
            session.pop("reset_phone", None)
            flash("修改成功，请重新登录", "success")
            return redirect(url_for("auth.login"))
        else:
            flash("账户异常，请重新验证", "error")
            session.pop("reset_phone", None)
            return redirect(url_for("auth.find_pwd"))

    return render_template("auth/reset_password.html")