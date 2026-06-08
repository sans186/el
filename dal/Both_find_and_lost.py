import re
from . import MySQL
from utils.normalize import normalize_from_db_desc
from utils.similarity import build_item_dict, compute_match_score


class Both_find_and_lost(MySQL):
    """失物与招领的交叉业务：认领请求、自动匹配等"""
    def __init__(self):
        super().__init__()
        self._load_match_config()

    # ==================== 直接认领（通过 claim_request 表实现） ====================
    #
    # 说明：为避免在 found_item 表上新增 claimed_by_uid / claimed_at 列（需要 DBA 执行 DDL），
    #       直接认领功能改为复用已有的 claim_request 表：
    #       - 认领时创建一条 status='confirmed' 的 claim_request 记录
    #       - 查询时通过 LEFT JOIN claim_request 获取认领人信息
    #       - 这与 Find_SQL.get_found_library() 的 JOIN 方案保持一致
    #
    #       如需改为 found_item 直列方案（性能更优），请参考 database_changes_required.md

    def claim_found_item_direct(self, found_id, owner_uid):
        """失主直接认领招领物品（通过 claim_request 表，无需 found_item 新增列）。

        用于详情页"这是我的失物"按钮点击后的全局认领标记。
        一个物品只能被一个人认领（先到先得）。

        Args:
            found_id: 招领物品 ID
            owner_uid: 认领人（失主）UID
        Returns:
            {'success': True} 或 {'success': False, 'error': str}
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                # 检查物品是否存在（FOR UPDATE 防止并发认领）
                cur.execute(
                    "SELECT status FROM found_item WHERE found_id = %s FOR UPDATE",
                    (found_id,)
                )
                row = cur.fetchone()
                if not row:
                    return {'success': False, 'error': f'失物记录 {found_id} 不存在'}

                # 检查是否已有被确认的认领（全局唯一认领）
                cur.execute(
                    "SELECT owner_uid FROM claim_request "
                    "WHERE found_id = %s AND status = 'confirmed' "
                    "LIMIT 1",
                    (found_id,)
                )
                confirmed = cur.fetchone()
                if confirmed:
                    if confirmed['owner_uid'] != owner_uid:
                        return {'success': False, 'error': '该物品已被其他用户认领'}
                    else:
                        return {'success': False, 'error': '您已认领该物品'}

                # 检查用户是否已有 pending 请求，有则直接升级为 confirmed
                cur.execute(
                    "SELECT request_id FROM claim_request "
                    "WHERE found_id = %s AND owner_uid = %s AND status = 'pending' "
                    "LIMIT 1",
                    (found_id, owner_uid)
                )
                pending = cur.fetchone()
                if pending:
                    cur.execute(
                        "UPDATE claim_request SET status = 'confirmed' "
                        "WHERE request_id = %s",
                        (pending['request_id'],)
                    )
                else:
                    # 创建直接确认的认领记录
                    cur.execute(
                        "INSERT INTO claim_request (owner_uid, found_id, status) "
                        "VALUES (%s, %s, 'confirmed')",
                        (owner_uid, found_id)
                    )

                print(f"found_id={found_id} 已被 uid={owner_uid} 直接认领（via claim_request）")
                return {'success': True}

    def unclaim_found_item(self, found_id, owner_uid):
        """取消认领（将 claim_request 状态改为 cancelled）。

        只有认领人本人可以取消。

        Args:
            found_id: 招领物品 ID
            owner_uid: 取消认领的用户 UID
        Returns:
            {'success': True} 或 {'success': False, 'error': str}
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                # 查找当前用户对此物品的 confirmed 认领请求
                cur.execute(
                    "SELECT request_id FROM claim_request "
                    "WHERE found_id = %s AND owner_uid = %s "
                    "AND status = 'confirmed' "
                    "LIMIT 1 "
                    "FOR UPDATE",
                    (found_id, owner_uid)
                )
                row = cur.fetchone()
                if not row:
                    # 检查物品是否存在
                    cur.execute(
                        "SELECT found_id FROM found_item WHERE found_id = %s",
                        (found_id,)
                    )
                    if not cur.fetchone():
                        return {'success': False, 'error': f'失物记录 {found_id} 不存在'}

                    # 检查是否有其他人的认领
                    cur.execute(
                        "SELECT owner_uid FROM claim_request "
                        "WHERE found_id = %s AND status = 'confirmed' "
                        "LIMIT 1",
                        (found_id,)
                    )
                    other = cur.fetchone()
                    if other and other['owner_uid'] != owner_uid:
                        return {'success': False, 'error': '只有认领人本人才能取消认领'}
                    return {'success': False, 'error': '该物品尚未被认领'}

                # 取消认领
                cur.execute(
                    "UPDATE claim_request SET status = 'cancelled' "
                    "WHERE request_id = %s",
                    (row['request_id'],)
                )
                print(f"found_id={found_id} 已被 uid={owner_uid} 取消认领（via claim_request）")
                return {'success': True}

    # ==================== 认领请求（原有流程，不受影响） ====================

    def create_claim_request(self, owner_uid, found_id, lost_id=None):
        """失主对某个 found_item 发起认领请求。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                # 检查 found_item 是否存在且为 pending
                cur.execute(
                    "SELECT status FROM found_item WHERE found_id = %s",
                    (found_id,)
                )
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"失物记录 {found_id} 不存在")
                if row['status'] != 'pending':
                    raise ValueError(f"该物品当前状态为 '{row['status']}'，无法发起认领")

                # 检查是否已有重复请求
                cur.execute(
                    "SELECT request_id, status FROM claim_request "
                    "WHERE owner_uid = %s AND found_id = %s",
                    (owner_uid, found_id)
                )
                existing = cur.fetchone()
                if existing:
                    raise ValueError(f"您已对该物品发起过认领请求（状态: {existing['status']}）")

                cur.execute(
                    "INSERT INTO claim_request (owner_uid, found_id, lost_id) "
                    "VALUES (%s, %s, %s)",
                    (owner_uid, found_id, lost_id)
                )
                request_id = cur.lastrowid
                print(f"认领请求 {request_id} 已创建: owner={owner_uid} -> found={found_id}")
                return request_id

    def confirm_claim_request(self, request_id, finder_uid, credit_bonus=30):
        """发现者确认认领请求，使用 FOR UPDATE 行锁防止并发。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                # 锁定 found_item 行
                cur.execute(
                    "SELECT finder_uid, status FROM found_item "
                    "WHERE found_id = (SELECT found_id FROM claim_request WHERE request_id = %s) "
                    "FOR UPDATE",
                    (request_id,)
                )
                found_row = cur.fetchone()
                if not found_row:
                    raise ValueError(f"认领请求 {request_id} 关联的失物记录不存在")
                actual_finder = found_row['finder_uid']
                found_status = found_row['status']

                # 锁定 claim_request 行
                cur.execute(
                    "SELECT owner_uid, found_id, lost_id, status "
                    "FROM claim_request WHERE request_id = %s FOR UPDATE",
                    (request_id,)
                )
                req_row = cur.fetchone()
                if not req_row:
                    raise ValueError(f"认领请求 {request_id} 不存在")
                req_owner_uid = req_row['owner_uid']
                found_id = req_row['found_id']
                lost_id = req_row['lost_id']
                req_status = req_row['status']

                if actual_finder != finder_uid:
                    raise ValueError("只有物品发现者才能确认认领请求")
                if found_status != 'pending':
                    raise ValueError(f"该物品状态为 '{found_status}'，无法认领")
                if req_status != 'pending':
                    raise ValueError(f"该请求状态为 '{req_status}'，无法确认")

                # 1. 标记当前请求为 confirmed
                cur.execute(
                    "UPDATE claim_request SET status = 'confirmed' WHERE request_id = %s",
                    (request_id,)
                )
                # 2. 标记 found_item 为 claimed
                cur.execute(
                    "UPDATE found_item SET status = 'claimed' WHERE found_id = %s",
                    (found_id,)
                )
                # 3. 拒绝其他 pending 请求
                cur.execute(
                    "UPDATE claim_request SET status = 'rejected' "
                    "WHERE found_id = %s AND request_id != %s AND status = 'pending'",
                    (found_id, request_id)
                )
                # 4. 增加 finder 统计
                self._change_user_stat(finder_uid, "handover_success_count", 1, conn)
                self._change_user_stat(finder_uid, "credit_score", credit_bonus, conn)
                self._insert_credit_log(finder_uid, credit_bonus, "claim_confirm",
                                        "成功归还物品，认领已确认", found_id, conn)
                # 5. 如果关联了 lost_item，同步更新并维护计数
                if lost_id:
                    cur.execute(
                        "UPDATE lost_item SET status = 'found' "
                        "WHERE lost_id = %s AND status = 'searching'",
                        (lost_id,)
                    )
                    if cur.rowcount > 0:
                        cur.execute(
                            "SELECT owner_uid FROM lost_item WHERE lost_id = %s",
                            (lost_id,)
                        )
                        lost_row = cur.fetchone()
                        if lost_row:
                            lost_owner = lost_row['owner_uid']
                            self._change_user_stat(lost_owner, "lost_posted_count", -1, conn)

                # 6. found_item 已认领，减少 finder 的 found_reported_count
                self._change_user_stat(finder_uid, "found_reported_count", -1, conn)

                print(f"认领请求 {request_id} 已确认，found_item={found_id} 已认领")

    def reject_claim_request(self, request_id, finder_uid):
        """发现者拒绝认领请求。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT cr.owner_uid, cr.found_id, cr.status, fi.finder_uid "
                    "FROM claim_request cr "
                    "JOIN found_item fi ON cr.found_id = fi.found_id "
                    "WHERE cr.request_id = %s "
                    "FOR UPDATE",
                    (request_id,)
                )
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"认领请求 {request_id} 不存在")
                req_status = row['status']
                actual_finder = row['finder_uid']

                if actual_finder != finder_uid:
                    raise ValueError("只有物品发现者才能拒绝认领请求")
                if req_status != 'pending':
                    raise ValueError(f"该请求状态为 '{req_status}'，无法拒绝")

                cur.execute(
                    "UPDATE claim_request SET status = 'rejected' WHERE request_id = %s",
                    (request_id,)
                )
                print(f"认领请求 {request_id} 已被拒绝")

    # -------------------- 查询方法 --------------------

    def get_claim_requests_for_item(self, found_id):
        """获取某个 found_item 的所有认领请求"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT cr.request_id, cr.owner_uid, cr.lost_id, cr.status, "
                    "cr.created_at, u.username "
                    "FROM claim_request cr "
                    "JOIN user u ON cr.owner_uid = u.uid "
                    "WHERE cr.found_id = %s "
                    "ORDER BY cr.created_at ASC",
                    (found_id,)
                )
                return cur.fetchall()

    def get_claim_requests_by_owner(self, owner_uid):
        """获取某用户发起的所有认领请求"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT cr.request_id, cr.found_id, cr.lost_id, cr.status, cr.created_at "
                    "FROM claim_request cr "
                    "WHERE cr.owner_uid = %s "
                    "ORDER BY cr.created_at DESC",
                    (owner_uid,)
                )
                return cur.fetchall()

    def has_claim_for_lost(self, lost_id):
        """检查某个 lost_item 是否已有认领请求（无论状态）。

        用于 get_unmatched_lost 判断：有认领请求 = 已被匹配，不再出现在未匹配列表。
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM claim_request WHERE lost_id = %s LIMIT 1",
                    (lost_id,)
                )
                return cur.fetchone() is not None

    def get_pending_claims_for_finder(self, finder_uid):
        """获取发现者发布的物品中待处理的认领请求"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT cr.request_id, cr.owner_uid, cr.found_id, cr.lost_id, "
                    "cr.status, cr.created_at, u.username, fi.description "
                    "FROM claim_request cr "
                    "JOIN found_item fi ON cr.found_id = fi.found_id "
                    "JOIN user u ON cr.owner_uid = u.uid "
                    "WHERE fi.finder_uid = %s AND cr.status = 'pending' "
                    "ORDER BY cr.created_at ASC",
                    (finder_uid,)
                )
                return cur.fetchall()

    # ==================== 跨库连接查询 ====================

    def get_user_dashboard_connections(self, uid):
        """获取用户首页的两库连接数据"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT cr.request_id, cr.found_id, cr.lost_id, cr.status, "
                    "cr.created_at, cr.owner_uid, u.username AS claimant_name, "
                    "fi.description AS found_desc "
                    "FROM claim_request cr "
                    "JOIN found_item fi ON cr.found_id = fi.found_id "
                    "JOIN user u ON cr.owner_uid = u.uid "
                    "WHERE fi.finder_uid = %s "
                    "ORDER BY cr.created_at DESC",
                    (uid,)
                )
                my_found_claims = cur.fetchall()

                cur.execute(
                    "SELECT cr.request_id, cr.found_id, cr.lost_id, cr.status, "
                    "cr.created_at, fi.finder_uid, u.username AS finder_name, "
                    "fi.description AS found_desc, fi.found_location "
                    "FROM claim_request cr "
                    "JOIN found_item fi ON cr.found_id = fi.found_id "
                    "JOIN user u ON fi.finder_uid = u.uid "
                    "WHERE cr.owner_uid = %s "
                    "ORDER BY cr.created_at DESC",
                    (uid,)
                )
                my_lost_claims = cur.fetchall()

                return {
                    "my_found_claims": my_found_claims,
                    "my_lost_claims": my_lost_claims
                }

    def get_found_item_with_claims(self, found_id):
        """获取某个 found_item 详情及其所有认领请求。

        claimed_by_uid / claimed_at 通过 LEFT JOIN claim_request 获取，
        避免依赖 found_item 表上不存在的列。
        返回列序：found_id, finder_uid, found_time, found_location,
                  description, status, create_time, finder_name,
                  claimed_by_uid, claimed_at
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT fi.found_id, fi.finder_uid, fi.found_time, fi.found_location, "
                    "fi.description, fi.status, fi.create_time, u.username AS finder_name, "
                    "cr.owner_uid AS claimed_by_uid, cr.created_at AS claimed_at "
                    "FROM found_item fi "
                    "JOIN user u ON fi.finder_uid = u.uid "
                    "LEFT JOIN claim_request cr ON fi.found_id = cr.found_id "
                    "  AND cr.status = 'confirmed' "
                    "WHERE fi.found_id = %s",
                    (found_id,)
                )
                item = cur.fetchone()
                if not item:
                    return None

                cur.execute(
                    "SELECT cr.request_id, cr.owner_uid, cr.lost_id, cr.status, "
                    "cr.created_at, u.username "
                    "FROM claim_request cr "
                    "JOIN user u ON cr.owner_uid = u.uid "
                    "WHERE cr.found_id = %s "
                    "ORDER BY cr.created_at ASC",
                    (found_id,)
                )
                claims = cur.fetchall()
                return {"item": item, "claims": claims}

    def get_lost_item_matches(self, lost_id):
        """获取某个 lost_item 及可能匹配的 found_item 列表"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT li.lost_id, li.owner_uid, li.last_seen_time, li.last_seen_location, "
                    "li.description, li.status, li.create_time, u.username, u.campus "
                    "FROM lost_item li "
                    "JOIN user u ON li.owner_uid = u.uid "
                    "WHERE li.lost_id = %s",
                    (lost_id,)
                )
                item = cur.fetchone()
                if not item:
                    return None

                cur.execute(
                    "SELECT fi.found_id, fi.finder_uid, fi.found_time, fi.found_location, "
                    "fi.description, fi.create_time, u2.username AS finder_name "
                    "FROM found_item fi "
                    "JOIN user u2 ON fi.finder_uid = u2.uid "
                    "JOIN user u1 ON u1.uid = %s "
                    "WHERE fi.status = 'pending' "
                    "AND u2.campus = u1.campus "
                    "AND fi.found_time >= %s "
                    "ORDER BY fi.create_time DESC "
                    "LIMIT 20",
                    (item['owner_uid'], item['last_seen_time'])
                )
                matches = cur.fetchall()

                cur.execute(
                    "SELECT cr.request_id, cr.found_id, cr.status, cr.created_at "
                    "FROM claim_request cr "
                    "WHERE cr.lost_id = %s",
                    (lost_id,)
                )
                claims = cur.fetchall()
                return {"item": item, "matches": matches, "claims": claims}

    # ==================== 自动匹配 ====================

    def _load_match_config(self):
        """实例化时从 system_config 表加载匹配参数，失败时使用默认值。"""
        try:
            from utils.config_loader import ConfigLoader
            self.SIMILARITY_THRESHOLD = ConfigLoader.get_float('match_similarity_threshold', 0.6)
            self.MAX_MATCHES = ConfigLoader.get_int('match_max_results', 10)
            self.USE_AI_MATCHING = ConfigLoader.get_bool('match_use_ai', False)
            self.TIME_BUFFER_HOURS = ConfigLoader.get_int('match_time_buffer_hours', 24)
        except Exception:
            self.SIMILARITY_THRESHOLD = 0.6
            self.MAX_MATCHES = 10
            self.USE_AI_MATCHING = False
            self.TIME_BUFFER_HOURS = 24

    SIMILARITY_THRESHOLD = 0.6
    MAX_MATCHES = 10
    USE_AI_MATCHING = False
    # ⚠️ [临时测试开关] 允许自己匹配自己。
    # True  = 自己的寻物也能与自己的招领匹配（用于测试）
    # False = 排除 owner_uid 相同的物品（正常生产逻辑，测试完成后必须恢复为 False）
    ENABLE_SELF_MATCH = True

    # --- 文本相似度计算 ---
    @staticmethod
    def _char_bigrams(text):
        if not text:
            return set()
        cleaned = re.sub(r'[^一-鿿\w]', '', str(text))
        if len(cleaned) < 2:
            return {cleaned} if cleaned else set()
        return {cleaned[i:i+2] for i in range(len(cleaned)-1)}

    @staticmethod
    def _text_similarity(text1, text2):
        if not text1 or not text2:
            return 0.0
        b1 = Both_find_and_lost._char_bigrams(text1)
        b2 = Both_find_and_lost._char_bigrams(text2)
        if not b1 or not b2:
            return 0.0
        intersection = b1 & b2
        union = b1 | b2
        return len(intersection) / len(union) if union else 0.0

    @staticmethod
    def _substring_match(needle, haystack):
        """检查 needle 是否作为子串出现在 haystack 中。
        用于跨字段匹配：如 found 的「颜色=黑色」是否出现在 lost 的描述池中。"""
        if not needle or not haystack:
            return 0.0
        # 直接子串匹配
        if needle in haystack:
            return 1.0
        # 尝试分词后的部分匹配（处理"深蓝色" vs "蓝色"的情况）
        # 取 needle 的后半段（如"深蓝色"→"蓝色"）再试
        if len(needle) > 2:
            for i in range(1, len(needle)):
                sub = needle[i:]
                if len(sub) >= 2 and sub in haystack:
                    return 0.8
        return 0.0

    @staticmethod
    def _parse_structured_desc(description):
        """从结构化描述中提取字段字典。使用分号分隔后逐段匹配，避免 .+? 截断句号内容。"""
        fields = {}
        if not description:
            return fields
        # 按分隔符拆分，再逐段匹配【key】value
        segments = re.split(r'[；;]', str(description))
        for seg in segments:
            seg = seg.strip()
            if not seg:
                continue
            m = re.match(r'【(.+?)】\s*(.+)', seg)
            if m:
                key = m.group(1).strip()
                value = m.group(2).strip()
                if value and value != 'null':
                    fields[key] = value
        return fields

    @staticmethod
    def _field_match_score(fields1, fields2, debug=False):
        """计算两个字段字典的加权匹配得分。

        核心改进：
        - 双方都有某字段 → 直接文本相似度比较（全权重）
        - 仅一方有某字段 → 用该字段值去搜索另一方的所有字段值拼接池（半权重）
        - 双方都无某字段 → 权重依然计入分母，但得分为 0（避免分母缩小虚高）
        - 打印每个字段的原始值 + 相似度（debug=True 时）
        """
        if not fields1 or not fields2:
            return 0.0

        weights = {
            '物品名称': 0.15,
            '类别': 0.20,
            '颜色': 0.18,
            '品牌/标识': 0.15,
            '材质': 0.10,
            '特征': 0.08,
            '尺寸': 0.05,
            '成色': 0.04,
            '描述': 0.03,
            '备注': 0.02,
        }

        # 构建每方的"描述池"——所有字段值拼接，用于跨字段查找
        pool1 = ' '.join(str(v) for v in fields1.values())
        pool2 = ' '.join(str(v) for v in fields2.values())

        total_weight = 0.0
        score = 0.0
        detail_parts = []

        for key, weight in weights.items():
            v1 = fields1.get(key, '')
            v2 = fields2.get(key, '')
            total_weight += weight

            if v1 and v2:
                # 双方都有 → 直接比较（全权重）
                sim = Both_find_and_lost._text_similarity(v1, v2)
                score += sim * weight
                detail_parts.append(f"{key}: 「{v1[:15]}」↔「{v2[:15]}」={sim:.2f}×{weight:.2f}")
            elif v1 and not v2:
                # 仅 fields1 有 → 在 fields2 的描述池中子串搜索（半权重）
                sim = Both_find_and_lost._substring_match(v1, pool2)
                score += sim * weight * 0.5
                detail_parts.append(f"{key}: 「{v1[:15]}」→pool2(半权)={sim:.2f}×{weight:.2f}×0.5")
            elif v2 and not v1:
                # 仅 fields2 有 → 在 fields1 的描述池中子串搜索（半权重）
                sim = Both_find_and_lost._substring_match(v2, pool1)
                score += sim * weight * 0.5
                detail_parts.append(f"{key}: pool1←「{v2[:15]}」(半权)={sim:.2f}×{weight:.2f}×0.5")
            else:
                # 双方都无
                detail_parts.append(f"{key}: (both empty)")

        result = score / total_weight if total_weight > 0 else 0.0

        if debug:
            print(f"[字段得分] {', '.join(detail_parts)} → {result:.4f}")

        return result

    @staticmethod
    def compare_descriptions_ai(desc1, desc2):
        try:
            from utils.ai_tool import AITool
            # TODO: 调用 AITool 的语义比较能力
            return 0.0
        except ImportError:
            return 0.0

    # 是否打印匹配得分明细（调试用，生产环境应设为 False）
    DEBUG_MATCH_SCORE = True

    @staticmethod
    def _calculate_match_score(source_desc, target_desc,
                               source_norm=None, target_norm=None,
                               source_location='', source_time='',
                               target_location='', target_time=''):
        """使用 utils.similarity 模块计算两点物品的匹配得分。

        Args:
            source_desc: 源物品的 DB 结构化描述
            target_desc: 目标物品的 DB 结构化描述
            source_location, source_time: 源物品的地点/时间
            target_location, target_time: 目标物品的地点/时间
        """
        item1 = build_item_dict(
            source_desc,
            location=source_location or '',
            time=str(source_time) if source_time else '',
        )
        item2 = build_item_dict(
            target_desc,
            location=target_location or '',
            time=str(target_time) if target_time else '',
        )
        return compute_match_score(
            item1, item2,
            debug=Both_find_and_lost.DEBUG_MATCH_SCORE,
        )

    # --- 匹配主流程 ---

    def _gen_source_norm(self, desc, item_type, location, time_str, fallback=None):
        """为源物品生成规范化文本（统一处理 normalized_text 回退逻辑）。"""
        if fallback is not None:
            return fallback
        return normalize_from_db_desc(
            desc, item_type,
            location=location or '',
            time=time_str or '',
        )

    def _score_candidate(self, source_desc, source_norm, target_desc, target_time, target_loc, target_type):
        """对单个候选项进行评分。返回 (score, reason) 或 (None, None)。"""
        target_norm = normalize_from_db_desc(
            target_desc, target_type,
            location=target_loc or '',
            time=str(target_time) if target_time else '',
        )
        score = self._calculate_match_score(
            source_desc, target_desc,
            source_norm=source_norm,
            target_norm=target_norm,
        )
        if score >= self.SIMILARITY_THRESHOLD:
            return score, self._build_match_reason(source_desc, target_desc, score)
        return None, None

    def _finalize_matches(self, matches, source_label, source_id, id_key):
        """排序、截断并打印匹配结果。"""
        matches.sort(key=lambda x: x["score"], reverse=True)
        result = matches[:self.MAX_MATCHES]
        if result:
            ids = [m[id_key] for m in result]
            print(f"{source_label}={source_id} 匹配到 {len(result)} 个候选项: {ids}")
        return result

    def try_match_found_lost(self, found_id, normalized_text=None):
        """当发现者发布新 found_item 后调用，在 lost_item 库中查找可能匹配的失物。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT fi.found_id, fi.finder_uid, fi.found_time, fi.found_location, "
                    "fi.description, u.campus "
                    "FROM found_item fi "
                    "JOIN user u ON fi.finder_uid = u.uid "
                    "WHERE fi.found_id = %s",
                    (found_id,)
                )
                found_row = cur.fetchone()
                if not found_row:
                    return []
                finder_uid = found_row['finder_uid']
                found_time = found_row['found_time']
                found_location = found_row['found_location']
                found_desc = found_row['description']
                campus = found_row['campus']

                if self.ENABLE_SELF_MATCH:
                    self_exclude_sql = ""
                    self_exclude_params = ()
                else:
                    self_exclude_sql = "AND li.owner_uid != %s "
                    self_exclude_params = (finder_uid,)

                time_buffer = getattr(self, 'TIME_BUFFER_HOURS', 24)
                cur.execute(
                    "SELECT li.lost_id, li.owner_uid, li.last_seen_time, li.last_seen_location, "
                    "li.description, u.username, u.campus "
                    "FROM lost_item li "
                    "JOIN user u ON li.owner_uid = u.uid "
                    "WHERE li.status = 'searching' AND u.campus = %s "
                    + self_exclude_sql +
                    "AND (li.last_seen_time <= DATE_ADD(%s, INTERVAL %s HOUR) "
                    "     OR li.last_seen_time IS NULL) "
                    "ORDER BY li.create_time DESC "
                    "LIMIT 100",
                    (campus,) + self_exclude_params + (found_time or '1970-01-01', time_buffer)
                )
                candidates = cur.fetchall()

                print(f"[match] found_id={found_id} campus={campus} "
                      f"found_time={found_time} buffer={time_buffer}h "
                      f"candidates={len(candidates)} threshold={self.SIMILARITY_THRESHOLD}")

                if not candidates:
                    print(f"[match] ⚠️ found_id={found_id} 候选数为 0！检查: "
                          f"campus='{campus}', found_time='{found_time}', "
                          f"ENABLE_SELF_MATCH={self.ENABLE_SELF_MATCH}")

                # 为源物品生成规范化文本（如果调用方未提供）
                if not normalized_text:
                    source_norm = normalize_from_db_desc(
                        found_desc, 'found',
                        location=found_location or '',
                        time=str(found_time) if found_time else '',
                    )
                else:
                    source_norm = normalized_text

                matches = []
                for row in candidates:
                    lost_id_val = row['lost_id']
                    owner_uid = row['owner_uid']
                    last_time = row['last_seen_time']
                    last_loc = row['last_seen_location']
                    lost_desc = row['description']
                    owner_name = row['username']
                    lost_campus = row['campus']

                    # 为候选 lost_item 生成规范化文本
                    target_norm = normalize_from_db_desc(
                        lost_desc, 'lost',
                        location=last_loc or '',
                        time=str(last_time) if last_time else '',
                    )

                    score = self._calculate_match_score(
                        found_desc, lost_desc,
                        source_norm=source_norm,
                        target_norm=target_norm,
                        source_location=found_location or '',
                        source_time=str(found_time) if found_time else '',
                        target_location=last_loc or '',
                        target_time=str(last_time) if last_time else '',
                    )
                    if self.DEBUG_MATCH_SCORE:
                        print(f"[match] found_id={found_id} vs lost_id={lost_id_val} "
                              f"score={score:.4f} threshold={self.SIMILARITY_THRESHOLD}")
                    if score >= self.SIMILARITY_THRESHOLD:
                        reason = self._build_match_reason(found_desc, lost_desc, score)
                        matches.append({
                            "lost_id": lost_id_val,
                            "owner_uid": owner_uid,
                            "owner_name": owner_name,
                            "last_seen_time": str(last_time) if last_time else None,
                            "last_seen_location": last_loc,
                            "description": lost_desc,
                            "campus": lost_campus,
                            "score": round(score, 4),
                            "match_reason": reason,
                        })
                matches.sort(key=lambda x: x["score"], reverse=True)
                result = matches[:self.MAX_MATCHES]
                if result:
                    scores_str = ", ".join(f"{m['lost_id']}={m['score']:.4f}" for m in result)
                    print(f"[match] ✅ found_id={found_id} 匹配到 {len(result)} 个 lost_item: "
                          f"{scores_str}")
                else:
                    print(f"[match] ⚠️ found_id={found_id} 零匹配 "
                          f"(检查了 {len(candidates)} 个候选，阈值={self.SIMILARITY_THRESHOLD})")
                return result

    def try_match_lost_found(self, lost_id, normalized_text=None):
        """当失主发布新 lost_item 后调用，在 found_item 库中查找可能匹配的招领物品。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT li.lost_id, li.owner_uid, li.last_seen_time, li.last_seen_location, "
                    "li.description, u.campus "
                    "FROM lost_item li "
                    "JOIN user u ON li.owner_uid = u.uid "
                    "WHERE li.lost_id = %s",
                    (lost_id,)
                )
                lost_row = cur.fetchone()
                if not lost_row:
                    return []
                owner_uid = lost_row['owner_uid']
                last_time = lost_row['last_seen_time']
                last_loc = lost_row['last_seen_location']
                lost_desc = lost_row['description']
                campus = lost_row['campus']

                if self.ENABLE_SELF_MATCH:
                    self_exclude_sql = ""
                    self_exclude_params = ()
                else:
                    self_exclude_sql = "AND fi.finder_uid != %s "
                    self_exclude_params = (owner_uid,)

                time_buffer = getattr(self, 'TIME_BUFFER_HOURS', 24)
                cur.execute(
                    "SELECT fi.found_id, fi.finder_uid, fi.found_time, fi.found_location, "
                    "fi.description, u.username, u.campus "
                    "FROM found_item fi "
                    "JOIN user u ON fi.finder_uid = u.uid "
                    "WHERE fi.status = 'pending' AND u.campus = %s "
                    + self_exclude_sql +
                    "AND (fi.found_time >= DATE_SUB(%s, INTERVAL %s HOUR) "
                    "     OR fi.found_time IS NULL) "
                    "ORDER BY fi.create_time DESC "
                    "LIMIT 100",
                    (campus,) + self_exclude_params + (last_time or '1970-01-01', time_buffer)
                )
                candidates = cur.fetchall()

