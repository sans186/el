from .main import MySQL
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

