from .main import MySQL


class Feedback_SQL(MySQL):
    """用户反馈 —— 提交反馈/查看反馈历史"""

    def submit_feedback(self, uid: int, title: str, content: str, fb_type: str = "other") -> int:
        """提交用户反馈"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO feedback (uid, title, content, type, status) "
                    "VALUES (%s, %s, %s, %s, 'pending')",
                    (uid, title, content, fb_type),
                )
                feedback_id = cur.lastrowid
                conn.commit()
                return feedback_id
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"提交反馈失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def get_user_feedbacks(self, uid: int, limit: int = 20, offset: int = 0):
        """获取某用户的所有反馈记录（按时间倒序）"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT feedback_id, title, content, type, status, created_at, updated_at "
                    "FROM feedback WHERE uid = %s ORDER BY created_at DESC LIMIT %s OFFSET %s",
                    (uid, limit, offset),
                )
                return cur.fetchall()
        except Exception as e:
            print(f"查询用户反馈失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def get_feedback_detail(self, feedback_id: int):
        """获取单条反馈详情"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT f.feedback_id, f.uid, u.username, f.title, f.content, "
                    "f.type, f.status, f.created_at, f.updated_at "
                    "FROM feedback f JOIN user u ON f.uid = u.uid WHERE f.feedback_id = %s",
                    (feedback_id,),
                )
                return cur.fetchone()
        except Exception as e:
            print(f"查询反馈详情失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    # ------------------------------------------------------------------
    # 回复
    # ------------------------------------------------------------------

    def get_feedback_replies(self, feedback_id: int):
        """获取某条反馈的所有回复（含回复者用户名），按时间升序。"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT r.reply_id, r.feedback_id, r.uid, u.username, "
                    "       r.content, r.is_staff, r.created_at "
                    "FROM feedback_replies r "
                    "JOIN user u ON r.uid = u.uid "
                    "WHERE r.feedback_id = %s "
                    "ORDER BY r.created_at ASC",
                    (feedback_id,),
                )
                return cur.fetchall()
        except Exception as e:
            print(f"查询反馈回复失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def add_feedback_reply(self, feedback_id: int, uid: int, content: str, is_staff: bool = False) -> int:
        """添加一条反馈回复，返回 reply_id。"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO feedback_replies (feedback_id, uid, content, is_staff) "
                    "VALUES (%s, %s, %s, %s)",
                    (feedback_id, uid, content, is_staff),
                )
                reply_id = cur.lastrowid
                conn.commit()
                return reply_id
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"添加反馈回复失败: {e}")
            raise
        finally:
            if conn:
                conn.close()
