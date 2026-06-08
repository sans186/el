from flask import Blueprint, request, render_template, redirect, session, url_for, flash, jsonify
from services.lost_service import LostService
from utils.auth_decorators import required_login

lost_bp = Blueprint("lost", __name__)
service = LostService()

@lost_bp.route("/page")
def lost_page():
    return render_template('lost/page.html', active_tab='lost', default_route='lost')


@lost_bp.route("/detail")
def lost_detail_page():
    """招领启事详情页（found_item 表）。
    URL: /lost/detail?id={found_id}
    页面通过 JS fetch /lost/api/detail/{id}?type=found 获取数据。
    """
    return render_template('lost/lost_detail.html')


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


# ─── 辅助：安全地从行中提取值（兼容 tuple / Row / dict） ──
def _safe_get(row, index, default=None):
    """从数据库行中安全提取值，兼容 tuple（整数索引）、Row（同时支持 int/str 键）和 dict。"""
    try:
        return row[index]
    except (TypeError, IndexError, KeyError):
        return default


def _get_col(row, col_name, col_index, default=None):
    """从数据库行中安全提取值（修复 API 网关键顺序问题）。

    优先使用列名字符串索引（兼容 Row 和 dict），确保在 API 网关返回的 JSON
    键顺序与 SQL 列顺序不一致时仍能正确取值。
    回退到整数索引以兼容 pymysql 原生 tuple 行。

    Args:
        row: 数据库行（tuple / Row / dict）
        col_name: 列名（用于 Row / dict，优先）
        col_index: 列索引（用于 tuple，作为回退）
        default: 默认值
    """
    # 优先使用列名（Row 和 dict 支持字符串键，且不受列顺序影响）
    try:
        return row[col_name]
    except (TypeError, IndexError, KeyError):
        pass
    # 回退到整数索引（tuple 和 Row 均支持）
    try:
        return row[col_index]
    except (TypeError, IndexError, KeyError):
        return default


def _fmt_time(val):
    """将时间值格式化为统一字符串，None/空返回空字符串。"""
    if val is None:
        return ''
    if hasattr(val, 'strftime'):
        return val.strftime('%Y-%m-%d %H:%M:%S')
    s = str(val).strip()
    return s if s else ''


def _get_first_image_url(item_id, owner_or_finder_uid, item_type):
    """获取物品的第一张图片 URL，无图片返回 None。"""
    urls = _get_all_image_urls(item_id, owner_or_finder_uid, item_type)
    return urls[0] if urls else None


def _get_all_image_urls(item_id, owner_or_finder_uid, item_type):
    """获取物品的所有图片 URL 列表。"""
    try:
        from pathlib import Path
        from urllib.parse import quote

        base = Path(__file__).resolve().parent.parent / "static" / "users"
        sub = "lost" if item_type == "seeking" else "find"
        image_dir = base / str(owner_or_finder_uid) / "upload" / sub / str(item_id)
        urls = []
        if image_dir.exists() and image_dir.is_dir():
            for f in sorted(image_dir.iterdir()):
                if f.is_file():
                    urls.append(f"/static/users/{owner_or_finder_uid}/upload/{sub}/{item_id}/{quote(f.name)}")
        return urls
    except Exception as e:
        import traceback
        traceback.print_exc()
        return []


# ─── API: 失物/招领列表（JSON） ──────────────────

# 状态映射：前端中文标签 → 数据库实际值
SEEKING_STATUS_MAP = {
    'all': 'all',           # 全部状态 → 不筛选
    '已找到': 'found',
    '未找到': 'searching',
    '已归还': 'returned',
}
FOUND_STATUS_MAP = {
    'all': 'all',           # 全部状态 → 不筛选
    '原地': 'pending',       # 前端"原地"对应数据库 pending（待认领）
    '已移交': 'claimed',     # 前端"已移交"对应数据库 claimed（已领取）
    '已领取': 'claimed',     # 前端"已领取"也对应 claimed
    '待认领': 'pending',     # 别名
    '已过期': 'expired',     # 已过期
}


