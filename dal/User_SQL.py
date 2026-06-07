from . import MySQL
"""
处理用户业务
"""
class User_SQL(MySQL):
    def __init__(self):
        super().__init__()

    # -------------------- 用户资料 --------------------
    def find_user(self, uid):
        """获取用户完整资料"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM user WHERE uid = %s", (uid,))
                return cur.fetchone()
        except Exception as e:
            print(f"用户查找失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def find_user_public(self, uid):
        """获取用户公开资料（他人查看时使用，不含敏感统计字段）"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT uid, username, age, gender, campus, "
                    "credit_score, goods_on_sale_count, goods_sold_count, "
                    "handover_success_count "
                    "FROM user WHERE uid = %s", (uid,))
                return cur.fetchone()
        except Exception as e:
            print(f"查询用户公开资料失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    _ALLOWED_FIELDS = {
        "username": "username",
        "age": "age",
        "gender": "gender",
        "campus": "campus",
    }

    def update_user_info(self, uid, key, value):
        """
        更新用户基本字段：username, age, gender, campus
        （其他统计字段请使用专用方法）
        """
        col = self._ALLOWED_FIELDS.get(key)
        if col is None:
            raise ValueError(f"仅允许更新 {list(self._ALLOWED_FIELDS.keys())} 字段，收到: {key}")
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    f"UPDATE user SET `{col}` = %s WHERE uid = %s",
                    (value, uid)
                )
                conn.commit()
                print(f"用户 {uid} 的 {key} 已更新为 {value}")
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"用户资料更新失败: {e}")
            raise
        finally:
            if conn:
                conn.close()
    def get_user_campus(self, uid):
        """获取用户所在校区。"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT campus FROM user WHERE uid = %s", (uid,))
                    row = cur.fetchone()
                    if row:
                        return row[0] if not hasattr(row, 'keys') else row['campus']
        except Exception as e:
            print(f"[User_SQL] get_user_campus 失败: {e}")
        return None

    # -------------------- 匹配通知时间 --------------------

    def get_last_match_view_time(self, uid):
        """获取用户最后一次查看匹配页面的时间。

        如果 last_match_view_time 字段不存在（尚未执行 DDL），
        安全降级返回 None，让所有匹配都视为"新匹配"。
        """
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT last_match_view_time FROM user WHERE uid = %s",
                        (uid,)
                    )
                    row = cur.fetchone()
                    if row:
                        return row[0] if not hasattr(row, 'keys') else row['last_match_view_time']
                    return None
        except Exception as e:
            print(f"[User_SQL] get_last_match_view_time 失败（可能字段未创建）: {e}")
            return None

    def update_last_match_view_time(self, uid):
        """更新用户最后一次查看匹配页面的时间为 NOW()。

        如果 last_match_view_time 字段不存在（尚未执行 DDL），
        安全跳过并打印提示。
        """
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE user SET last_match_view_time = NOW() WHERE uid = %s",
                        (uid,)
                    )
                    print(f"用户 {uid} 的 last_match_view_time 已更新")
        except Exception as e:
            print(f"[User_SQL] update_last_match_view_time 失败（可能字段未创建）: {e}")

    def has_new_found_items_since(self, uid, since_time):
        """检查自 since_time 以来同校区是否有其他用户发布的新 found_item（潜在匹配源）。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT campus FROM user WHERE uid = %s", (uid,))
                row = cur.fetchone()
                if not row:
                    return False
                campus = row[0] if not hasattr(row, 'keys') else row['campus']

                if since_time:
                    cur.execute(
                        "SELECT 1 FROM found_item fi "
                        "JOIN user u ON fi.finder_uid = u.uid "
                        "WHERE u.campus = %s AND fi.finder_uid != %s "
                        "AND fi.status = 'pending' AND fi.create_time > %s "
                        "LIMIT 1",
                        (campus, uid, since_time)
                    )
                else:
                    cur.execute(
                        "SELECT 1 FROM found_item fi "
                        "JOIN user u ON fi.finder_uid = u.uid "
                        "WHERE u.campus = %s AND fi.finder_uid != %s "
                        "AND fi.status = 'pending' "
                        "LIMIT 1",
                        (campus, uid)
                    )
                return cur.fetchone() is not None

    def has_new_lost_items_for_matching(self, uid, since_time):
        """检查用户是否有新的寻物启事（since_time 之后发布）且同校区存在可匹配的 found_item。

        用于铃铛红点：当用户发布了新 lost_item 且同校区有 pending found_item 时，
        可能产生新的匹配，需要提醒用户查看。
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT campus FROM user WHERE uid = %s", (uid,))
                row = cur.fetchone()
                if not row:
                    return False
                campus = row[0] if not hasattr(row, 'keys') else row['campus']

                if since_time:
                    # 检查：(用户的 new lost_item) AND (同校区有其他用户的 found_item)
                    cur.execute(
                        "SELECT 1 FROM lost_item li "
                        "JOIN user u ON li.owner_uid = u.uid "
                        "WHERE li.owner_uid = %s AND li.status = 'searching' "
                        "AND li.create_time > %s "
                        "AND EXISTS ("
                        "  SELECT 1 FROM found_item fi "
                        "  JOIN user fu ON fi.finder_uid = fu.uid "
                        "  WHERE fu.campus = %s AND fi.finder_uid != %s "
                        "  AND fi.status = 'pending'"
                        ") "
                        "LIMIT 1",
                        (uid, since_time, campus, uid)
                    )
                else:
                    # last_match_view_time IS NULL → 所有 lost_item 都是"新"的
                    cur.execute(
                        "SELECT 1 FROM lost_item li "
                        "WHERE li.owner_uid = %s AND li.status = 'searching' "
                        "AND EXISTS ("
                        "  SELECT 1 FROM found_item fi "
                        "  JOIN user fu ON fi.finder_uid = fu.uid "
                        "  WHERE fu.campus = %s AND fi.finder_uid != %s "
                        "  AND fi.status = 'pending'"
                        ") "
                        "LIMIT 1",
                        (uid, campus, uid)
                    )
                return cur.fetchone() is not None