<<<<<<< HEAD
                source_norm = self._gen_source_norm(
                    lost_desc, 'lost', last_loc, str(last_time) if last_time else '',
                    fallback=normalized_text,
                )
=======
                print(f"[match] lost_id={lost_id} campus={campus} "
                      f"last_time={last_time} buffer={time_buffer}h "
                      f"candidates={len(candidates)} threshold={self.SIMILARITY_THRESHOLD}")

                if not candidates:
                    print(f"[match] ⚠️ lost_id={lost_id} 候选数为 0！检查: "
                          f"campus='{campus}', last_time='{last_time}', "
                          f"ENABLE_SELF_MATCH={self.ENABLE_SELF_MATCH}")

                # 为源物品生成规范化文本（如果调用方未提供）
                if not normalized_text:
                    source_norm = normalize_from_db_desc(
                        lost_desc, 'lost',
                        location=last_loc or '',
                        time=str(last_time) if last_time else '',
                    )
                else:
                    source_norm = normalized_text
>>>>>>> f10442d8c73c9d2d3986907c90297c7b26766451

                matches = []
                for row in candidates:
                    score, reason = self._score_candidate(
                        lost_desc, source_norm, row['description'],
                        row['found_time'], row['found_location'], 'found',
                    )
<<<<<<< HEAD
                    if score is not None:
