from datetime import datetime, timedelta
from .main import MySQL
from src.tools.user_tool import User_tool


class Find_SQL(MySQL):
    """处理发现者业务"""
    def __init__(self):
        super().__init__()

    def report_found_item(self, finder_uid, found_time, location, description, images=None):
        """
        捡到失物上报，支持图片，同时增加 finder 的 found_reported_count。
        """
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO found_item (finder_uid, found_time, found_location, description) "
                    "VALUES (%s, %s, %s, %s)",
                    (finder_uid, found_time, location, description)
                )
                found_id = cur.lastrowid
                self._change_user_stat(finder_uid, "found_reported_count", 1, conn)

                user_tool = User_tool(finder_uid)
                if images:
                    user_tool.insert_found_images(found_id, images)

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

    # -------------------- 过期处理 --------------------
    def expire_found_items(self, days=7):
        """将超时 pending 的 found_item 及关联 claim_request 标记为 expired。"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                expiry_date = datetime.now() - timedelta(days=days)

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
