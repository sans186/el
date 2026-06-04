"""
Chat_SQL.py — 用户聊天数据库操作层

依赖 DDL（请在数据库中手动执行）:

    CREATE TABLE IF NOT EXISTS conversations (
        id INT AUTO_INCREMENT PRIMARY KEY,
        item_id INT NOT NULL COMMENT '关联的失物/发现物ID',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS conversation_participants (
        id INT AUTO_INCREMENT PRIMARY KEY,
        conversation_id INT NOT NULL,
        uid INT NOT NULL,
        UNIQUE KEY uk_conv_uid (conversation_id, uid)
    );

    CREATE TABLE IF NOT EXISTS messages (
        id INT AUTO_INCREMENT PRIMARY KEY,
        conversation_id INT NOT NULL,
        sender_uid INT NOT NULL,
        content TEXT NOT NULL,
        is_read BOOLEAN DEFAULT FALSE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
"""

from .main import MySQL


class Chat_SQL(MySQL):
    """聊天会话与消息管理"""

    # ------------------------------------------------------------------
    # 会话
    # ------------------------------------------------------------------

    def get_or_create_conversation(self, item_id: int, user1_uid: int, user2_uid: int) -> int:
        """查找两用户关于某物品的已有会话，不存在则创建。返回 conversation_id。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT c.id FROM conversations c "
                    "JOIN conversation_participants p1 ON c.id = p1.conversation_id AND p1.uid = %s "
                    "JOIN conversation_participants p2 ON c.id = p2.conversation_id AND p2.uid = %s "
                    "WHERE c.item_id = %s LIMIT 1",
                    (user1_uid, user2_uid, item_id),
                )
                row = cur.fetchone()
                if row:
                    return row[0]

                cur.execute(
                    "INSERT INTO conversations (item_id) VALUES (%s)",
                    (item_id,),
                )
                cur.execute("SELECT MAX(id) FROM conversations")
                conv_id = cur.fetchone()[0]

                cur.execute(
                    "INSERT INTO conversation_participants (conversation_id, uid) VALUES (%s, %s), (%s, %s)",
                    (conv_id, user1_uid, conv_id, user2_uid),
                )
                return conv_id

    def get_user_conversations(self, uid: int):
        """获取用户参与的所有会话列表（含最新消息预览和对方用户名）。

        使用 LEFT JOIN LATERAL (MySQL 8.0.14+) 替代相关子查询，
        避免每行执行两次独立子查询。
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT c.id, c.item_id, c.created_at, "
                    "       lm.content AS last_msg, lm.created_at AS last_msg_time, "
                    "       other_u.uid AS other_uid, other_u.username AS other_name "
                    "FROM conversations c "
                    "JOIN conversation_participants p ON c.id = p.conversation_id "
                    "JOIN conversation_participants other_p ON c.id = other_p.conversation_id AND other_p.uid != %s "
                    "JOIN user other_u ON other_p.uid = other_u.uid "
                    "LEFT JOIN LATERAL ("
                    "    SELECT content, created_at FROM messages m "
                    "    WHERE m.conversation_id = c.id "
                    "    ORDER BY m.created_at DESC LIMIT 1"
                    ") lm ON TRUE "
                    "WHERE p.uid = %s "
                    "ORDER BY lm.created_at DESC",
                    (uid, uid),
                )
                return cur.fetchall()

    def get_conversation_other_participant(self, conv_id: int, current_uid: int):
        """获取会话中对方用户的信息（uid, username）。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT u.uid, u.username "
                    "FROM conversation_participants cp "
                    "JOIN user u ON cp.uid = u.uid "
                    "WHERE cp.conversation_id = %s AND cp.uid != %s",
                    (conv_id, current_uid),
                )
                return cur.fetchone()

    # ------------------------------------------------------------------
    # 消息
    # ------------------------------------------------------------------

    def send_message(self, conversation_id: int, sender_uid: int, content: str) -> int:
        """发送一条消息，返回 message_id。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO messages (conversation_id, sender_uid, content) VALUES (%s, %s, %s)",
                    (conversation_id, sender_uid, content),
                )
                cur.execute("SELECT MAX(id) FROM messages")
                return cur.fetchone()[0]

    def get_messages(self, conversation_id: int, limit: int = 50):
        """获取某个会话的消息列表（含发送者用户名），按时间升序。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT m.id, m.conversation_id, m.sender_uid, u.username, "
                    "       m.content, m.is_read, m.created_at "
                    "FROM messages m "
                    "JOIN user u ON m.sender_uid = u.uid "
                    "WHERE m.conversation_id = %s "
                    "ORDER BY m.created_at ASC "
                    "LIMIT %s",
                    (conversation_id, limit),
                )
                return cur.fetchall()

    # ------------------------------------------------------------------
    # 直接对话（不依赖具体物品）
    # ------------------------------------------------------------------

    def get_or_create_direct_conversation(self, uid1: int, uid2: int) -> int:
        """查找或创建两个用户之间的直接对话（不需要关联物品）。返回 conversation_id。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT c.id FROM conversations c "
                    "JOIN conversation_participants p1 ON c.id = p1.conversation_id AND p1.uid = %s "
                    "JOIN conversation_participants p2 ON c.id = p2.conversation_id AND p2.uid = %s "
                    "WHERE c.item_id IS NULL LIMIT 1",
                    (uid1, uid2),
                )
                row = cur.fetchone()
                if row:
                    return row[0]

                cur.execute(
                    "INSERT INTO conversations (item_id) VALUES (NULL)",
                )
                cur.execute("SELECT MAX(id) FROM conversations")
                conv_id = cur.fetchone()[0]

                cur.execute(
                    "INSERT INTO conversation_participants (conversation_id, uid) VALUES (%s, %s), (%s, %s)",
                    (conv_id, uid1, conv_id, uid2),
                )
                return conv_id

    # ------------------------------------------------------------------
    # 物品所有者查询（辅助）
    # ------------------------------------------------------------------

    def get_lost_item_owner(self, item_id: int) -> int | None:
        """获取寻物启事的发布者 uid。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT owner_uid FROM lost_item WHERE lost_id = %s",
                    (item_id,),
                )
                row = cur.fetchone()
                return row[0] if row else None

    def get_found_item_owner(self, item_id: int) -> int | None:
        """获取发现物上报者的 uid。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT finder_uid FROM found_item WHERE found_id = %s",
                    (item_id,),
                )
                row = cur.fetchone()
                return row[0] if row else None

    def get_goods_owner(self, item_id: int) -> int | None:
        """获取商品发布者的 uid。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT seller_uid FROM goods WHERE goods_id = %s",
                    (item_id,),
                )
                row = cur.fetchone()
                return row[0] if row else None
