from datetime import datetime, timedelta
from .main import MySQL
from src.tools.user_tool import User_tool


class Find_SQL(MySQL):
    """处理发现者业务"""
    def __init__(self):
        super().__init__()

    def report_found_item(self, finder_uid, found_time, location, description, found_id=None):
        """
        捡到失物上报，支持图片，同时增加 finder 的 found_reported_count。
        found_id 可选，传入时使用该值作为记录 ID（与文件系统目录 ID 保持一致）。
        """
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                # 校验 finder_uid 在 user 表中存在，避免 FK 约束失败
                cur.execute("SELECT uid FROM user WHERE uid = %s", (finder_uid,))
                if not cur.fetchone():
                    raise ValueError(f"用户 {finder_uid} 不存在")

                if found_id is not None:
                    cur.execute(
                        "INSERT INTO found_item (found_id, finder_uid, found_time, found_location, description) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        (found_id, finder_uid, found_time, location, description)
                    )
                else:
                    cur.execute(
                        "INSERT INTO found_item (finder_uid, found_time, found_location, description) "
                        "VALUES (%s, %s, %s, %s)",
                        (finder_uid, found_time, location, description)
                    )
                    found_id = cur.lastrowid
                self._change_user_stat(finder_uid, "found_reported_count", 1, conn)

                conn.commit()
                print(f"失物招领 {found_id} 已登记")
                return found_id
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"捡到物品登记失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def delete_found_item(self, found_id):
        """
        删除捡到物品记录：
        - 减少 finder 的 found_reported_count
        - 删除关联图片
        - 将未处理的认领请求标记为 cancelled
        """
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT finder_uid FROM found_item WHERE found_id = %s",
                    (found_id,)
                )
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"失物记录 {found_id} 不存在")
                finder_uid = row[0]

                # 将待处理的认领请求标记为 cancelled，避免悬挂引用
                cur.execute(
                    "UPDATE claim_request SET status = 'cancelled' "
                    "WHERE found_id = %s AND status = 'pending'",
                    (found_id,)
                )

                user_tool = User_tool(finder_uid)
                user_tool.delete_found_images(found_id)

                cur.execute("DELETE FROM found_item WHERE found_id = %s", (found_id,))

                self._change_user_stat(finder_uid, "found_reported_count", -1, conn)

                conn.commit()
                print(f"失物记录 {found_id} 已删除")
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"删除失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    # -------------------- 查询方法 --------------------

    def get_user_found_items(self, uid):
        """获取用户上报的所有 found_item（我发现的失物）"""
        conn = None
        try:
            conn = self.connect()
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
        except Exception as e:
            print(f"查询用户 found_item 失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def get_found_library(self, status='pending', campus=None, limit=50, offset=0):
        """获取发现者失物库（所有 found_item），可按状态/校区筛选"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                conditions = ["fi.status = %s"]
                params = [status]
                if campus is not None:
                    conditions.append("u.campus = %s")
                    params.append(campus)
                where = " AND ".join(conditions)
                cur.execute(
                    f"SELECT fi.found_id, fi.finder_uid, fi.found_time, fi.found_location, "
                    f"fi.description, fi.status, fi.create_time, u.username, u.campus "
                    f"FROM found_item fi "
                    f"JOIN user u ON fi.finder_uid = u.uid "
                    f"WHERE {where} "
                    f"ORDER BY fi.create_time DESC "
                    f"LIMIT %s OFFSET %s",
                    params + [limit, offset]
                )
                return cur.fetchall()
        except Exception as e:
            print(f"查询 found_item 库失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    # -------------------- 过期处理 --------------------
    def expire_found_items(self, days=7):
        """将超时 pending 的 found_item 及关联 claim_request 标记为 expired。

        先 SELECT ... FOR UPDATE 锁定待处理行，防止与 confirm_claim_request 并发导致
        found_item.status='expired' 但 claim_request 刚被 confirm 为 'confirmed' 的不一致。
        """
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                expiry_date = datetime.now() - timedelta(days=days)

                # 锁定所有待过期的 found_item 行，串行化并发操作
                cur.execute(
                    "SELECT found_id FROM found_item "
                    "WHERE status = 'pending' AND create_time <= %s "
                    "FOR UPDATE",
                    (expiry_date,)
                )
                expired_ids = [r[0] for r in cur.fetchall()]

                if not expired_ids:
                    conn.commit()
                    return 0, 0

                cur.execute(
                    "UPDATE found_item SET status = 'expired' "
                    "WHERE status = 'pending' AND create_time <= %s",
                    (expiry_date,)
                )
                expired_items = cur.rowcount

                cur.execute(
                    "UPDATE claim_request SET status = 'expired' "
                    "WHERE status = 'pending' "
                    "AND found_id IN ("
                    "  SELECT found_id FROM found_item WHERE status = 'expired'"
                    ")"
                )
                expired_requests = cur.rowcount

                conn.commit()
                if expired_items:
                    print(f"过期处理: {expired_items} 个 found_item, "
                          f"{expired_requests} 个认领请求 标记为 expired")
                return expired_items, expired_requests
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"过期处理失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    @staticmethod
    def is_expired(create_time, days=7):
        return datetime.now() - create_time > timedelta(days=days)
