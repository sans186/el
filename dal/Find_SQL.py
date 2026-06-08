from datetime import datetime, timedelta
from . import MySQL
from utils.user_tool import User_tool


# 确保 found_item 表有经纬度列（兼容旧表），只执行一次
_columns_ensured = False


class Find_SQL(MySQL):
    """处理发现者业务"""
    def __init__(self):
        super().__init__()
        global _columns_ensured
        if not _columns_ensured:
            try:
                with self.txn() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "ALTER TABLE found_item "
                            "ADD COLUMN IF NOT EXISTS latitude DECIMAL(10, 7) DEFAULT NULL, "
                            "ADD COLUMN IF NOT EXISTS longitude DECIMAL(10, 7) DEFAULT NULL"
                        )
                _columns_ensured = True
                print("[Find_SQL] 经纬度列已就绪")
            except Exception as e:
                print(f"[Find_SQL] 经纬度列添加失败（可能已存在或无权限）: {e}")
                _columns_ensured = True  # 不再重试
    # ==========find表==============
    """
    found_id INT AUTO_INCREMENT PRIMARY KEY,
    finder_uid INT NOT NULL COMMENT '发现者uid',
    found_time DATETIME NOT NULL COMMENT '发现时间',
    found_location VARCHAR(255) NOT NULL COMMENT '发现地点',
    description TEXT NOT NULL COMMENT '物品描述',
    status VARCHAR(50) NOT NULL DEFAULT 'pending' COMMENT '状态: pending(待认领), claimed(已认领), expired(已过期)',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (finder_uid) REFERENCES user(uid) ON DELETE CASCADE
    """
    def report_found_item(self, finder_uid, found_time, location, description, found_id=None,
                          station_id=None, handover_action='keep_in_place',
                          latitude=None, longitude=None):
        """
        捡到失物上报，支持图片，同时增加 finder 的 found_reported_count。
        found_id 可选，传入时使用该值作为记录 ID（与文件系统目录 ID 保持一致）。
        station_id 可选，物品送往的站点ID。
        handover_action: 'keep_in_place'（留在原地）或 'take_to_station'（送去站点）。
        latitude / longitude: GPS 坐标，可选。
        """
        station_status = 'pending_review' if handover_action == 'take_to_station' and station_id else None
        with self.txn() as conn:
            with conn.cursor() as cur:
                # 防御：确保 user 记录存在（对齐 Lost_SQL.report_lost_item 的懒初始化逻辑）
                cur.execute("SELECT uid FROM user WHERE uid = %s", (finder_uid,))
                if not cur.fetchone():
                    cur.execute(
                        "INSERT INTO user(uid, username, age, gender, campus) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        (finder_uid, "用户名", 0, "未设置", 0)
                    )
                    print(f"[Find_SQL] 懒初始化用户 {finder_uid} 的 user 记录")

                if found_id is not None:
                    cur.execute(
                        "INSERT INTO found_item (found_id, finder_uid, found_time, found_location, "
                        "description, station_id, handover_action, station_status, "
                        "latitude, longitude) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                        (found_id, finder_uid, found_time, location, description,
                         station_id, handover_action, station_status,
                         latitude, longitude)
                    )
                else:
                    cur.execute(
                        "INSERT INTO found_item (finder_uid, found_time, found_location, "
                        "description, station_id, handover_action, station_status, "
                        "latitude, longitude) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                        (finder_uid, found_time, location, description,
                         station_id, handover_action, station_status,
                         latitude, longitude)
                    )
                    found_id = cur.lastrowid
                    # API 网关模式下 lastrowid 可能为 0，回退到 SELECT 查询
                    if not found_id:
                        cur.execute(
                            "SELECT found_id FROM found_item "
                            "WHERE finder_uid = %s AND description = %s "
                            "ORDER BY create_time DESC LIMIT 1",
                            (finder_uid, description)
                        )
                        row = cur.fetchone()
                        if row:
                            found_id = row[0] if not hasattr(row, 'keys') else row['found_id']

                self._change_user_stat(finder_uid, "found_reported_count", 1, conn)
                self._change_user_stat(finder_uid, "credit_score", 10, conn)
                self._insert_credit_log(finder_uid, 10, "publish_found",
                                        "发布发现的失物", found_id, conn)
                print(f"失物招领 {found_id} 已登记，积分+10")
                return found_id

    def update_found_item(self, found_id, finder_uid, **fields):
        """更新拾物记录字段（found_time, found_location, description, status）"""
        allowed = {'found_time', 'found_location', 'description', 'status'}
        updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if not updates:
            return
        set_clause = ', '.join(f"{k} = %s" for k in updates)
        values = list(updates.values()) + [found_id, finder_uid]
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"UPDATE found_item SET {set_clause} WHERE found_id = %s AND finder_uid = %s",
                    values
                )
                if cur.rowcount == 0:
                    raise ValueError(f"拾物记录 {found_id} 不存在或无权操作")

    def delete_found_item(self, found_id, uid=None):
        """
        删除捡到物品记录：
        - 减少 finder 的 found_reported_count
        - 删除关联图片
        - 将未处理的认领请求标记为 cancelled
        若 uid 传入则校验所有权，不匹配会抛出 ValueError。
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT finder_uid FROM found_item WHERE found_id = %s",
                    (found_id,)
                )
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"失物记录 {found_id} 不存在")
                finder_uid = row[0]
                if uid is not None and finder_uid != uid:
                    raise ValueError(f"无权删除失物记录 {found_id}")

                # 将待处理的认领请求标记为 cancelled
                cur.execute(
                    "UPDATE claim_request SET status = 'cancelled' "
                    "WHERE found_id = %s AND status = 'pending'",
                    (found_id,)
                )

                user_tool = User_tool(finder_uid)
                user_tool.delete_find_images(found_id)

                cur.execute("DELETE FROM found_item WHERE found_id = %s", (found_id,))
                self._change_user_stat(finder_uid, "found_reported_count", -1, conn)
                print(f"失物记录 {found_id} 已删除")

    # -------------------- 查询方法 --------------------

    def get_user_found_items(self, uid):
        """获取用户上报的所有 found_item（我发现的失物）"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT fi.found_id, fi.found_time, fi.found_location, fi.description, "
                    "fi.status, fi.create_time, "
                    "COUNT(cr.request_id) AS claim_count "
                    "FROM found_item fi "
                    "LEFT JOIN claim_request cr ON fi.found_id = cr.found_id "
                    "WHERE fi.finder_uid = %s "
                    "GROUP BY fi.found_id "
                    "ORDER BY fi.create_time DESC",
                    (uid,)
                )
                return cur.fetchall()

    def get_found_library(self, status='pending', campus=None, limit=50, offset=0,
                          claim_status=None, hide_claimed_days=None):
        """获取发现者失物库（所有 found_item），可按状态/校区/认领状态筛选。

        Args:
            status: 物品处理状态筛选，None 表示不筛选
            campus: 校区筛选，None 表示不筛选
            claim_status: 认领状态筛选 — 'claimed' / 'unclaimed' / None（全部）
                         使用 LEFT JOIN claim_request 而非不存在的 claimed_by_uid 列
            hide_claimed_days: 隐藏已被认领超过N天的物品（None=不过滤）
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                conditions = []
                params = []
                if status is not None:
                    conditions.append("fi.status = %s")
                    params.append(status)
                if campus is not None:
                    conditions.append("u.campus = %s")
                    params.append(campus)
                if claim_status == 'claimed':
                    conditions.append("cr.owner_uid IS NOT NULL")
                elif claim_status == 'unclaimed':
                    conditions.append("cr.owner_uid IS NULL")
                if hide_claimed_days is not None:
                    conditions.append(
                        "NOT (fi.status = 'claimed' AND ucf.earliest_claim IS NOT NULL "
                        "AND ucf.earliest_claim < NOW() - INTERVAL %s DAY)"
                    )
                    params.append(hide_claimed_days)
                where = " AND ".join(conditions) if conditions else "1=1"
                cur.execute(
                    f"SELECT fi.found_id, fi.finder_uid, fi.found_time, fi.found_location, "
                    f"fi.description, fi.status, fi.create_time, u.username, u.campus, "
                    f"cr.owner_uid AS claimed_by_uid "
                    f"FROM found_item fi "
                    f"JOIN user u ON fi.finder_uid = u.uid "
                    f"LEFT JOIN claim_request cr ON fi.found_id = cr.found_id AND cr.status = 'confirmed' "
                    f"LEFT JOIN ("
                    f"  SELECT found_id, MIN(updated_at) AS earliest_claim "
                    f"  FROM user_claim_found "
                    f"  WHERE status = 'active' "
                    f"  GROUP BY found_id"
                    f") ucf ON fi.found_id = ucf.found_id "
                    f"WHERE {where} "
                    f"ORDER BY fi.create_time DESC "
                    f"LIMIT %s OFFSET %s",
                    params + [limit, offset]
                )
                return cur.fetchall()

    def search_found_items(self, keyword, status='pending', campus=None, limit=100, offset=0,
                           claim_status=None, hide_claimed_days=None):
        """按关键词搜索招领启事（发现物库），使用 LIKE 模糊匹配 location + description。

        Args:
            keyword: 搜索关键词
            status: 物品处理状态筛选，None 表示不筛选
            claim_status: 认领状态筛选 — 'claimed' / 'unclaimed' / None（全部）
            hide_claimed_days: 隐藏已被认领超过N天的物品（None=不过滤）
        """
        like = f"%{keyword}%"
        with self.txn() as conn:
            with conn.cursor() as cur:
                conditions = ["(fi.found_location LIKE %s OR fi.description LIKE %s)"]
                params = [like, like]
                if status is not None:
                    conditions.append("fi.status = %s")
                    params.append(status)
                if campus is not None:
                    conditions.append("u.campus = %s")
                    params.append(campus)
                if claim_status == 'claimed':
                    conditions.append("cr.owner_uid IS NOT NULL")
                elif claim_status == 'unclaimed':
                    conditions.append("cr.owner_uid IS NULL")
                if hide_claimed_days is not None:
                    conditions.append(
                        "NOT (fi.status = 'claimed' AND ucf.earliest_claim IS NOT NULL "
                        "AND ucf.earliest_claim < NOW() - INTERVAL %s DAY)"
                    )
                    params.append(hide_claimed_days)
                where = " AND ".join(conditions)
                cur.execute(
                    f"SELECT fi.found_id, fi.finder_uid, fi.found_time, fi.found_location, "
                    f"fi.description, fi.status, fi.create_time, u.username, u.campus, "
                    f"cr.owner_uid AS claimed_by_uid "
                    f"FROM found_item fi "
                    f"JOIN user u ON fi.finder_uid = u.uid "
                    f"LEFT JOIN claim_request cr ON fi.found_id = cr.found_id AND cr.status = 'confirmed' "
                    f"LEFT JOIN ("
                    f"  SELECT found_id, MIN(updated_at) AS earliest_claim "
                    f"  FROM user_claim_found "
                    f"  WHERE status = 'active' "
                    f"  GROUP BY found_id"
                    f") ucf ON fi.found_id = ucf.found_id "
                    f"WHERE {where} "
                    f"ORDER BY fi.create_time DESC "
                    f"LIMIT %s OFFSET %s",
                    params + [limit, offset]
                )
                return cur.fetchall()

    # -------------------- 过期处理 --------------------
    def expire_found_items(self, days=None):
        """将超时 pending 的 found_item 及关联 claim_request 标记为 expired。

        先 SELECT ... FOR UPDATE 锁定待处理行，防止与 confirm_claim_request 并发导致
        found_item.status='expired' 但 claim_request 刚被 confirm 为 'confirmed' 的不一致。
        """
        if days is None:
            try:
                from utils.config_loader import ConfigLoader
                days = ConfigLoader.get_int('found_item_expire_days', 7)
            except Exception:
                days = 7
        with self.txn() as conn:
            with conn.cursor() as cur:
                expiry_date = datetime.now() - timedelta(days=days)

                # 锁定所有待过期的 found_item 行
                cur.execute(
                    "SELECT found_id FROM found_item "
                    "WHERE status = 'pending' AND create_time <= %s "
                    "FOR UPDATE",
                    (expiry_date,)
                )
                expired_ids = [r[0] for r in cur.fetchall()]

                if not expired_ids:
                    return 0, 0

                cur.execute(
                    "UPDATE found_item SET status = 'expired' "
                    "WHERE status = 'pending' AND create_time <= %s",
                    (expiry_date,)
                )
                expired_items = cur.rowcount

                # 减扣 finder 的 found_reported_count
                if expired_ids:
                    cur.execute(
                        "SELECT finder_uid, COUNT(*) FROM found_item "
                        "WHERE found_id IN ({}) GROUP BY finder_uid".format(
                            ','.join(['%s'] * len(expired_ids))
                        ),
                        expired_ids
                    )
                    for finder_uid, cnt in cur.fetchall():
                        self._change_user_stat(finder_uid, "found_reported_count", -cnt, conn)

                cur.execute(
                    "UPDATE claim_request SET status = 'expired' "
                    "WHERE status = 'pending' "
                    "AND found_id IN ("
                    "  SELECT found_id FROM found_item WHERE status = 'expired'"
                    ")"
                )
                expired_requests = cur.rowcount

                if expired_items:
                    print(f"过期处理: {expired_items} 个 found_item 标记为 expired, "
                          f"{expired_requests} 个认领请求过期")
                return expired_items, expired_requests

    @staticmethod
    def is_expired(create_time, days=7):
        return datetime.now() - create_time > timedelta(days=days)

    def count_today_found_items(self, uid):
        """统计用户今日发布的 found_item 数量（用于每日限制检查）。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM found_item "
                    "WHERE finder_uid = %s AND DATE(create_time) = CURDATE()",
                    (uid,)
                )
                row = cur.fetchone()
                return row[0] if row else 0