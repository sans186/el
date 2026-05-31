from datetime import datetime

from flask import Blueprint, request, render_template, redirect, session, url_for, flash

from SQL.Both_find_and_lost import Both_find_and_lost
from SQL.Find_SQL import Find_SQL
from src.tools.ai_tool import AITool
from src.tools.user_tool import User_tool
from GaoDe_Map.views import get_nearby_stations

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
            return render_template('find/publish.html')

        find_id = user_tool.get_next_find_id()
        saved_paths = user_tool.insert_find_images(find_id, images)
        ai_description = AITool.analyze_images(saved_paths)

        if not found_time:
            found_time = datetime.now().strftime('%Y-%m-%dT%H:%M')
        if not location:
            location = "未知"
        if not description:
            description = ai_description or "无"

        try:
            find_db.report_found_item(uid, found_time, location, description, find_id)
            matches = cross_db.try_match_found_lost(find_id)
            session['match_results'] = {
                'source_type': 'found',
                'source_id': find_id,
                'matches': matches,
            }

            # 根据用户选择的处理方式决定后续跳转
            action = request.form.get('action', 'keep_in_place')

            if action == 'take_to_station':
                lat = request.form.get('lat', '')
                lng = request.form.get('lng', '')
                if not lat or not lng:
                    flash('请允许浏览器获取位置后重试，或将物品留在原地', 'warning')
                    return redirect(url_for('match.result'))
                session['nav_item_id'] = find_id
                session['nav_lat'] = float(lat)
                session['nav_lng'] = float(lng)
                flash('物品已入库，请选择附近招领点进行导航', 'success')
                return redirect(url_for('find.navigate'))

            # 默认：放在原地
            flash('发布成功', 'success')
            return redirect(url_for('match.result'))

        except Exception as e:
            flash(f'发布失败: {e},请重试', 'error')
            return render_template('find/publish.html')

    return render_template('find/publish.html')


@required_login
@find_bp.route('/navigate')
def navigate():
    """导航至附近线下失物招领点页面。"""
    item_id = session.get('nav_item_id')
    user_lat = session.get('nav_lat')
    user_lng = session.get('nav_lng')

    if not item_id or user_lat is None or user_lng is None:
        flash('导航信息缺失，请重新上报物品', 'error')
        return redirect(url_for('home'))

    stations = get_nearby_stations(user_lat, user_lng)

    return render_template('find/navigate.html',
                           item_id=item_id,
                           user_lat=user_lat,
                           user_lng=user_lng,
                           stations=stations)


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
