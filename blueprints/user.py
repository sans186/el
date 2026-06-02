from flask import render_template, session, redirect, url_for, request, jsonify
from flask.blueprints import Blueprint
from SQL.User_SQL import User_SQL

user_bp = Blueprint("user", __name__)


@user_bp.route("/page")
def user_page():
    """个人中心页面"""
    if not session.get('login'):
        return redirect(url_for('index'))

    uid = session.get('uid')
    if not uid:
        return redirect(url_for('index'))

    user_sql = User_SQL()
    raw_user = user_sql.find_user(uid)
    if raw_user is None:
        session.clear()
        return redirect(url_for('index'))

    user_keys = ['uid', 'username', 'age', 'gender', 'campus',
                 'lost_posted_count', 'found_reported_count',
                 'handover_success_count', 'goods_on_sale_count',
                 'goods_sold_count', 'credit_score']
    user_dict = dict(zip(user_keys, raw_user))

    return render_template('user/profile.html',
                           active_tab='user',
                           default_route='personal',
                           user=user_dict)


@user_bp.route("/update_profile", methods=['POST'])
def update_profile():
    """更新用户基本资料（AJAX接口）"""
    if not session.get('login'):
        return jsonify({'success': False, 'message': '未登录'}), 401

    uid = session.get('uid')
    if not uid:
        return jsonify({'success': False, 'message': '用户标识丢失'}), 400

    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': '无效的请求数据'}), 400

    allowed_fields = ['username', 'age', 'gender', 'campus']
    user_sql = User_SQL()

    for field in allowed_fields:
        if field in data:
            value = data[field]
            if field == 'username':
                if not value or not value.strip():
                    return jsonify({'success': False, 'message': '用户名不能为空'}), 400
                value = value.strip()
            elif field == 'age':
                try:
                    value = int(value)
                    if value <= 0 or value > 150:
                        raise ValueError
                except (TypeError, ValueError):
                    return jsonify({'success': False, 'message': '年龄不合法'}), 400
            elif field == 'gender':
                if value not in ('男', '女', '其他', '保密'):
                    return jsonify({'success': False, 'message': '性别不合法'}), 400
            elif field == 'campus':
                if value and value not in ('仙林', '鼓楼', '浦口', '苏州'):
                    return jsonify({'success': False, 'message': '校区不合法'}), 400
            try:
                user_sql.update_user_info(uid, field, value)
            except Exception as e:
                return jsonify({'success': False, 'message': f'更新失败: {str(e)}'}), 500

    return jsonify({'success': True, 'message': '更新成功'})


@user_bp.route("/settings")
def settings():
    """设置页面"""
    if not session.get('login'):
        return redirect(url_for('index'))

    uid = session.get('uid')
    if not uid:
        return redirect(url_for('index'))

    user_sql = User_SQL()
    raw_user = user_sql.find_user(uid)
    if raw_user is None:
        session.clear()
        return redirect(url_for('index'))

    # 字段顺序必须与数据库返回的元组一致
    user_keys = ['uid', 'username', 'age', 'gender', 'campus',
                 'lost_posted_count', 'found_reported_count',
                 'handover_success_count', 'goods_on_sale_count',
                 'goods_sold_count', 'credit_score']
    user_dict = dict(zip(user_keys, raw_user))

    return render_template('user/settings.html',
                           active_tab='user',
                           default_route='profile',
                           user=user_dict)