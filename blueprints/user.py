from flask import Blueprint, render_template, session, redirect, url_for, request, jsonify
from services.user_service import UserService
from services.lost_service import LostService
from services.find_service import FindService
from utils.auth_decorators import required_login, login_required_api

user_bp = Blueprint("user", __name__)
service = UserService()
lost_service = LostService()
find_service = FindService()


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


# ─── 我的发布页面 ───

def _get_item_images(uid, item_id, item_type):
    """获取物品图片 URL 列表"""
    from pathlib import Path
    from urllib.parse import quote
    base = Path(__file__).resolve().parent.parent / "static" / "users"
    sub = "lost" if item_type == "lost" else "find"
    image_dir = base / str(uid) / "upload" / sub / str(item_id)
    urls = []
    if image_dir.exists() and image_dir.is_dir():
        for f in sorted(image_dir.iterdir()):
            if f.is_file():
                urls.append(f"/static/users/{uid}/upload/{sub}/{item_id}/{quote(f.name)}")
    return urls


def _fmt_time(val):
    """格式化时间"""
    if val is None:
        return ''
    if hasattr(val, 'strftime'):
        return val.strftime('%Y-%m-%d %H:%M:%S')
    s = str(val).strip()
    return s if s else ''


@user_bp.route("/my-posts")
@required_login
def my_posts_page():
    """我的发布页面"""
    uid = session.get('uid')
    user_dict = service.get_profile(uid, uid)
    if user_dict is None:
        user_dict = {'uid': uid, 'username': '用户', 'age': 0, 'gender': '', 'campus': '',
                     'lost_posted_count': 0, 'found_reported_count': 0,
                     'handover_success_count': 0, 'goods_on_sale_count': 0,
                     'goods_sold_count': 0, 'credit_score': 500}
    return render_template('user/my_posts.html', active_tab='user', default_route='my-posts',
                           user=user_dict)


@user_bp.route("/my-posts/items")
@login_required_api
def my_posts_items():
    """获取当前用户的所有发布（寻物启事 + 招领启事）"""
    uid = session.get('uid')
    try:
        from dal.Lost_SQL import Lost_SQL
        from dal.Find_SQL import Find_SQL
        lost_db = Lost_SQL()
        find_db = Find_SQL()

        lost_rows = lost_db.get_user_lost_items(uid) or []
        found_rows = find_db.get_user_found_items(uid) or []

        items = []
        for r in lost_rows:
            item_id = r[0] if not hasattr(r, 'get') else r.get('lost_id', 0)
            items.append({
                'id': item_id,
                'type': 'lost',
                'title': (r[3] if not hasattr(r, 'get') else r.get('description', ''))[:40] or '无标题',
                'description': r[3] if not hasattr(r, 'get') else r.get('description', ''),
                'location': r[2] if not hasattr(r, 'get') else r.get('last_seen_location', ''),
                'time': _fmt_time(r[1] if not hasattr(r, 'get') else r.get('last_seen_time')),
                'status': r[4] if not hasattr(r, 'get') else r.get('status', 'searching'),
                'create_time': _fmt_time(r[5] if not hasattr(r, 'get') else r.get('create_time')),
                'images': _get_item_images(uid, item_id, 'lost'),
            })

        for r in found_rows:
            item_id = r[0] if not hasattr(r, 'get') else r.get('found_id', 0)
            items.append({
                'id': item_id,
                'type': 'found',
                'title': (r[3] if not hasattr(r, 'get') else r.get('description', ''))[:40] or '无标题',
                'description': r[3] if not hasattr(r, 'get') else r.get('description', ''),
                'location': r[2] if not hasattr(r, 'get') else r.get('found_location', ''),
                'time': _fmt_time(r[1] if not hasattr(r, 'get') else r.get('found_time')),
                'status': r[4] if not hasattr(r, 'get') else r.get('status', 'pending'),
                'create_time': _fmt_time(r[5] if not hasattr(r, 'get') else r.get('create_time')),
                'images': _get_item_images(uid, item_id, 'found'),
            })

        items.sort(key=lambda x: x.get('create_time', ''), reverse=True)
        return jsonify({'code': 0, 'data': items, 'count': len(items)})
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'code': -1, 'message': str(e)}), 500


@user_bp.route("/my-posts/lost/<int:item_id>", methods=["PUT", "DELETE"])
@login_required_api
def my_posts_manage_lost(item_id):
    """更新或删除寻物启事"""
    uid = session.get('uid')
    if request.method == 'DELETE':
        try:
            result = lost_service.delete_report(uid, item_id)
            if result['success']:
                return jsonify({'code': 0, 'message': '删除成功'})
            return jsonify({'code': -1, 'message': result.get('error', '删除失败')}), 400
        except Exception as e:
            return jsonify({'code': -1, 'message': str(e)}), 500

    # PUT - update
    data = request.get_json(silent=True) or {}
    try:
        result = lost_service.update_lost_item(uid, item_id,
                                               last_seen_time=data.get('last_seen_time'),
                                               last_seen_location=data.get('last_seen_location'),
                                               description=data.get('description'),
                                               status=data.get('status'))
        if result['success']:
            return jsonify({'code': 0, 'message': '更新成功'})
        return jsonify({'code': -1, 'message': result.get('error', '更新失败')}), 400
    except Exception as e:
        return jsonify({'code': -1, 'message': str(e)}), 500


@user_bp.route("/my-posts/found/<int:item_id>", methods=["PUT", "DELETE"])
@login_required_api
def my_posts_manage_found(item_id):
    """更新或删除拾物记录"""
    uid = session.get('uid')
    if request.method == 'DELETE':
        try:
            result = find_service.delete_report(uid, item_id)
            if result['success']:
                return jsonify({'code': 0, 'message': '删除成功'})
            return jsonify({'code': -1, 'message': result.get('error', '删除失败')}), 400
        except Exception as e:
            return jsonify({'code': -1, 'message': str(e)}), 500

    # PUT - update
    data = request.get_json(silent=True) or {}
    try:
        result = find_service.update_found_item(uid, item_id,
                                                found_time=data.get('found_time'),
                                                found_location=data.get('found_location'),
                                                description=data.get('description'),
                                                status=data.get('status'))
        if result['success']:
            return jsonify({'code': 0, 'message': '更新成功'})
        return jsonify({'code': -1, 'message': result.get('error', '更新失败')}), 400
    except Exception as e:
        return jsonify({'code': -1, 'message': str(e)}), 500