from flask import Blueprint, request, render_template, redirect, session, url_for, flash, jsonify
from services.find_service import FindService
from GaoDe_Map.views import get_nearby_stations
from utils.auth_decorators import required_login          # ← 改


find_bp = Blueprint("find", __name__)
service = FindService()


@find_bp.route("/detail")
def find_detail_page():
    """寻物启事详情页（lost_item 表）。
    URL: /find/detail?id={lost_id}
    页面通过 JS fetch /lost/api/detail/{id}?type=seeking 获取数据。
    """
    return render_template('find/find_detail.html')


@find_bp.route("/upload", methods=['GET', 'POST'])
@required_login
def report_found_item():
    if request.method == 'POST':
        uid = session.get("uid")
        lat = request.form.get('lat', '')
        lng = request.form.get('lng', '')
        wants_json = request.headers.get('Accept', '') == 'application/json'

        result = service.upload_found_item(uid, request.form, request.files)
        if not result['success']:
            if wants_json:
                return jsonify({'success': False, 'message': result.get('error', '发布失败')}), 400
            flash(result.get('error', '发布失败'), 'error')
            return render_template('find/upload.html')

        session['match_results'] = {
            'source_type': 'found',
            'source_id': result['found_id'],
            'matches': result['matches'],
        }

        action = request.form.get('action', 'keep_in_place')
        if action == 'take_to_station':
            if not lat or not lng:
                if wants_json:
                    return jsonify({'success': False, 'message': '请允许浏览器获取位置后重试，或将物品留在原地'}), 400
                flash('请允许浏览器获取位置后重试，或将物品留在原地', 'warning')
                return redirect(url_for('match.result'))
            session['nav_item_id'] = result['found_id']
            session['nav_lat'] = float(lat)
            session['nav_lng'] = float(lng)
            if wants_json:
                return jsonify({
                    'success': True,
                    'found_id': result['found_id'],
                    'redirect': url_for('find.navigate'),
                    'message': '物品已入库，请选择附近招领点进行导航'
                })
            flash('物品已入库，请选择附近招领点进行导航', 'success')
            return redirect(url_for('find.navigate'))

        if wants_json:
            return jsonify({
                'success': True,
                'found_id': result['found_id'],
                'redirect': url_for('match.result'),
                'message': '发布成功'
            })
        flash('发布成功', 'success')
        return redirect(url_for('match.result'))
    return render_template('find/upload.html')


@find_bp.route('/navigate')
@required_login
def navigate():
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


@find_bp.route('/delete/<int:report_id>')
@required_login
def delete_report(report_id):
    uid = session.get("uid")
    result = service.delete_report(uid, report_id)
    if result['success']:
        flash('寻物启事已删除', 'success')
    else:
        flash(f'删除失败: {result["error"]}', 'error')
    return redirect(url_for('home'))