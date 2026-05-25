from SQL.main import MySQL


class Feedback_SQL(MySQL):
    """用户反馈 —— 提交反馈/查看反馈历史"""

    def submit_feedback(self, uid: int, title: str, content: str, fb_type: str = "other") -> int:
        """提交用户反馈

        Args:
            uid: 用户uid
            title: 反馈标题
            content: 反馈内容
            fb_type: 反馈类型 (bug/suggestion/complaint/other)

        Returns:
            int: 新反馈的 feedback_id
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO feedback (uid, title, content, type, status) VALUES (%s, %s, %s, %s, 'pending')",
                    (uid, title, content, fb_type),
                )
                return cur.lastrowid

    def get_user_feedbacks(self, uid: int, limit: int = 20, offset: int = 0):
        """获取某用户的所有反馈记录（按时间倒序）

        Returns:
            list[tuple]: (feedback_id, title, content, type, status, created_at, updated_at)
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT feedback_id, title, content, type, status, created_at, updated_at "
                    "FROM feedback WHERE uid = %s ORDER BY created_at DESC LIMIT %s OFFSET %s",
                    (uid, limit, offset),
                )
                return cur.fetchall()

    def get_feedback_detail(self, feedback_id: int) -> tuple | None:
        """获取单条反馈详情"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT f.feedback_id, f.uid, u.username, f.title, f.content, f.type, f.status, f.created_at, f.updated_at "
                    "FROM feedback f JOIN user u ON f.uid = u.uid WHERE f.feedback_id = %s",
                    (feedback_id,),
                )
                return cur.fetchone()
