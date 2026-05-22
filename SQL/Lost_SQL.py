from .main import MySQL
from src.tools.user_tool import User_tool


class Lost_SQL(MySQL):
    """处理遗失者业务"""
    def __init__(self):
        super().__init__()

    # -------------------- 发布失物 --------------------
    def report_lost_item(self, owner_uid, last_seen_time, location, description, images):
        """发布寻物启事，同时增加 owner 的 lost_posted_count"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO lost_item (owner_uid, last_seen_time, last_seen_location, description) "
                    "VALUES (%s, %s, %s, %s)",
                    (owner_uid, last_seen_time, location, description)
                )
                lost_id = cur.lastrowid
                self._change_user_stat(owner_uid, "lost_posted_count", 1, conn)

                user_tool = User_tool(owner_uid)
                if images:
                    user_tool.insert_lost_images(lost_id, images)

                conn.commit()
                print(f"寻物启事 {lost_id} 已发布")
                return lost_id
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"寻物启事发布失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def delete_lost_item(self, lost_id):
        """删除失物招领，同时减少 owner 的 lost_posted_count 并删除关联图片"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT owner_uid FROM lost_item WHERE lost_id = %s",
                    (lost_id,)
                )
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"寻物启事 {lost_id} 不存在")
                owner_uid = row[0]

                user_tool = User_tool(owner_uid)
                user_tool.delete_lost_images(lost_id)

                cur.execute("DELETE FROM lost_item WHERE lost_id = %s", (lost_id,))

                self._change_user_stat(owner_uid, "lost_posted_count", -1, conn)

                conn.commit()
                print(f"寻物启事 {lost_id} 已删除")
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"删除失败: {e}")
            raise
        finally:
            if conn:
                conn.close()
