import time
from datetime import datetime

from flask import Blueprint, request, render_template, redirect, session, url_for, flash

"""数据库模块导入"""
from SQL.Find_SQL import Find_SQL
from SQL.Both_find_and_lost import Both_find_and_lost
find_db = Find_SQL()
cross_db = Both_find_and_lost()
# =================================================

find_bp=Blueprint("find",__name__)
def required_login(func):
    def wrapper(*args, **kwargs):
        if session.get("login") and session.get("uid"):
            return func(*args, **kwargs)
        else:
            return redirect(url_for("auth.login"))
    return wrapper

@required_login
@find_bp.route("/upload", methods=['GET', 'POST'])
def report_found_item():
    if request.method == 'POST':
        found_time=request.form.get('found_time')
        location=request.form.get('location')
        description=request.form.get('description')
        images=request.files.getlist('images')

        if not found_time:
            found_time=datetime.strptime(time.localtime(), '%Y-%m-%dT%H:%M')
        if not location:
            # =======后续接入地图api自动获取===========
            location="未知"
        if not description:
            # =======后续接入ai处理==================
            description="无"

        try:
            find_db.report_found_item(session["uid"], found_time, location, description, images)
            flash('发布成功', 'success')
            return redirect(url_for('index'))
        except Exception as e:
            flash(f'发布失败:{e},请重试', 'error')
            return render_template('find_upload.html')

    return render_template('find_upload.html')

@required_login
@find_bp.route('/delete/<int:report_id>')
def delete_report(report_id):
    """删除寻物启事"""
    try:
        find_db.delete_found_item(report_id)
        flash('寻物启事已删除', 'success')
        return redirect(url_for('index'))
    except Exception as e:
        flash(f'删除失败:{e},请重试', 'error')
        return redirect(url_for('index'))