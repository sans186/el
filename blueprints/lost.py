from flask import Blueprint, request, render_template, redirect, session, url_for, flash, jsonify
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


# ─── API: 失物/招领列表（JSON） ──────────────────
@lost_bp.route('/api/list')
def api_list():
    """返回失物或招领物品列表 JSON。
    Query params:
      tab: 'found' (招领启事) | 'seeking' (寻物启事)
      category: 'all' | 'card' | 'digital' | 'daily' | 'book' | 'other'
      status: 'all' | '原地' | '已移交' | '已领取'
      campus: 校区筛选（可选）
    """
    tab = request.args.get('tab', 'found')
    category = request.args.get('category', 'all')
    status = request.args.get('status', 'all')
    campus = request.args.get('campus', None)

    try:
        from dal.Lost_SQL import Lost_SQL
        from dal.Find_SQL import Find_SQL

        if tab == 'seeking':
            db = Lost_SQL()
            db_status = 'searching' if status == 'all' else status
            rows = db.get_lost_library(status=db_status, campus=campus, limit=100, offset=0)
            items = []
            for r in rows:
                items.append({
                    'id': r[0],
                    'type': 'seeking',
                    'owner_uid': r[1],
                    'lost_time': str(r[2]) if r[2] else '',
                    'location': r[3] or '',
                    'description': r[4] or '',
                    'status': r[5] or 'searching',
                    'create_time': str(r[6]) if r[6] else '',
                    'username': r[7] or '匿名',
                    'campus': r[8] or '',
                    'title': (r[4] or '无标题')[:30],
                })
        else:
            db = Find_SQL()
            db_status = 'pending' if status == 'all' else status
            rows = db.get_found_library(status=db_status, campus=campus, limit=100, offset=0)
            items = []
            for r in rows:
                items.append({
                    'id': r[0],
                    'type': 'found',
                    'finder_uid': r[1],
                    'found_time': str(r[2]) if r[2] else '',
                    'location': r[3] or '',
                    'description': r[4] or '',
                    'status': r[5] or 'pending',
                    'create_time': str(r[6]) if r[6] else '',
                    'username': r[7] or '匿名',
                    'campus': r[8] or '',
                    'title': (r[4] or '无标题')[:30],
                })

        # 分类筛选
        if category != 'all':
            cat_map = {
                'card': ['证件', '身份证', '学生证', '校园卡', '银行卡', '公交卡'],
                'digital': ['数码', '手机', '电脑', '平板', '耳机', '充电宝', '电子'],
                'daily': ['生活', '水杯', '雨伞', '钥匙', '衣物', '服饰', '箱包', '生活用品'],
                'book': ['书籍', '书', '文具', '教材', '本子'],
                'other': ['其他'],
            }
            keywords = cat_map.get(category, [])
            items = [
                i for i in items
                if any(kw in (i.get('description', '') or '') for kw in keywords)
                   or any(kw in (i.get('title', '') or '') for kw in keywords)
            ]

        return jsonify({'code': 0, 'data': items, 'count': len(items)})
    except Exception as e:
        return jsonify({'code': -1, 'message': str(e), 'data': []})


# ─── API: 物品详情（JSON） ──────────────────────
@lost_bp.route('/api/detail/<int:item_id>')
def api_detail(item_id):
    """返回单个物品的详情 JSON。
    Query params:
      type: 'found' | 'seeking' (default: 'seeking')
    """
    item_type = request.args.get('type', 'seeking')

    try:
        from dal.Lost_SQL import Lost_SQL
        from dal.Both_find_and_lost import Both_find_and_lost

        if item_type == 'found':
            cross_db = Both_find_and_lost()
            result = cross_db.get_found_item_with_claims(item_id)
            if not result or not result.get('item'):
                return jsonify({'code': -1, 'message': '物品不存在或已被删除'})
            row = result['item']
            item = {
                'id': row[0],
                'type': 'found',
                'finder_uid': row[1],
                'found_time': str(row[2]) if row[2] else '',
                'location': row[3] or '',
                'description': row[4] or '',
                'status': row[5] or 'pending',
                'create_time': str(row[6]) if row[6] else '',
                'username': row[7] or '匿名',
                'title': (row[4] or '无标题')[:30],
            }
        else:
            lost_db = Lost_SQL()
            row = lost_db.get_lost_item_by_id(item_id)
            if not row:
                return jsonify({'code': -1, 'message': '物品不存在或已被删除'})
            item = {
                'id': row[0],
                'type': 'seeking',
                'owner_uid': row[1],
                'username': row[2] or '匿名',
                'lost_time': str(row[3]) if row[3] else '',
                'location': row[4] or '',
                'description': row[5] or '',
                'status': row[6] or 'searching',
                'create_time': str(row[7]) if row[7] else '',
                'title': (row[5] or '无标题')[:30],
            }

        return jsonify({'code': 0, 'data': item})
    except Exception as e:
        return jsonify({'code': -1, 'message': str(e)})