@lost_bp.route('/api/list')
def api_list():
    """返回失物或招领物品列表 JSON。
    Query params:
      tab: 'found' (招领启事) | 'seeking' (寻物启事)
      category: 'all' | 'card' | 'digital' | 'daily' | 'book' | 'other'
      status: 'all' | 中文标签（招领: 原地/已移交/已领取; 寻物: 已找到/未找到/已归还）
      campus: 校区筛选（可选）
      keyword: 搜索关键词（可选）
    """
    tab = request.args.get('tab', 'found')
    category = request.args.get('category', 'all')
    status = request.args.get('status', 'all')
    campus = request.args.get('campus', None)
    keyword = request.args.get('keyword', '').strip()
    claim_status = request.args.get('claim_status', 'all')  # 'all' | 'claimed' | 'unclaimed'
    current_uid = session.get('uid')  # 当前登录用户（用于 claimed_by_me 判断）

    try:
        from dal.Lost_SQL import Lost_SQL
        from dal.Find_SQL import Find_SQL

        items = []
        if tab == 'seeking':
            db = Lost_SQL()
            # 寻物启事：将中文标签映射为数据库状态值
            db_status = SEEKING_STATUS_MAP.get(status, 'searching')
            if db_status == 'all':
                db_status = None  # 不按状态筛选
            if keyword:
                rows = db.search_lost_items(keyword, status=db_status, campus=campus, limit=100, offset=0)
            else:
                rows = db.get_lost_library(status=db_status, campus=campus, limit=100, offset=0)
            for r in rows:
                if r is None:
                    continue
                # 使用 _get_col 以列名优先访问，避免 API 网关 JSON 键顺序不一致导致数据错位
                owner_uid = _get_col(r, 'owner_uid', 1, '')
                item_id = _get_col(r, 'lost_id', 0, 0)
                description = _get_col(r, 'description', 4, '') or ''
                items.append({
                    'id': item_id,
                    'type': 'seeking',
                    'owner_uid': owner_uid,
                    'lost_time': _fmt_time(_get_col(r, 'last_seen_time', 2)),
                    'location': _get_col(r, 'last_seen_location', 3, '') or '',
                    'description': description,
                    'status': _get_col(r, 'status', 5, '') or 'searching',
                    'create_time': _fmt_time(_get_col(r, 'create_time', 6)),
                    'username': _get_col(r, 'username', 7, '') or '匿名',
                    'campus': _get_col(r, 'campus', 8, '') or '',
                    'title': description[:30] if description else '无标题',
                    'image': _get_first_image_url(item_id, owner_uid, 'seeking'),
                    'images': _get_all_image_urls(item_id, owner_uid, 'seeking'),
                })
        else:
            db = Find_SQL()
            # 招领启事：将中文标签映射为数据库状态值（与寻物启事对称）
            db_status = FOUND_STATUS_MAP.get(status, 'pending')
            if db_status == 'all':
                db_status = None  # 不按状态筛选
            try:
                # 认领状态筛选（只对招领启事有效）
                db_claim_status = claim_status if claim_status in ('claimed', 'unclaimed') else None
                if keyword:
                    rows = db.search_found_items(keyword, status=db_status, campus=campus,
                                                 claim_status=db_claim_status, limit=100, offset=0,
                                                 hide_claimed_days=3)
                else:
                    rows = db.get_found_library(status=db_status, campus=campus,
                                                claim_status=db_claim_status, limit=100, offset=0,
                                                hide_claimed_days=3)
            except Exception as db_err:
                import traceback
                print('[lost.py] 招领数据库查询失败:')
                traceback.print_exc()
                raise

            if not isinstance(rows, (list, tuple)):
                print(f'[lost.py] WARNING: 招领查询返回了非列表类型: {type(rows).__name__}')
                rows = []

            for r in rows:
                if r is None:
                    continue
                try:
                    finder_uid = _get_col(r, 'finder_uid', 1, '')
                    item_id = _get_col(r, 'found_id', 0, 0)
                    description = _get_col(r, 'description', 4, '') or ''
                    claimed_by_uid = _get_col(r, 'claimed_by_uid', 9, None)
                    is_claimed = claimed_by_uid is not None and str(claimed_by_uid) != ''
                    items.append({
                        'id': item_id,
                        'type': 'found',
                        'finder_uid': finder_uid,
                        'found_time': _fmt_time(_get_col(r, 'found_time', 2)),
                        'location': _get_col(r, 'found_location', 3, '') or '',
                        'description': description,
                        'status': _get_col(r, 'status', 5, '') or 'pending',
                        'create_time': _fmt_time(_get_col(r, 'create_time', 6)),
                        'username': _get_col(r, 'username', 7, '') or '匿名',
                        'campus': _get_col(r, 'campus', 8, '') or '',
                        'title': description[:30] if description else '无标题',
                        'image': _get_first_image_url(item_id, finder_uid, 'found'),
                        'images': _get_all_image_urls(item_id, finder_uid, 'found'),
                        'is_claimed': is_claimed,
                        'claimed_by_me': is_claimed and current_uid and str(claimed_by_uid) == str(current_uid),
                    })
                except Exception as row_err:
                    import traceback
                    print(f'[lost.py] 处理招领行数据失败 (row type={type(r).__name__}):')
                    traceback.print_exc()
                    continue

        # 分类筛选
        if category != 'all':
            # 旧分类 → 固定分类 映射表（兼容历史数据）
            CATEGORY_ALIAS_MAP = {
                # 旧值 → 新固定值
                '电子产品': '数码/电子', '电子': '数码/电子', '手机': '数码/电子',
                '电脑': '数码/电子', '平板': '数码/电子', '耳机': '数码/电子',
                '充电宝': '数码/电子', '数码': '数码/电子',
                '箱包': '服饰/箱包', '服饰': '服饰/箱包', '衣物': '服饰/箱包',
                '书籍': '书籍/文具', '文具': '书籍/文具', '教材': '书籍/文具',
                '本子': '书籍/文具',
                '水杯': '生活用品', '雨伞': '生活用品', '钥匙': '生活用品',
                '运动': '运动器材',
                '身份证': '证件', '学生证': '证件', '校园卡': '证件',
                '银行卡': '证件', '公交卡': '证件',
            }
            # 构建要匹配的【类别】标签集合：固定值 + 所有映射到该固定值的旧别名
            match_tags = [f'【类别】{category}']
            for alias, target in CATEGORY_ALIAS_MAP.items():
                if target == category:
                    match_tags.append(f'【类别】{alias}')
            # 同时收集关键词（用于 description 中没有【类别】标签的旧数据）
            alias_keywords = [category] + [a for a, t in CATEGORY_ALIAS_MAP.items() if t == category]
            items = [
                i for i in items
                if any(tag in (i.get('description', '') or '') for tag in match_tags)
                   or any(kw in (i.get('description', '') or '') for kw in alias_keywords)
            ]

        return jsonify({'code': 0, 'data': items, 'count': len(items)})
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'code': -1, 'message': str(e), 'data': []})


