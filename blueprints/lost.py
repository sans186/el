from flask import Blueprint, request, render_template, redirect, session, url_for, flash
from datetime import datetime

# 按需导入子类实例（每个子类共享全局连接池，轻量级）
from SQL.Lost_SQL import Lost_SQL
from SQL.Both_find_and_lost import Both_find_and_lost

lost_bp = Blueprint("lost", __name__)

# 模块级子类实例 —— 只创建一次，后续请求复用
lost_db = Lost_SQL()
cross_db = Both_find_and_lost()


@lost_bp.route("/page")
def lost_page():
    """失物招领页面"""
    return render_template('lost/index.html', active_tab='lost', default_route='lost')


def required_login(func):
    def wrapper(*args, **kwargs):
        if session.get("login") and session.get("uid"):
            return func(*args, **kwargs)
        else:
            return redirect(url_for("auth.login"))
    return wrapper


@lost_bp.route("/upload", methods=['GET', 'POST'])
@required_login
def upload():
    if request.method == 'POST':
        last_seen_time = request.form.get('last_seen_time')
        last_seen_location = request.form.get('last_seen_location')
        description = request.form.get('description')
        images = request.files.getlist('images')

        if not all([last_seen_time, last_seen_location, description]):
            flash('请完整填写所有字段', 'error')
            return render_template('lost/publish.html')

        try:
            last_seen_dt = datetime.strptime(last_seen_time, '%Y-%m-%dT%H:%M')
        except ValueError:
            flash('时间格式不正确', 'error')
            return render_template('lost/publish.html')

        try:
            # 使用 Lost_SQL 实例发布寻物启事
            lost_id = lost_db.report_lost_item(
                session.get("uid"), last_seen_dt, last_seen_location, description, images
            )
            # 自动匹配发现者失物库
            matches = cross_db.try_match_lost_found(lost_id)
            session['match_results'] = {
                'source_type': 'lost',
                'source_id': lost_id,
                'matches': matches,
            }
            flash('寻物启事发布成功', 'success')
            return redirect(url_for('match.result'))
        except Exception as e:
            flash(f'发布失败: {e}', 'error')
            return render_template('lost/publish.html')

    return render_template('lost/publish.html')


@lost_bp.route('/<int:item_id>')
def detail(item_id):
    """失物详情页"""
    try:
        item = lost_db.get_lost_item_by_id(item_id)
        if not item:
            flash('物品不存在或已被删除', 'error')
            return redirect(url_for('lost.lost_page'))
    except Exception as e:
        flash(f'加载失败: {e}', 'error')
        return redirect(url_for('lost.lost_page'))

    is_owner = (session.get("uid") == item['owner_uid'])
    return render_template('lost/detail.html',
                           item=item,
                           is_owner=is_owner,
                           active_tab='lost',
                           default_route='lost')


@lost_bp.route('/delete/<int:report_id>')
def delete_report(report_id):
    """删除寻物启事"""
    try:
        lost_db.delete_lost_item(report_id)
        flash('寻物启事已删除', 'success')
        return redirect(url_for('home'))
    except Exception as e:
        flash(f'删除失败: {e}', 'error')
        return redirect(url_for('home'))