=======

                    score = self._calculate_match_score(
                        lost_desc, found_desc,
                        source_norm=source_norm,
                        target_norm=target_norm,
                        source_location=last_loc or '',
                        source_time=str(last_time) if last_time else '',
                        target_location=found_location or '',
                        target_time=str(found_time) if found_time else '',
                    )
                    if self.DEBUG_MATCH_SCORE:
                        print(f"[match] lost_id={lost_id} vs found_id={fid} "
                              f"score={score:.4f} threshold={self.SIMILARITY_THRESHOLD}")
                    if score >= self.SIMILARITY_THRESHOLD:
                        reason = self._build_match_reason(lost_desc, found_desc, score)
>>>>>>> f10442d8c73c9d2d3986907c90297c7b26766451
                        matches.append({
                            "found_id": row['found_id'],
                            "finder_uid": row['finder_uid'],
                            "finder_name": row['username'],
                            "found_time": str(row['found_time']) if row['found_time'] else None,
                            "found_location": row['found_location'],
                            "description": row['description'],
                            "campus": row['campus'],
                            "score": round(score, 4),
                            "match_reason": reason,
                        })
<<<<<<< HEAD
                return self._finalize_matches(matches, "lost_id", lost_id, "found_id")
=======
                matches.sort(key=lambda x: x["score"], reverse=True)
                result = matches[:self.MAX_MATCHES]
                if result:
                    scores_str = ", ".join(f"{m['found_id']}={m['score']:.4f}" for m in result)
                    print(f"[match] ✅ lost_id={lost_id} 匹配到 {len(result)} 个 found_item: "
                          f"{scores_str}")
                else:
                    print(f"[match] ⚠️ lost_id={lost_id} 零匹配 "
                          f"(检查了 {len(candidates)} 个候选，阈值={self.SIMILARITY_THRESHOLD})")
                return result
