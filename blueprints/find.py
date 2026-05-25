from datetime import datetime

from flask import Blueprint, request, render_template, redirect, session, url_for, flash

from SQL.Both_find_and_lost import Both_find_and_lost
from SQL.Find_SQL import Find_SQL
from src.tools.ai_tool import AITool
from src.tools.user_tool import User_tool

find_db = Find_SQL()
cross_db = Both_find_and_lost()

find_bp = Blueprint("find", __name__)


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
        uid = session.get("uid")
        user_tool = User_tool(uid)

        found_time = request.form.get('found_time')
        location = request.form.get('location')
        description = request.form.get('description')
        images = request.files.getlist('images')

        if not images or not any(img.filename for img in images):
            flash('请上传图片', 'error')
            return render_template('find_upload.html')

        # 1. 从 config.json 获取下一个 ID 并自动递增
        find_id = user_tool.get_next_find_id()

        # 2. 保存图片至 static/users/{uid}/upload/find/{find_id}/
        saved_paths = user_tool.insert_find_images(find_id, images)

        # 3. AI 识别图片生成描述
        ai_description = AITool.analyze_images(saved_paths)

        if not found_time:
            found_time = datetime.now().strftime('%Y-%m-%dT%H:%M')
        if not location:
            location = "未知"
        if not description:
            description = ai_description or "无"

        try:
            # 4. 写入数据库（传入 find_id 使 DB 记录与文件目录 ID 一致）
            find_db.report_found_item(uid, found_time, location, description, find_id)
            # 5. 自动匹配失主失物库
            matches = cross_db.try_match_found_lost(find_id)
            session['match_results'] = {
                'source_type': 'found',
                'source_id': find_id,
                'matches': matches,
            }
            flash('发布成功', 'success')
            return redirect(url_for('home'))
        except Exception as e:
            flash(f'发布失败: {e},请重试', 'error')
            return render_template('find_upload.html')

    return render_template('find_upload.html')


@required_login
@find_bp.route('/delete/<int:report_id>')
def delete_report(report_id):
    """删除寻物启事"""
    try:
        find_db.delete_found_item(report_id)
        flash('寻物启事已删除', 'success')
        return redirect(url_for('home'))
    except Exception as e:
        flash(f'删除失败: {e},请重试', 'error')
        return redirect(url_for('home'))