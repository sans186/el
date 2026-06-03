from flask import Blueprint, request, render_template, redirect, session, url_for, flash
from services.lost_service import LostService
from utils.auth_decorators import required_login

lost_bp = Blueprint("lost", __name__)
service = LostService()

@lost_bp.route("/page")
def lost_page():
    return render_template('lost/page.html', active_tab='lost', default_route='lost')


@lost_bp.route("/upload", methods=['GET', 'POST'])
@required_login
def upload():
    if request.method == 'POST':
        uid = session.get("uid")
        result = service.upload_lost_item(uid, request.form, request.files)
        if not result['success']:
            flash(result['error'], 'error')
            return render_template('lost/upload.html')

        session['match_results'] = {
            'source_type': 'lost',
            'source_id': result['lost_id'],
            'matches': result['matches'],
        }
        flash('寻物启事发布成功', 'success')
        return redirect(url_for('match.result'))
    return render_template('lost/upload.html')


@lost_bp.route('/<int:item_id>')
def detail(item_id):
    try:
        from dal.Lost_SQL import Lost_SQL
        lost_db = Lost_SQL()
        item = lost_db.get_lost_item_by_id(item_id)
    except Exception as e:
        flash(f'加载失败: {e}', 'error')
        return redirect(url_for('lost.lost_page'))
    if not item:
        flash('物品不存在或已被删除', 'error')
        return redirect(url_for('lost.lost_page'))
    is_owner = (session.get("uid") == item['owner_uid'])
    return render_template('lost/detail.html', item=item, is_owner=is_owner, active_tab='lost', default_route='lost')


@lost_bp.route('/delete/<int:report_id>')
@required_login
def delete_report(report_id):
    uid = session.get("uid")
    result = service.delete_report(uid, report_id)
    if result['success']:
        flash('寻物启事已删除', 'success')
    else:
        flash(f'删除失败: {result["error"]}', 'error')
    return redirect(url_for('home'))