# ─── 固定分类列表（所有界面统一使用） ──────
FIXED_CATEGORIES = ['证件', '数码/电子', '书籍/文具', '服饰/箱包', '生活用品', '运动器材', '其他']

# ─── API: 获取固定分类列表 ──────────────
@lost_bp.route('/api/categories')
def api_categories():
    """返回固定分类列表（不动态查询数据库，避免分类过细）。"""
    return jsonify({'code': 0, 'data': FIXED_CATEGORIES})


# ─── API: 认领 / 取消认领 ──────────────────
@lost_bp.route('/api/claim', methods=['POST'])
def api_claim():
    """认领物品（需要登录）。
    Body JSON: {"item_type": "found"|"lost", "item_id": 123}
    响应: {
        "code": 0/-1,
        "claimed": true/false,
        "claim_count": int,
        "reason": "duplicate"|"blocked"|null,
        "message": str,
        "chat_conv_id": int|null  # 第二人认领时自动创建的聊天ID
    }
    """
    uid = session.get('uid')
    if not uid:
        return jsonify({'code': -1, 'message': '请先登录'}), 401

    data = request.get_json(silent=True) or {}
    item_type = data.get('item_type', '')
    item_id = data.get('item_id')
    if item_type not in ('found', 'lost') or not item_id:
        return jsonify({'code': -1, 'message': '参数错误'}), 400

    try:
        from dal.Both_find_and_lost import Both_find_and_lost
        db = Both_find_and_lost()
        result = db.claim_item(item_type, item_id, uid)
        return jsonify({
            'code': 0,
            'claimed': result['success'],
            'claim_count': result['claim_count'],
            'reason': result['reason'],
            'message': result['message'],
            'chat_conv_id': result['chat_conv_id'],
        })
    except Exception as e:
        return jsonify({'code': -1, 'message': str(e)}), 500


