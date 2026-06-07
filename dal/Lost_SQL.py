from . import MySQL
from utils.user_tool import User_tool


class Lost_SQL(MySQL):
    """处理遗失者业务"""
    def __init__(self):
        super().__init__()

    def report_lost_item(self, owner_uid, last_seen_time, location, description, images):
        """发布寻物启事，同时增加 owner 的 lost_posted_count"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                # 防御：确保 user 记录存在（与 Find_SQL.report_found_item 对齐）
                cur.execute("SELECT uid FROM user WHERE uid = %s", (owner_uid,))
                if not cur.fetchone():
                    # 懒初始化：account 存在但 user 记录缺失时自动补建
                    cur.execute(
                        "INSERT INTO user(uid, username, age, gender, campus) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        (owner_uid, "用户名", 0, "未设置", 0)
                    )
                    print(f"[Lost_SQL] 懒初始化用户 {owner_uid} 的 user 记录")
                cur.execute(
                    "INSERT INTO lost_item (owner_uid, last_seen_time, last_seen_location, description, status) "
                    "VALUES (%s, %s, %s, %s, 'searching')",
                    (owner_uid, last_seen_time, location, description)
                )
                lost_id = cur.lastrowid
                # API 网关模式下 lastrowid 可能为 0，回退到 SELECT 查询
                if not lost_id:
                    cur.execute(
                        "SELECT lost_id FROM lost_item "
                        "WHERE owner_uid = %s AND description = %s "
                        "ORDER BY create_time DESC LIMIT 1",
                        (owner_uid, description)
                    )
                    row = cur.fetchone()
                    if row:
                        lost_id = row[0] if not hasattr(row, 'keys') else row['lost_id']

                self._change_user_stat(owner_uid, "lost_posted_count", 1, conn)

                user_tool = User_tool(owner_uid)
                if images:
                    user_tool.insert_lost_images(lost_id, images)

                print(f"寻物启事 {lost_id} 已发布")
                return lost_id

    def get_user_lost_items(self, uid):
        """获取用户发布的所有 lost_item（我遗失的物品）"""
        with self.txn() as conn:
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

    def get_lost_library(self, status='searching', campus=None, limit=50, offset=0):
        """获取失主失物库（所有 lost_item），可按状态/校区筛选。
        status=None 表示不按状态筛选（全部状态）。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                conditions = []
                params = []
                if status is not None:
                    conditions.append("li.status = %s")
                    params.append(status)
                if campus is not None:
                    conditions.append("u.campus = %s")
                    params.append(campus)
                where = " AND ".join(conditions) if conditions else "1=1"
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

    def search_lost_items(self, keyword, status='searching', campus=None, limit=100, offset=0):
        """按关键词搜索寻物启事（失物库），使用 LIKE 模糊匹配 location + description。
        status=None 表示不按状态筛选（全部状态）。"""
        like = f"%{keyword}%"
        with self.txn() as conn:
            with conn.cursor() as cur:
                conditions = ["(li.last_seen_location LIKE %s OR li.description LIKE %s)"]
                params = [like, like]
                if status is not None:
                    conditions.append("li.status = %s")
                    params.append(status)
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

    def update_lost_item(self, lost_id, owner_uid, **fields):
        """更新寻物启事字段（last_seen_time, last_seen_location, description, status）"""
        allowed = {'last_seen_time', 'last_seen_location', 'description', 'status'}
        updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if not updates:
            return
        set_clause = ', '.join(f"{k} = %s" for k in updates)
        values = list(updates.values()) + [lost_id, owner_uid]
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"UPDATE lost_item SET {set_clause} WHERE lost_id = %s AND owner_uid = %s",
                    values
                )
                if cur.rowcount == 0:
                    raise ValueError(f"寻物启事 {lost_id} 不存在或无权操作")

    def delete_lost_item(self, lost_id, uid=None):
        """删除失物招领，同时减少 owner 的 lost_posted_count 并删除关联图片。
        若 uid 传入则校验所有权，不匹配会抛出 ValueError。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT owner_uid FROM lost_item WHERE lost_id = %s",
                    (lost_id,)
                )
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"寻物启事 {lost_id} 不存在")
                owner_uid = row[0]
                if uid is not None and owner_uid != uid:
                    raise ValueError(f"无权删除寻物启事 {lost_id}")

                user_tool = User_tool(owner_uid)
                user_tool.delete_lost_images(lost_id)

                cur.execute("DELETE FROM lost_item WHERE lost_id = %s", (lost_id,))
                self._change_user_stat(owner_uid, "lost_posted_count", -1, conn)

                print(f"寻物启事 {lost_id} 已删除")