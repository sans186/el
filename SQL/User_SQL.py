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

    def update_user_info(self, uid, key, value):
        """
        更新用户基本字段：username, age, gender, campus
        （其他统计字段请使用专用方法）
        """
        allowed_fields = ["username", "age", "gender", "campus"]
        if key not in allowed_fields:
            raise ValueError(f"仅允许更新 {allowed_fields} 字段")
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(f"UPDATE user SET {key} = %s WHERE uid = %s", (value, uid))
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