>>>>>>> f10442d8c73c9d2d3986907c90297c7b26766451

    @staticmethod
    def _build_match_reason(desc1, desc2, score):
        fields1 = Both_find_and_lost._parse_structured_desc(desc1)
        fields2 = Both_find_and_lost._parse_structured_desc(desc2)
        matched = []
        for key in ('类别', '颜色', '品牌/标识', '材质'):
            v1 = fields1.get(key, '')
            v2 = fields2.get(key, '')
            if v1 and v2 and v1 == v2:
                matched.append(f"{key}相同({v1})")
            elif v1 and v2:
                sim = Both_find_and_lost._text_similarity(v1, v2)
                if sim > 0.3:
                    matched.append(f"{key}相似")
        if score >= 0.6:
            level = "高度相似"
        elif score >= 0.4:
            level = "较相似"
        elif score >= 0.2:
            level = "可能匹配"
        else:
            level = "低匹配"
        detail = "、".join(matched[:3]) if matched else "描述有交集"
        return f"{level}（{detail}）"

    # ==================== 旧接口兼容 ====================
    def claim_found_item(self, found_id, owner_uid):
        """[已弃用] 直接认领（绕过认领请求机制）。"""
        import warnings
        warnings.warn(
            "claim_found_item is deprecated. Use create_claim_request + confirm_claim_request instead.",
            DeprecationWarning, stacklevel=2
        )
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT finder_uid, status FROM found_item WHERE found_id = %s",
                    (found_id,)
                )
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"失物记录 {found_id} 不存在")
                finder_uid = row['finder_uid']
                status = row['status']
                if status != 'pending':
                    raise ValueError(f"该物品状态为 '{status}'，无法认领")

                cur.execute(
                    "UPDATE found_item SET status = 'claimed' WHERE found_id = %s",
                    (found_id,)
                )
                self._change_user_stat(finder_uid, "handover_success_count", 1, conn)
                self._change_user_stat(finder_uid, "credit_score", 30, conn)
                print(f"失物 {found_id} 已标记为认领（直接认领），归还人 uid={finder_uid}")

    # ==================== 认领/取消认领（user_claim_found / user_claim_lost） ====================

    def claim_item(self, item_type, item_id, claimant_uid):
        """认领物品（招领：'这是我的失物' / 寻物：'我找到了'）。

        支持多人协调认领：
        - 第1个人认领：正常成功
        - 第2个人认领：成功 + 自动创建认领人之间的聊天
        - 第3个人及以上：阻止，显示"已有两人认领，正在协调"

        Args:
            item_type: 'found' 或 'lost'
            item_id: found_id 或 lost_id
            claimant_uid: 认领人 UID

        Returns:
            dict: {
                'success': bool,
                'claim_count': int,     # 当前活跃认领人数
                'reason': str|None,     # 'duplicate' | 'blocked' | None
                'message': str|None,    # 用户提示信息
                'chat_conv_id': int|None,  # 第二人认领时自动创建的聊天会话ID
            }
        """
        table = 'user_claim_found' if item_type == 'found' else 'user_claim_lost'
        id_col = 'found_id' if item_type == 'found' else 'lost_id'
        uid_col = 'claimant_uid' if item_type == 'found' else 'finder_uid'

        with self.txn() as conn:
            with conn.cursor() as cur:
                # 检查当前用户是否已有活跃认领
                cur.execute(
                    f"SELECT id FROM {table} WHERE {id_col} = %s AND {uid_col} = %s AND status = 'active'",
                    (item_id, claimant_uid)
                )
                if cur.fetchone():
                    return {'success': False, 'claim_count': -1, 'reason': 'duplicate',
                            'message': '您已认领该物品', 'chat_conv_id': None}

                # 统计当前活跃认领人数
                cur.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE {id_col} = %s AND status = 'active'",
                    (item_id,)
                )
                active_count = cur.fetchone()[0]

                # 已有2人认领，阻止第三人
                if active_count >= 2:
                    return {'success': False, 'claim_count': active_count, 'reason': 'blocked',
                            'message': '已有两人认领，正在协调中，请稍后再试', 'chat_conv_id': None}

                # 获取第一位认领人的UID（用于创建聊天）
                first_claimant_uid = None
                if active_count == 1:
                    cur.execute(
                        f"SELECT {uid_col} FROM {table} WHERE {id_col} = %s AND status = 'active' ORDER BY updated_at ASC LIMIT 1",
                        (item_id,)
                    )
                    row = cur.fetchone()
                    if row:
                        first_claimant_uid = row[0]

                # 重新激活取消记录或插入新记录
                cur.execute(
                    f"SELECT id FROM {table} WHERE {id_col} = %s AND {uid_col} = %s AND status = 'cancelled'",
                    (item_id, claimant_uid)
                )
                if cur.fetchone():
                    cur.execute(
                        f"UPDATE {table} SET status = 'active', updated_at = NOW() "
                        f"WHERE {id_col} = %s AND {uid_col} = %s",
                        (item_id, claimant_uid)
                    )
                else:
                    cur.execute(
                        f"INSERT INTO {table} ({id_col}, {uid_col}, status) VALUES (%s, %s, 'active')",
                        (item_id, claimant_uid)
                    )

                # 同步更新主表状态
                if item_type == 'found':
                    cur.execute(
                        "UPDATE found_item SET status = 'claimed' WHERE found_id = %s AND status = 'pending'",
                        (item_id,)
                    )
                else:
                    cur.execute(
                        "UPDATE lost_item SET status = 'found' WHERE lost_id = %s AND status = 'searching'",
                        (item_id,)
                    )

                new_count = active_count + 1
                print(f"[claim] {item_type}={item_id} claimed by uid={claimant_uid} (active_count={new_count})")

                # 第二人认领：自动创建聊天
                chat_conv_id = None
                if new_count == 2 and first_claimant_uid:
                    try:
                        from dal.Chat_SQL import Chat_SQL
                        chat_db = Chat_SQL()
                        chat_conv_id = chat_db.get_or_create_conversation(
                            item_id, first_claimant_uid, claimant_uid
                        )
                        # 发送系统消息
                        chat_db.send_message(chat_conv_id, claimant_uid,
                            f"系统消息：该物品已有两人认领，请在此协商确认物品归属。")
                        print(f"[claim] 自动创建认领协调聊天 conv_id={chat_conv_id} "
                              f"between {first_claimant_uid} and {claimant_uid}")
                    except Exception as e:
                        print(f"[claim] 自动创建聊天失败: {e}")

                return {'success': True, 'claim_count': new_count, 'reason': None,
                        'message': '认领成功', 'chat_conv_id': chat_conv_id}

    def unclaim_item(self, item_type, item_id, claimant_uid):
        """取消认领。

        如果第一认领人取消，第二认领人将成为唯一认领人，释放一个认领名额。

        Returns:
            dict: {
                'success': bool,
                'remaining_count': int,  # 取消后剩余的活跃认领人数
                'message': str,
                'slot_opened': bool,     # 是否释放了一个认领名额（可供第三人认领）
            }
        """
        table = 'user_claim_found' if item_type == 'found' else 'user_claim_lost'
        id_col = 'found_id' if item_type == 'found' else 'lost_id'
        uid_col = 'claimant_uid' if item_type == 'found' else 'finder_uid'

        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"UPDATE {table} SET status = 'cancelled', updated_at = NOW() "
                    f"WHERE {id_col} = %s AND {uid_col} = %s AND status = 'active'",
                    (item_id, claimant_uid)
                )
                if cur.rowcount == 0:
                    return {'success': False, 'remaining_count': -1,
                            'message': '没有可取消的认领', 'slot_opened': False}

                # 统计剩余活跃认领人数
                cur.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE {id_col} = %s AND status = 'active'",
                    (item_id,)
                )
                remaining = cur.fetchone()[0]

                slot_opened = False
                # 如果从2人变为1人，释放了一个名额
                if remaining == 1:
                    slot_opened = True

                # 恢复主表状态（如果没有其他活跃认领）
                if remaining == 0:
                    if item_type == 'found':
                        cur.execute(
                            "UPDATE found_item SET status = 'pending' WHERE found_id = %s",
                            (item_id,)
                        )
                    else:
                        cur.execute(
                            "UPDATE lost_item SET status = 'searching' WHERE lost_id = %s",
                            (item_id,)
                        )

                print(f"[unclaim] {item_type}={item_id} unclaimed by uid={claimant_uid} "
                      f"(remaining={remaining}, slot_opened={slot_opened})")
                return {'success': True, 'remaining_count': remaining,
                        'message': '已取消认领，认领名额已释放' if slot_opened else '已取消认领',
                        'slot_opened': slot_opened}

    def get_active_claimants(self, item_type, item_id):
        """获取物品的所有活跃认领人UID列表（按认领时间排序）。

        Returns:
            list of dict: [{'uid': int, 'claimed_at': str}, ...]
        """
        table = 'user_claim_found' if item_type == 'found' else 'user_claim_lost'
        id_col = 'found_id' if item_type == 'found' else 'lost_id'
        uid_col = 'claimant_uid' if item_type == 'found' else 'finder_uid'

        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {uid_col} AS uid, updated_at AS claimed_at "
                    f"FROM {table} WHERE {id_col} = %s AND status = 'active' "
                    f"ORDER BY updated_at ASC",
                    (item_id,)
                )
                rows = cur.fetchall()
                return [{'uid': r['uid'], 'claimed_at': str(r['claimed_at']) if r['claimed_at'] else None}
                        for r in rows]

    def get_active_claim_count(self, item_type, item_id):
        """获取物品的活跃认领人数。"""
        table = 'user_claim_found' if item_type == 'found' else 'user_claim_lost'
        id_col = 'found_id' if item_type == 'found' else 'lost_id'

        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE {id_col} = %s AND status = 'active'",
                    (item_id,)
                )
                row = cur.fetchone()
                return row[0] if row else 0

    def check_claimed_by_user(self, item_type, item_id, uid):
        """检查当前用户是否已认领该物品。"""
        if not uid:
            return False
        table = 'user_claim_found' if item_type == 'found' else 'user_claim_lost'
        id_col = 'found_id' if item_type == 'found' else 'lost_id'
        uid_col = 'claimant_uid' if item_type == 'found' else 'finder_uid'

        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT id FROM {table} WHERE {id_col} = %s AND {uid_col} = %s AND status = 'active'",
                    (item_id, uid)
                )
                return cur.fetchone() is not None

    def is_item_claimed(self, item_type, item_id):
        """检查物品是否已被任何人认领（全局）。"""
        table = 'user_claim_found' if item_type == 'found' else 'user_claim_lost'
        id_col = 'found_id' if item_type == 'found' else 'lost_id'

        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE {id_col} = %s AND status = 'active'",
                    (item_id,)
                )
                row = cur.fetchone()
                return (row[0] if row else 0) > 0

    # ==================== match_result 表操作 ====================

    def save_match_result(self, lost_id, found_id, score, match_details=None):
        """保存或更新一条匹配结果到 match_result 表。

        使用 INSERT ... ON DUPLICATE KEY UPDATE（而非 REPLACE INTO）：
          - INSERT: 新增行，create_time 自动填充 CURRENT_TIMESTAMP
          - UPDATE: 若 (lost_id, found_id) 已存在则更新 similarity，
            保留原始 create_time，避免 REPLACE INTO 的 DELETE+INSERT 副作用

        注意：match_result 表目前没有 match_details 列，但保留 match_details 参数
              以保持接口兼容（未来如需存储详情，可通过 DDL 添加该列）。
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                try:
                    cur.execute(
                        "INSERT INTO match_result "
                        "(lost_id, found_id, similarity) "
                        "VALUES (%s, %s, %s) "
                        "ON DUPLICATE KEY UPDATE "
                        "similarity = VALUES(similarity)",
                        (lost_id, found_id, score)
                    )
                except Exception:
                    import traceback
                    print(f"[save_match_result] ❌ INSERT 失败: "
                          f"lost_id={lost_id}, found_id={found_id}, score={score}")
                    traceback.print_exc()
                    raise
                return True

    def save_match_results_batch(self, lost_id, matches):
        """批量保存匹配结果（用于发布 lost_item 后保存多个 found 匹配）。

        步骤：
          1. 先删除 lost_id 的所有旧匹配记录（避免残留过期匹配）
          2. 逐条写入新匹配（使用 REPLACE INTO 防重复）

        Args:
            lost_id: 寻物物品 ID
            matches: list of dict，每个 dict 包含 found_id, score, details(可选)
        """
        import traceback

        # ── 1. 清除旧匹配 ──
        try:
            deleted = self.delete_match_results_for_lost(lost_id)
            print(f"[save_match_results_batch] 已清除 lost_id={lost_id} 的 {deleted} 条旧匹配")
        except Exception as e:
            print(f"[save_match_results_batch] ⚠️ 清除旧匹配失败 lost_id={lost_id}: {e}")
            traceback.print_exc()
            # 不清除也可以继续——REPLACE INTO 会处理同键冲突

        # ── 2. 批量写入新匹配 ──
        saved = 0
        for m in matches:
            found_id = m.get("found_id") or m.get("id")
            if not found_id:
                print(f"[save_match_results_batch] ⚠️ 跳过无效匹配（found_id 为空）: {m}")
                continue
            try:
                self.save_match_result(
                    lost_id=lost_id,
                    found_id=found_id,
                    score=m.get("score", 0),
                    match_details=m.get("details"),
                )
<<<<<<< HEAD
            except Exception as e:
                print(f"保存匹配记录失败: {e}")
=======
                saved += 1
            except Exception:
                print(f"[save_match_results_batch] ❌ 保存 lost={lost_id} found={found_id} 失败:")
                traceback.print_exc()
        print(f"[save_match_results_batch] lost_id={lost_id}: 成功写入 {saved}/{len(matches)} 条匹配")
        if saved == 0 and matches:
            raise RuntimeError(
                f"save_match_results_batch: lost_id={lost_id} 全部 {len(matches)} 条写入失败，"
                f"请检查 match_result 表是否存在、列名是否匹配、外键约束是否满足"
            )

    def save_match_results_for_lost(self, lost_id, matches):
        """为 lost_item 保存匹配结果（save_match_results_batch 的语义别名）。

        调用 save_match_results_batch 执行：先删除 lost_id 旧匹配，再批量写入。

        Args:
            lost_id: 寻物物品 ID
            matches: list of dict，每个 dict 包含 found_id, score, details(可选)
        """
        return self.save_match_results_batch(lost_id, matches)
>>>>>>> f10442d8c73c9d2d3986907c90297c7b26766451

    def save_match_results_for_found(self, found_id, matches):
        """批量保存匹配结果（用于发布 found_item 后保存多个 lost 匹配）。

        步骤：
          1. 先删除 found_id 的所有旧匹配记录（避免残留过期匹配）
          2. 逐条写入新匹配（使用 REPLACE INTO 防重复）

        Args:
            found_id: 招领物品 ID
            matches: list of dict，每个 dict 包含 lost_id, score, details(可选)
        """
        import traceback

        # ── 1. 清除旧匹配 ──
        try:
            deleted = self.delete_match_results_for_found(found_id)
            print(f"[save_match_results_for_found] 已清除 found_id={found_id} 的 {deleted} 条旧匹配")
        except Exception as e:
            print(f"[save_match_results_for_found] ⚠️ 清除旧匹配失败 found_id={found_id}: {e}")
            traceback.print_exc()
            # 不清除也可以继续——REPLACE INTO 会处理同键冲突

        # ── 2. 批量写入新匹配 ──
        saved = 0
        for m in matches:
            lost_id = m.get("lost_id") or m.get("id")
            if not lost_id:
                print(f"[save_match_results_for_found] ⚠️ 跳过无效匹配（lost_id 为空）: {m}")
                continue
            try:
                self.save_match_result(
                    lost_id=lost_id,
                    found_id=found_id,
                    score=m.get("score", 0),
                    match_details=m.get("details"),
                )
<<<<<<< HEAD
            except Exception as e:
                print(f"保存匹配记录失败: {e}")
=======
                saved += 1
            except Exception:
                print(f"[save_match_results_for_found] ❌ 保存 found={found_id} lost={lost_id} 失败:")
                traceback.print_exc()
        print(f"[save_match_results_for_found] found_id={found_id}: 成功写入 {saved}/{len(matches)} 条匹配")
        if saved == 0 and matches:
            raise RuntimeError(
                f"save_match_results_for_found: found_id={found_id} 全部 {len(matches)} 条写入失败，"
                f"请检查 match_result 表是否存在、列名是否匹配、外键约束是否满足"
            )
>>>>>>> f10442d8c73c9d2d3986907c90297c7b26766451

    def get_match_results_by_lost(self, lost_id):
        """获取指定 lost_item 的所有匹配结果（含 found_item 详情）。

        Returns:
            list of dict，按 score 降序排列
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT mr.id, mr.lost_id, mr.found_id, mr.similarity, "
                    "mr.create_time, "
                    "fi.finder_uid, fi.found_time, fi.found_location, fi.description, "
                    "fi.status, fi.create_time, u.username AS finder_name, u.campus "
                    "FROM match_result mr "
                    "JOIN found_item fi ON mr.found_id = fi.found_id "
                    "JOIN user u ON fi.finder_uid = u.uid "
                    "WHERE mr.lost_id = %s AND fi.status = 'pending' "
                    "ORDER BY mr.similarity DESC",
                    (lost_id,)
                )
                return cur.fetchall()

    def get_match_results_by_found(self, found_id):
        """获取指定 found_item 的所有匹配结果（含 lost_item 详情）。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT mr.id, mr.lost_id, mr.found_id, mr.similarity, "
                    "mr.create_time, "
                    "li.owner_uid, li.last_seen_time, li.last_seen_location, li.description, "
                    "li.status, li.create_time, u.username AS owner_name, u.campus "
                    "FROM match_result mr "
                    "JOIN lost_item li ON mr.lost_id = li.lost_id "
                    "JOIN user u ON li.owner_uid = u.uid "
                    "WHERE mr.found_id = %s AND li.status = 'searching' "
                    "ORDER BY mr.similarity DESC",
                    (found_id,)
                )
                return cur.fetchall()

    def get_all_match_results_for_user(self, uid):
        """获取用户所有 lost_item 的 match_result（用于 paired API）。

        返回按 lost_id 分组的匹配结果。

        Returns:
            list of dict，每个 dict 包含 lost_item 信息和匹配到的 found_item 列表
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT mr.lost_id, mr.found_id, mr.similarity, "
                    "mr.create_time AS match_create_time, "
                    "li.owner_uid, li.last_seen_time, li.last_seen_location, "
                    "li.description AS lost_desc, li.status AS lost_status, "
                    "li.create_time AS lost_create_time, "
                    "fi.finder_uid, fi.found_time, fi.found_location, "
                    "fi.description AS found_desc, fi.status AS found_status, "
                    "fi.create_time AS found_create_time, "
                    "u_finder.username AS finder_name "
                    "FROM match_result mr "
                    "JOIN lost_item li ON mr.lost_id = li.lost_id "
                    "JOIN found_item fi ON mr.found_id = fi.found_id "
                    "JOIN user u_finder ON fi.finder_uid = u_finder.uid "
                    "WHERE li.owner_uid = %s "
                    "AND li.status = 'searching' "
                    "AND fi.status = 'pending' "
                    "ORDER BY mr.lost_id, mr.similarity DESC",
                    (uid,)
                )
                return cur.fetchall()

    def has_match_results_for_lost(self, lost_id):
        """检查 lost_item 是否有匹配结果。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM match_result WHERE lost_id = %s LIMIT 1",
                    (lost_id,)
                )
                return cur.fetchone() is not None

    def get_all_matched_lost_ids(self, uid):
        """批量获取用户所有在 match_result 中有记录的 lost_id（单次查询）。

        用于 get_unmatched_lost 避免 N+1 问题。
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT DISTINCT mr.lost_id FROM match_result mr "
                    "JOIN lost_item li ON mr.lost_id = li.lost_id "
                    "WHERE li.owner_uid = %s",
                    (uid,)
                )
                return {row['lost_id'] for row in cur.fetchall()}

    def get_all_claimed_lost_ids(self, uid):
        """批量获取用户所有已发起过认领请求的 lost_id（单次查询，避免 N+1）。

        用于 get_unmatched_lost：有认领请求的 lost_item 视为已匹配，不再出现在未匹配列表。
        检查 claim_request 中 owner_uid = uid 的所有 lost_id（包括 pending/confirmed/rejected 状态）。
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT DISTINCT cr.lost_id FROM claim_request cr "
                    "WHERE cr.owner_uid = %s AND cr.lost_id IS NOT NULL",
                    (uid,)
                )
                return {row['lost_id'] for row in cur.fetchall()}

    def delete_match_results_for_lost(self, lost_id):
        """删除指定 lost_item 的所有匹配结果。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM match_result WHERE lost_id = %s",
                    (lost_id,)
                )
                return cur.rowcount

    def delete_match_results_for_found(self, found_id):
        """删除指定 found_item 的所有匹配结果。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM match_result WHERE found_id = %s",
                    (found_id,)
                )
                return cur.rowcount