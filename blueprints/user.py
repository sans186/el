from flask import render_template, session, redirect, url_for, request, jsonify
from flask.blueprints import Blueprint
from SQL.User_SQL import User_SQL
from SQL.Goods_SQL import Goods

user_bp = Blueprint("user", __name__)


@user_bp.route("/page")
def user_page():
    """个人中心页面（兼容旧路由，重定向到 /user/<uid>）"""
    if not session.get('login'):
        return redirect(url_for('index'))
    uid = session.get('uid')
    if not uid:
        return redirect(url_for('index'))
    return redirect(url_for('user.user_profile', uid=uid))


@user_bp.route("/<int:uid>")
def user_profile(uid):
    """查看用户个人主页（自己或他人）"""
    viewer_uid = session.get('uid') if session.get('login') else None
    is_self = (viewer_uid == uid)

    user_sql = User_SQL()
    if is_self:
        raw_user = user_sql.find_user(uid)
        user_keys = ['uid', 'username', 'age', 'gender', 'campus',
                     'lost_posted_count', 'found_reported_count',
                     'handover_success_count', 'goods_on_sale_count',
                     'goods_sold_count', 'credit_score']
    else:
        raw_user = user_sql.find_user_public(uid)
        user_keys = ['uid', 'username', 'age', 'gender', 'campus',
                     'credit_score', 'goods_on_sale_count',
                     'goods_sold_count', 'handover_success_count']

    if raw_user is None:
        return render_template('user/not_found.html', uid=uid), 404

    user_dict = dict(zip(user_keys, raw_user))

    return render_template('user/profile.html',
                           active_tab='user' if is_self else 'home',
                           default_route='personal',
                           profile_user=user_dict,
                           is_self=is_self,
                           viewer_uid=viewer_uid)


@user_bp.route("/<int:uid>/goods")
def user_goods(uid):
    """获取某用户正在出售的商品列表（公开API）"""
    goods_db = Goods()
    try:
        goods_list = goods_db.get_user_public_goods(uid)
        for g in goods_list:
            g['create_time'] = str(g.get('create_time', ''))
        return jsonify({"code": 0, "data": goods_list})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)}), 500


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
<<<<<<< HEAD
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
=======
    return render_template('user/settings.html', active_tab='user', default_route='profile')
>>>>>>> origin/meng
