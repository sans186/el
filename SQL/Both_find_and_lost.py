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
                # 获取请求信息
                cur.execute(
                    "SELECT request_id, owner_uid, found_id, lost_id, status "
                    "FROM claim_request WHERE request_id = %s",
                    (request_id,)
                )
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"认领请求 {request_id} 不存在")
                req_owner_uid, found_id, lost_id, req_status = row[1:]

                if req_status != 'pending':
                    raise ValueError(f"该请求状态为 '{req_status}'，无法确认")

                # 验证 found_item 归属
                cur.execute(
                    "SELECT finder_uid, status FROM found_item WHERE found_id = %s",
                    (found_id,)
                )
                found_row = cur.fetchone()
                if not found_row:
                    raise ValueError(f"失物记录 {found_id} 不存在")
                actual_finder, found_status = found_row
                if actual_finder != finder_uid:
                    raise ValueError("只有物品发现者才能确认认领请求")
                if found_status != 'pending':
                    raise ValueError(f"该物品状态为 '{found_status}'，无法认领")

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
        发现者拒绝某个认领请求。
        """
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT cr.owner_uid, cr.found_id, cr.status, fi.finder_uid "
                    "FROM claim_request cr "
                    "JOIN found_item fi ON cr.found_id = fi.found_id "
                    "WHERE cr.request_id = %s",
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

    # ==================== 自动匹配（预留接口） ====================

    def try_match_lost_found(self, lost_id):
        """
        【预留接口】当失主发布新 lost_item 后调用，尝试匹配已有的 found_item。

        将来实现思路：
        1. 查询 lost_item 的 last_seen_time、last_seen_location、description。
        2. 在 found_item 中查找状态为 'pending' 且满足以下相似条件者：
           - found_time 在 last_seen_time 之后（合理窗口内）
           - found_location 与 last_seen_location 在同一校区或相近区域
           - description 通过关键词/文本相似度匹配（TF-IDF / embedding）
        3. 对匹配度高于阈值的 found_item，自动执行：
           - 通知失主："可能有你的物品，点击查看并发起认领"
           - 通知发现者："有人可能丢了这件物品"
        4. 若匹配度极高（同一物品几乎可以确定），可选自动创建 claim_request。

        参数:
            lost_id: 新发布的 lost_item ID
        返回:
            暂无（返回空列表，供将来返回匹配结果）
        """
        # TODO: 实现匹配算法
        # conn = self.connect()
        # try:
        #     with conn.cursor() as cur:
        #         cur.execute("SELECT * FROM lost_item WHERE lost_id = %s", (lost_id,))
        #         lost = cur.fetchone()
        #         if not lost:
        #             return []
        #         # 匹配逻辑...
        # finally:
        #     if conn:
        #         conn.close()
        print(f"[预留] try_match_lost_found({lost_id}) 暂未实现匹配算法")
        return []

    def try_match_found_lost(self, found_id):
        """
        【预留接口】当发现者发布新 found_item 后调用，尝试匹配已有的 lost_item。

        将来实现思路：
        1. 查询 found_item 的 found_time、found_location、description。
        2. 在 lost_item 中查找状态为 'searching' 且满足条件者：
           - last_seen_time 在 found_time 之前（合理窗口内）
           - last_seen_location 与 found_location 相近
           - description 文本相似度高
        3. 对匹配上的 lost_item：
           - 通知失主："有捡到物品可能属于你，去看看吧"
           - 通知发现者："物品可能是某人丢失的，建议关注相关寻物启事"

        参数:
            found_id: 新发布的 found_item ID
        返回:
            暂无（返回空列表，供将来返回匹配结果）
        """
        # TODO: 实现匹配算法
        print(f"[预留] try_match_found_lost({found_id}) 暂未实现匹配算法")
        return []

    # ==================== 旧接口兼容 ====================

    def claim_found_item(self, found_id, owner_uid):
        """
        [已弃用] 直接认领（绕过认领请求机制）。
        保留以兼容旧蓝图调用，新代码请走 create_claim_request → confirm_claim_request 流程。
        """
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
