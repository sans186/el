from flask import Blueprint, render_template, session, redirect, url_for, request, jsonify
from services.user_service import UserService

user_bp = Blueprint("user", __name__)
service = UserService()


@user_bp.route("/page")
def user_page():
    if not session.get('login'):
        return redirect(url_for('index'))
    uid = session.get('uid')
    if not uid:
        return redirect(url_for('index'))
    return redirect(url_for('user.user_profile', uid=uid))


@user_bp.route("/<int:uid>")
def user_profile(uid):
    viewer_uid = session.get('uid') if session.get('login') else None
    is_self = (viewer_uid == uid)
    user_dict = service.get_profile(uid, viewer_uid)
    if user_dict is None:
        return render_template('user/not_found.html', uid=uid), 404
    return render_template('user/profile.html',
                           active_tab='user' if is_self else 'home',
                           default_route='personal',
                           profile_user=user_dict,
                           user=user_dict,
                           is_self=is_self,
                           viewer_uid=viewer_uid)


@user_bp.route("/<int:uid>/goods")
def user_goods(uid):
    try:
        data = service.get_public_goods(uid)
        return jsonify({"code": 0, "data": data})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)}), 500


@user_bp.route("/update_profile", methods=['POST'])
def update_profile():
    if not session.get('login'):
        return jsonify({'success': False, 'message': '未登录'}), 401
    uid = session.get('uid')
    if not uid:
        return jsonify({'success': False, 'message': '用户标识丢失'}), 400
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': '无效的请求数据'}), 400
    try:
        service.update_profile(uid, data)
        return jsonify({'success': True, 'message': '更新成功'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@user_bp.route("/update_avatar", methods=['POST'])
def update_avatar():
    if not session.get('login'):
        return jsonify({'success': False, 'message': '未登录'}), 401
    uid = session.get('uid')
    if not uid:
        return jsonify({'success': False, 'message': '用户标识丢失'}), 400
    file = request.files.get('avatar')
    if not file:
        return jsonify({'success': False, 'message': '请选择头像文件'}), 400
    try:
        service.update_avatar(uid, file)
        return jsonify({'success': True, 'message': '头像更新成功'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@user_bp.route("/settings")
def settings():
    if not session.get('login'):
        return redirect(url_for('index'))
    uid = session.get('uid')
    if not uid:
        return redirect(url_for('index'))
    try:
        user_dict = service.get_profile(uid, uid)
    except Exception as e:
        print(f"[settings] 查询用户失败: {e}")
        user_dict = None
    if user_dict is None:
        user_dict = {'uid': uid, 'username': '加载中...', 'age': 0, 'gender': '', 'campus': '',
                     'lost_posted_count': 0, 'found_reported_count': 0,
                     'handover_success_count': 0, 'goods_on_sale_count': 0,
                     'goods_sold_count': 0, 'credit_score': 500}
    return render_template('user/settings.html', active_tab='user', default_route='profile', user=user_dict)


@user_bp.route("/<int:uid>/credit-log")
def user_credit_log(uid):
    """获取用户积分变动记录"""
    from dal.main import MySQL
    db = MySQL()
    limit = request.args.get("limit", 30, type=int)
    offset = request.args.get("offset", 0, type=int)
    try:
        logs = db.get_credit_log(uid, limit, offset)
        return jsonify({"code": 0, "data": logs})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)}), 500


@user_bp.route("/settings/edit")
def edit_profile_page():
    """编辑个人资料独立页面"""
    if not session.get('login'):
        return redirect(url_for('index'))
    uid = session.get('uid')
    if not uid:
        return redirect(url_for('index'))
    try:
        user_dict = service.get_profile(uid, uid)
    except Exception as e:
        print(f"[edit_profile] 查询用户失败: {e}")
        user_dict = None
    if user_dict is None:
        user_dict = {'uid': uid, 'username': '', 'age': 0, 'gender': '', 'campus': ''}
    return render_template('user/edit_profile.html', active_tab='user', user=user_dict)