@lost_bp.route('/api/unclaim', methods=['POST'])
def api_unclaim():
    """取消认领。
    Body JSON: {"item_type": "found"|"lost", "item_id": 123}
    响应: {
        "code": 0/-1,
        "unclaimed": true/false,
        "remaining_count": int,
        "message": str,
        "slot_opened": bool
    }
    """
    uid = session.get('uid')
    if not uid:
        return jsonify({'code': -1, 'message': '请先登录'}), 401

    data = request.get_json(silent=True) or {}
    item_type = data.get('item_type', '')
    item_id = data.get('item_id')
    if item_type not in ('found', 'lost') or not item_id:
        return jsonify({'code': -1, 'message': '参数错误'}), 400

    try:
        from dal.Both_find_and_lost import Both_find_and_lost
        db = Both_find_and_lost()
        result = db.unclaim_item(item_type, item_id, uid)
        return jsonify({
            'code': 0,
            'unclaimed': result['success'],
            'remaining_count': result['remaining_count'],
            'message': result['message'],
            'slot_opened': result['slot_opened'],
        })
    except Exception as e:
        return jsonify({'code': -1, 'message': str(e)}), 500


# ─── 辅助：解析结构化描述 ──
def _parse_description(description):
    """将结构化描述文本（如 '【类别】数码；【颜色】黑色'）解析为字段字典。"""
    import re
    fields = {}
    if not description:
        return fields
    pattern = re.compile(r'【(.+?)】\s*(.+?)(?=；|;|，|。|$)')
    for match in pattern.finditer(str(description)):
        key = match.group(1).strip()
        value = match.group(2).strip()
        if value and value != 'null':
            fields[key] = value
    return fields


