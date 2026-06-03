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
<<<<<<< HEAD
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
=======
    try:
        raw_user = user_sql.find_user(uid)
    except Exception as e:
        print(f"[user_page] 查询用户失败 (uid={uid}): {e}")
        raw_user = None

    # 用户记录不存在时，尝试自动初始化（容错恢复）
    if raw_user is None:
        from SQL.Account_SQL import Account_SQL
        from src.tools.user_tool import User_tool
        try:
            account_db = Account_SQL()
            account = account_db.find_account("uid", uid)
            if account:
                # 账户存在但 user 记录缺失 → 自动补建
                with user_sql.txn() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "INSERT INTO user(uid, username, age, gender, campus) "
                            "VALUES (%s, %s, %s, %s, %s)",
                            (uid, "用户名", 0, "未设置", 0)
                        )
                    tool = User_tool(uid)
                    tool.new_user()
                # 重新查询
                raw_user = user_sql.find_user(uid)
        except Exception as e:
            print(f"[user_page] 自动初始化用户失败 (uid={uid}): {e}")

    if raw_user is None:
        # 最终仍然失败 → 不清理 session，传入空用户数据
        return render_template('user/profile.html',
                               active_tab='user',
                               default_route='personal',
                               user={'uid': uid, 'username': '加载中...', 'age': 0, 'gender': '',
                                     'campus': '', 'lost_posted_count': 0, 'found_reported_count': 0,
                                     'handover_success_count': 0, 'goods_on_sale_count': 0,
                                     'goods_sold_count': 0, 'credit_score': 0},
                               error='用户数据加载失败，请稍后重试')
>>>>>>> origin/zhi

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
    try:
        raw_user = user_sql.find_user(uid)
    except Exception as e:
        print(f"[settings] 查询用户失败 (uid={uid}): {e}")
        raw_user = None

    if raw_user is None:
        # 不清理 session，传入空数据（避免登录态丢失）
        return render_template('user/settings.html',
                               active_tab='user',
                               default_route='profile',
                               user={'uid': uid, 'username': '加载中...', 'age': 0, 'gender': '',
                                     'campus': '', 'lost_posted_count': 0, 'found_reported_count': 0,
                                     'handover_success_count': 0, 'goods_on_sale_count': 0,
                                     'goods_sold_count': 0, 'credit_score': 0})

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
