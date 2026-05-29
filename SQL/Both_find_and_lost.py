import re
from .main import MySQL


class Both_find_and_lost(MySQL):
    """失物与招领的交叉业务：认领请求、自动匹配等"""
    def __init__(self):
        super().__init__()

    # ==================== 认领请求 ====================

    def create_claim_request(self, owner_uid, found_id, lost_id=None):
        """
        失主对某个 found_item 发起认领请求。
        lost_id 可选，用于关联失主自己的寻物启事。
        """
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                # 检查 found_item 是否存在且为 pending
                cur.execute(
                    "SELECT status FROM found_item WHERE found_id = %s",
                    (found_id,)
                )
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"失物记录 {found_id} 不存在")
                if row[0] != 'pending':
                    raise ValueError(f"该物品当前状态为 '{row[0]}'，无法发起认领")

                # 检查是否已有重复请求（唯一约束兜底，这里做友好提示）
                cur.execute(
                    "SELECT request_id, status FROM claim_request "
                    "WHERE owner_uid = %s AND found_id = %s",
                    (owner_uid, found_id)
                )
                existing = cur.fetchone()
                if existing:
                    raise ValueError(f"您已对该物品发起过认领请求（状态: {existing[1]}）")

                cur.execute(
                    "INSERT INTO claim_request (owner_uid, found_id, lost_id) "
                    "VALUES (%s, %s, %s)",
                    (owner_uid, found_id, lost_id)
                )
                request_id = cur.lastrowid
                conn.commit()
                print(f"认领请求 {request_id} 已创建: owner={owner_uid} -> found={found_id}")
                return request_id
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"创建认领请求失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def confirm_claim_request(self, request_id, finder_uid, credit_bonus=30):
        """
        发现者确认某个认领请求有效，将物品移交给该失主。

        使用 FOR UPDATE 行锁防止并发确认同一物品导致的竞态条件。
        （仅 pymysql 直连模式有效；API 网关模式下无事务保护，见风险清单）

        操作：
        - claim_request.status → 'confirmed'
        - found_item.status → 'claimed'
        - finder.handover_success_count +1, credit_score +credit_bonus
        - 若请求关联了 lost_item，同步更新 lost_item.status → 'found'
        - 该 found_item 的其他 pending 请求 → 'rejected'
        """
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                # 锁定 found_item 行，防止并发确认
                cur.execute(
                    "SELECT finder_uid, status FROM found_item "
                    "WHERE found_id = (SELECT found_id FROM claim_request WHERE request_id = %s) "
                    "FOR UPDATE",
                    (request_id,)
                )
                found_row = cur.fetchone()
                if not found_row:
                    raise ValueError(f"认领请求 {request_id} 关联的失物记录不存在")
                actual_finder, found_status = found_row

                # 锁定 claim_request 行
                cur.execute(
                    "SELECT owner_uid, found_id, lost_id, status "
                    "FROM claim_request WHERE request_id = %s FOR UPDATE",
                    (request_id,)
                )
                req_row = cur.fetchone()
                if not req_row:
                    raise ValueError(f"认领请求 {request_id} 不存在")
                req_owner_uid, found_id, lost_id, req_status = req_row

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

                # 5. 如果关联了 lost_item，同步更新
                if lost_id:
                    cur.execute(
                        "UPDATE lost_item SET status = 'found' "
                        "WHERE lost_id = %s AND status = 'searching'",
                        (lost_id,)
                    )

                conn.commit()
                print(f"认领请求 {request_id} 已确认，found_item={found_id} 已认领")
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"确认认领请求失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def reject_claim_request(self, request_id, finder_uid):
        """
        发现者拒绝某个认领请求。使用 FOR UPDATE 防止并发竞态。
        """
        conn = None
        try:
            conn = self.connect()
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
                _, _, req_status, actual_finder = row

                if actual_finder != finder_uid:
                    raise ValueError("只有物品发现者才能拒绝认领请求")
                if req_status != 'pending':
                    raise ValueError(f"该请求状态为 '{req_status}'，无法拒绝")

                cur.execute(
                    "UPDATE claim_request SET status = 'rejected' WHERE request_id = %s",
                    (request_id,)
                )
                conn.commit()
                print(f"认领请求 {request_id} 已被拒绝")
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"拒绝认领请求失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    # -------------------- 查询方法 --------------------

    def get_claim_requests_for_item(self, found_id):
        """获取某个 found_item 的所有认领请求"""
        conn = None
        try:
            conn = self.connect()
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
        except Exception as e:
            print(f"查询认领请求失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def get_claim_requests_by_owner(self, owner_uid):
        """获取某用户发起的所有认领请求"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT cr.request_id, cr.found_id, cr.lost_id, cr.status, cr.created_at "
                    "FROM claim_request cr "
                    "WHERE cr.owner_uid = %s "
                    "ORDER BY cr.created_at DESC",
                    (owner_uid,)
                )
                return cur.fetchall()
        except Exception as e:
            print(f"查询认领请求失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def get_pending_claims_for_finder(self, finder_uid):
        """获取发现者发布的物品中待处理的认领请求"""
        conn = None
        try:
            conn = self.connect()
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
        except Exception as e:
            print(f"查询待处理认领请求失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    # ==================== 跨库连接查询 ====================

    def get_user_dashboard_connections(self, uid):
        """获取用户首页的两库连接数据

        返回:
            1. my_found_claims: 我发现的物品被谁认领了
            2. my_lost_claims: 我遗失的物品我向哪些 found_item 发起了认领
        """
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                # 我发现的物品 → 他人的认领请求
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

                # 我发出的认领请求 → 对应他人发现的物品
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
        except Exception as e:
            print(f"查询首页连接数据失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def get_found_item_with_claims(self, found_id):
        """获取某个 found_item 详情及其所有认领请求"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT fi.found_id, fi.finder_uid, fi.found_time, fi.found_location, "
                    "fi.description, fi.status, fi.create_time, u.username AS finder_name "
                    "FROM found_item fi "
                    "JOIN user u ON fi.finder_uid = u.uid "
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
        except Exception as e:
            print(f"查询 found_item 详情失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def get_lost_item_matches(self, lost_id):
        """获取某个 lost_item 及可能匹配的 found_item 列表
        匹配规则：同校区 + found_time 在 last_seen_time 之后
        """
        conn = None
        try:
            conn = self.connect()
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

                # 查找可能匹配的 found_item（同校区、时间合理、状态 pending）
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
                    (item[1], item[2])  # owner_uid, last_seen_time
                )
                matches = cur.fetchall()

                # 查询该 lost_item 已发起的认领请求
                cur.execute(
                    "SELECT cr.request_id, cr.found_id, cr.status, cr.created_at "
                    "FROM claim_request cr "
                    "WHERE cr.lost_id = %s",
                    (lost_id,)
                )
                claims = cur.fetchall()

                return {"item": item, "matches": matches, "claims": claims}
        except Exception as e:
            print(f"查询 lost_item 匹配失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    # ==================== 自动匹配 ====================

    SIMILARITY_THRESHOLD = 0.12  # 匹配相似度阈值，高于此分视为潜在匹配
    MAX_MATCHES = 10  # 最多返回的匹配数量
    USE_AI_MATCHING = False  # 全局开关：是否启用 AI 语义匹配（开启后覆盖规则分数）

    # --- 文本相似度计算 ---

    @staticmethod
    def _char_bigrams(text):
        """提取中文文本的字符级 bigram 集合"""
        if not text:
            return set()
        cleaned = re.sub(r'[^一-鿿\w]', '', str(text))
        if len(cleaned) < 2:
            return {cleaned} if cleaned else set()
        return {cleaned[i:i + 2] for i in range(len(cleaned) - 1)}

    @staticmethod
    def _text_similarity(text1, text2):
        """计算两段文本的 Jaccard 相似度（基于字符 bigram）"""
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
    def _parse_structured_desc(description):
        """从结构化描述中提取字段字典（支持【字段名】值 格式）"""
        fields = {}
        if not description:
            return fields
        pattern = re.compile(r'【(.+?)】\s*(.+?)(?=；|;|，|。|$)', re.DOTALL)
        for match in pattern.finditer(str(description)):
            key = match.group(1).strip()
            value = match.group(2).strip()
            if value and value != 'null':
                fields[key] = value
        return fields

    @staticmethod
    def _field_match_score(fields1, fields2):
        """计算两个结构化字段字典的匹配得分 (0~1)"""
        if not fields1 or not fields2:
            return 0.0
        weights = {
            '类别': 0.25, '颜色': 0.20, '品牌/标识': 0.20,
            '材质': 0.15, '特征': 0.10, '尺寸': 0.05, '成色': 0.05,
        }
        total_weight = 0.0
        score = 0.0
        for key, weight in weights.items():
            v1 = fields1.get(key, '')
            v2 = fields2.get(key, '')
            total_weight += weight
            if v1 and v2:
                sim = Both_find_and_lost._text_similarity(v1, v2)
                score += sim * weight
        # 归一化
        return score / total_weight if total_weight > 0 else 0.0

    @staticmethod
    def compare_descriptions_ai(desc1, desc2):
        """AI 语义匹配占位方法 —— 通过 AITool 比较两条描述，返回 0~1 的相似度分数。

        当前返回 0.0；待 AITool 实现文本语义比较后替换。
        """
        try:
            from src.tools.ai_tool import AITool
            # TODO: 调用 AITool 的语义比较能力
            # result = AITool.compare_descriptions(desc1, desc2)
            # return result.get("similarity", 0.0)
            return 0.0
        except ImportError:
            return 0.0

    @staticmethod
    def _calculate_match_score(source_desc, target_desc):
        """综合计算两条描述的匹配得分 (0~1)

        结合结构化字段匹配和全文 bigram 相似度。
        """
        # 结构化字段匹配
        src_fields = Both_find_and_lost._parse_structured_desc(source_desc)
        tgt_fields = Both_find_and_lost._parse_structured_desc(target_desc)
        field_score = Both_find_and_lost._field_match_score(src_fields, tgt_fields)

        # 全文 bigram 相似度
        text_score = Both_find_and_lost._text_similarity(source_desc, target_desc)

        # 如果两边都是结构化描述，偏重字段匹配；否则偏重文本相似度
        if src_fields and tgt_fields:
            score = field_score * 0.7 + text_score * 0.3
        else:
            score = field_score * 0.3 + text_score * 0.7

        # AI 匹配覆盖（如果启用）
        if Both_find_and_lost.USE_AI_MATCHING:
            ai_score = Both_find_and_lost.compare_descriptions_ai(source_desc, target_desc)
            if ai_score > 0:
                score = ai_score

        return score

    # --- 匹配主流程 ---

    def try_match_found_lost(self, found_id):
        """当发现者发布新 found_item 后调用，在 lost_item 库中查找可能匹配的失物。

        返回: [{lost_id, owner_uid, owner_name, last_seen_time, last_seen_location,
                description, campus, score, match_reason}, ...]
        """
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                # 查询新发布的 found_item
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
                found_id_val, finder_uid, found_time, found_location, found_desc, campus = found_row

                # 查找同校区、状态为 searching 的 lost_item
                cur.execute(
                    "SELECT li.lost_id, li.owner_uid, li.last_seen_time, li.last_seen_location, "
                    "li.description, u.username, u.campus "
                    "FROM lost_item li "
                    "JOIN user u ON li.owner_uid = u.uid "
                    "WHERE li.status = 'searching' AND u.campus = %s AND li.owner_uid != %s "
                    "AND li.last_seen_time <= %s "
                    "ORDER BY li.create_time DESC "
                    "LIMIT 100",
                    (campus, finder_uid, found_time or '1970-01-01')
                )
                candidates = cur.fetchall()

                matches = []
                for row in candidates:
                    lost_id_val, owner_uid, last_time, last_loc, lost_desc, owner_name, lost_campus = row
                    score = self._calculate_match_score(found_desc, lost_desc)

                    if score >= self.SIMILARITY_THRESHOLD:
                        # 构建匹配理由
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
                    print(f"found_id={found_id} 匹配到 {len(result)} 个 lost_item: "
                          f"{[m['lost_id'] for m in result]}")
                return result
        except Exception as e:
            print(f"try_match_found_lost 失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def try_match_lost_found(self, lost_id):
        """当失主发布新 lost_item 后调用，在 found_item 库中查找可能匹配的招领物品。

        返回: [{found_id, finder_uid, finder_name, found_time, found_location,
                description, campus, score, match_reason}, ...]
        """
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                # 查询新发布的 lost_item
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
                lost_id_val, owner_uid, last_time, last_loc, lost_desc, campus = lost_row

                # 查找同校区、状态为 pending、时间在 last_seen_time 之后的 found_item
                cur.execute(
                    "SELECT fi.found_id, fi.finder_uid, fi.found_time, fi.found_location, "
                    "fi.description, u.username, u.campus "
                    "FROM found_item fi "
                    "JOIN user u ON fi.finder_uid = u.uid "
                    "WHERE fi.status = 'pending' AND u.campus = %s AND fi.finder_uid != %s "
                    "AND fi.found_time >= %s "
                    "ORDER BY fi.create_time DESC "
                    "LIMIT 100",
                    (campus, owner_uid, last_time or '1970-01-01')
                )
                candidates = cur.fetchall()

                matches = []
                for row in candidates:
                    fid, finder_uid, found_time, found_location, found_desc, finder_name, f_campus = row
                    score = self._calculate_match_score(lost_desc, found_desc)

                    if score >= self.SIMILARITY_THRESHOLD:
                        reason = self._build_match_reason(lost_desc, found_desc, score)
                        matches.append({
                            "found_id": fid,
                            "finder_uid": finder_uid,
                            "finder_name": finder_name,
                            "found_time": str(found_time) if found_time else None,
                            "found_location": found_location,
                            "description": found_desc,
                            "campus": f_campus,
                            "score": round(score, 4),
                            "match_reason": reason,
                        })

                matches.sort(key=lambda x: x["score"], reverse=True)
                result = matches[:self.MAX_MATCHES]
                if result:
                    print(f"lost_id={lost_id} 匹配到 {len(result)} 个 found_item: "
                          f"{[m['found_id'] for m in result]}")
                return result
        except Exception as e:
            print(f"try_match_lost_found 失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    @staticmethod
    def _build_match_reason(desc1, desc2, score):
        """根据描述中的共同关键词构建可读的匹配理由"""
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
        elif score >= 0.3:
            level = "较相似"
        elif score >= 0.12:
            level = "可能匹配"
        else:
            level = "低匹配"

        detail = "、".join(matched[:3]) if matched else "描述有交集"
        return f"{level}（{detail}）"

    # ==================== 旧接口兼容 ====================

    def claim_found_item(self, found_id, owner_uid):
        """
        [已弃用] 直接认领（绕过认领请求机制）。
        保留以兼容旧蓝图调用，新代码请走 create_claim_request → confirm_claim_request 流程。
        """
        import warnings
        warnings.warn(
            "claim_found_item is deprecated. Use create_claim_request + confirm_claim_request instead.",
            DeprecationWarning, stacklevel=2
        )
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT finder_uid, status FROM found_item WHERE found_id = %s",
                    (found_id,)
                )
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"失物记录 {found_id} 不存在")
                finder_uid, status = row
                if status != 'pending':
                    raise ValueError(f"该物品状态为 '{status}'，无法认领")

                cur.execute(
                    "UPDATE found_item SET status = 'claimed' WHERE found_id = %s",
                    (found_id,)
                )
                self._change_user_stat(finder_uid, "handover_success_count", 1, conn)
                self._change_user_stat(finder_uid, "credit_score", 30, conn)
                conn.commit()
                print(f"失物 {found_id} 已标记为认领（直接认领），归还人 uid={finder_uid}")
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"认领操作失败: {e}")
            raise
        finally:
            if conn:
                conn.close()