# ─── API: 物品详情（JSON） ──────────────────────
@lost_bp.route('/api/detail/<int:item_id>')
def api_detail(item_id):
    """返回单个物品的详情 JSON。
    Query params:
      type: 'found' | 'seeking' (default: 'seeking')
    返回字段: id, type, title, description, parsed_fields, images, location, time, status, username, campus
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
            # 列序(col 0-9): found_id, finder_uid, found_time, found_location,
            #   description, status, create_time, finder_name(username),
            #   claimed_by_uid, claimed_at
            # 注意: campus 不在此查询中，通过列名访问不存在时回退返回空字符串
            finder_uid = _get_col(row, 'finder_uid', 1, '')
            found_id = _get_col(row, 'found_id', 0, 0)
            desc = _get_col(row, 'description', 4, '') or ''
            claimed_by_uid = _get_col(row, 'claimed_by_uid', 8, None)
            is_claimed = claimed_by_uid is not None and str(claimed_by_uid) != ''
            current_uid_detail = session.get('uid')
            item = {
                'id': found_id,
                'type': 'found',
                'finder_uid': finder_uid,
                'title': desc[:30] if desc else '无标题',
                'description': desc,
                'parsed_fields': _parse_description(desc),
                'images': _get_all_image_urls(found_id, finder_uid, 'found'),
                'location': _get_col(row, 'found_location', 3, '') or '',
                'time': _fmt_time(_get_col(row, 'found_time', 2)),
                'status': _get_col(row, 'status', 5, '') or 'pending',
                'create_time': _fmt_time(_get_col(row, 'create_time', 6)),
                'username': _get_col(row, 'username', 7, '') or '匿名',
                'campus': '',  # 此查询不包含 campus 字段
                'is_claimed': is_claimed,
                'claimed_by_uid': claimed_by_uid if is_claimed else None,
                'claimed_by_me': is_claimed and current_uid_detail and str(claimed_by_uid) == str(current_uid_detail),
            }
        else:
            lost_db = Lost_SQL()
            row = lost_db.get_lost_item_by_id(item_id)
            if not row:
                return jsonify({'code': -1, 'message': '物品不存在或已被删除'})
            # get_lost_item_by_id 返回 9 列: lost_id, owner_uid, username, last_seen_time,
            #   last_seen_location, description, status, create_time, campus
            owner_uid = _get_col(row, 'owner_uid', 1, '')
            lost_id = _get_col(row, 'lost_id', 0, 0)
            desc = _get_col(row, 'description', 5, '') or ''
            item = {
                'id': lost_id,
                'type': 'seeking',
                'owner_uid': owner_uid,
                'title': desc[:30] if desc else '无标题',
                'description': desc,
                'parsed_fields': _parse_description(desc),
                'images': _get_all_image_urls(lost_id, owner_uid, 'seeking'),
                'location': _get_col(row, 'last_seen_location', 4, '') or '',
                'time': _fmt_time(_get_col(row, 'last_seen_time', 3)),
                'status': _get_col(row, 'status', 6, '') or 'searching',
                'create_time': _fmt_time(_get_col(row, 'create_time', 7)),
                'username': _get_col(row, 'username', 2, '') or '匿名',
                'campus': _get_col(row, 'campus', 8, '') if len(row) > 8 else '',
            }

        # 补充：检查当前用户是否已认领该物品（通过新表 user_claim_found / user_claim_lost）
        try:
            cross_db = Both_find_and_lost()
            current_uid_for_claim = session.get('uid')
            if current_uid_for_claim:
                item['is_claimed_by_me'] = cross_db.check_claimed_by_user(
                    'found' if item_type == 'found' else 'lost',
                    item_id, current_uid_for_claim
                )
                item['active_claim_count'] = cross_db.get_active_claim_count(
                    'found' if item_type == 'found' else 'lost',
                    item_id
                )
                item['active_claimants'] = cross_db.get_active_claimants(
                    'found' if item_type == 'found' else 'lost',
                    item_id
                )
            else:
                item['is_claimed_by_me'] = False
                item['active_claim_count'] = 0
                item['active_claimants'] = []
        except Exception:
            # 新表尚未创建时回退
            item['is_claimed_by_me'] = item.get('claimed_by_me', False)
            item['active_claim_count'] = 1 if item.get('is_claimed', False) else 0
            item['active_claimants'] = []

        return jsonify({'code': 0, 'data': item})
    except Exception as e:
        return jsonify({'code': -1, 'message': str(e)})


# ─── API: 获取物品认领状态（供详情页轮询） ──

@lost_bp.route('/api/claim-status/<int:item_id>')
def api_claim_status(item_id):
    """获取物品的认领状态。
    Query params:
      type: 'found' | 'lost' (default: 'found')
    响应: {
        "code": 0,
        "data": {
            "active_claim_count": int,
            "is_claimed_by_me": bool,
            "active_claimants": [{"uid": int, "claimed_at": str}, ...]
        }
    }
    """
    item_type = request.args.get('type', 'found')
    if item_type not in ('found', 'lost'):
        return jsonify({'code': -1, 'message': '参数错误'}), 400

    current_uid = session.get('uid')
    try:
        from dal.Both_find_and_lost import Both_find_and_lost
        db = Both_find_and_lost()
        claim_count = db.get_active_claim_count(item_type, item_id)
        is_claimed_by_me = db.check_claimed_by_user(item_type, item_id, current_uid) if current_uid else False
        claimants = db.get_active_claimants(item_type, item_id)
        return jsonify({
            'code': 0,
            'data': {
                'active_claim_count': claim_count,
                'is_claimed_by_me': is_claimed_by_me,
                'active_claimants': claimants,
            }
        })
    except Exception as e:
        return jsonify({'code': -1, 'message': str(e)}), 500


# ─── API: 认领 / 取消认领（直接操作 found_item 的 claimed_by_uid / claimed_at） ──

@lost_bp.route('/api/claim/<int:found_id>', methods=['POST'])
@required_login
def api_claim_found(found_id):
    """认领招领物品（直接设置 claimed_by_uid / claimed_at）。

    用于详情页"这是我的失物"按钮，不经过 claim_request 流程。
    一个物品只能被一个人认领（全局唯一），先到先得。
    """
    uid = session.get('uid')
    try:
        from dal.Both_find_and_lost import Both_find_and_lost
        cross_db = Both_find_and_lost()
        result = cross_db.claim_found_item_direct(found_id, uid)
        if result.get('success'):
            return jsonify({'code': 0, 'message': '认领成功'})
        else:
            return jsonify({'code': -1, 'message': result.get('error', '认领失败')})
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'code': -1, 'message': str(e)})


@lost_bp.route('/api/unclaim/<int:found_id>', methods=['POST'])
@required_login
def api_unclaim_found(found_id):
    """取消认领招领物品（清空 claimed_by_uid / claimed_at）。

    只有认领人本人可以取消。
    """
    uid = session.get('uid')
    try:
        from dal.Both_find_and_lost import Both_find_and_lost
        cross_db = Both_find_and_lost()
        result = cross_db.unclaim_found_item(found_id, uid)
        if result.get('success'):
            return jsonify({'code': 0, 'message': '已取消认领'})
        else:
            return jsonify({'code': -1, 'message': result.get('error', '取消失败')})
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'code': -1, 'message': str(e)})