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

    # -------------------- 查询方法 --------------------

    def get_user_lost_items(self, uid):
        """获取用户发布的所有 lost_item（我遗失的物品）"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT li.lost_id, li.last_seen_time, li.last_seen_location, "
                    "li.description, li.status, li.create_time "
                    "FROM lost_item li "
                    "WHERE li.owner_uid = %s "
                    "ORDER BY li.create_time DESC",
                    (uid,)
                )
                return cur.fetchall()
        except Exception as e:
            print(f"查询用户 lost_item 失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def get_lost_library(self, status='searching', campus=None, limit=50, offset=0):
        """获取失主失物库（所有 lost_item），可按状态/校区筛选"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                conditions = ["li.status = %s"]
                params = [status]
                if campus is not None:
                    conditions.append("u.campus = %s")
                    params.append(campus)
                where = " AND ".join(conditions)
                cur.execute(
                    f"SELECT li.lost_id, li.owner_uid, li.last_seen_time, li.last_seen_location, "
                    f"li.description, li.status, li.create_time, u.username, u.campus "
                    f"FROM lost_item li "
                    f"JOIN user u ON li.owner_uid = u.uid "
                    f"WHERE {where} "
                    f"ORDER BY li.create_time DESC "
                    f"LIMIT %s OFFSET %s",
                    params + [limit, offset]
                )
                return cur.fetchall()
        except Exception as e:
            print(f"查询 lost_item 库失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    # -------------------- 单条查询 --------------------

    def get_lost_item_by_id(self, lost_id: int):
        """根据 ID 获取单条寻物启事详情（含发布者用户名）。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT li.lost_id, li.owner_uid, u.username, li.last_seen_time, "
                    "li.last_seen_location, li.description, li.status, li.create_time "
                    "FROM lost_item li "
                    "JOIN user u ON li.owner_uid = u.uid "
                    "WHERE li.lost_id = %s",
                    (lost_id,),
                )
                return cur.fetchone()

    # -------------------- 删除 --------------------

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
