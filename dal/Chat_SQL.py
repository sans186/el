"""
Chat_SQL.py — 用户聊天数据库操作层

依赖 DDL（请在数据库中手动执行）:

    CREATE TABLE IF NOT EXISTS conversations (
        id INT AUTO_INCREMENT PRIMARY KEY,
        item_id INT COMMENT '关联的失物/发现物ID（NULL=直接对话）',
        is_pinned TINYINT(1) DEFAULT 0 COMMENT '是否置顶',
        is_deleted TINYINT(1) DEFAULT 0 COMMENT '是否已删除（软删除）',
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

升级迁移（如果表已存在）:
    ALTER TABLE conversations ADD COLUMN IF NOT EXISTS is_pinned TINYINT(1) DEFAULT 0;
    ALTER TABLE conversations ADD COLUMN IF NOT EXISTS is_deleted TINYINT(1) DEFAULT 0;
"""

from . import MySQL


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
                conv_id = cur.lastrowid
                if not conv_id:
                    cur.execute("SELECT MAX(id) FROM conversations WHERE item_id = %s", (item_id,))
                    row = cur.fetchone()
                    conv_id = row[0] if row else 0

                cur.execute(
                    "INSERT INTO conversation_participants (conversation_id, uid) VALUES (%s, %s), (%s, %s)",
                    (conv_id, user1_uid, conv_id, user2_uid),
                )
                return conv_id

    def get_user_conversations(self, uid: int, source_type: str = None):
        """获取用户参与的所有会话列表（含最新消息预览和对方用户名）。

        使用 LEFT JOIN LATERAL (MySQL 8.0.14+) 替代相关子查询，
        避免每行执行两次独立子查询。
        过滤已删除会话，置顶会话优先排列。

        source_type 可选值：
          - 'lost_found': 仅失物招领相关会话
          - 'goods': 仅二手市场相关会话
          - None: 所有会话
        """
        type_filter = ""
        if source_type == "lost_found":
            type_filter = "AND (li.lost_id IS NOT NULL OR fi.found_id IS NOT NULL OR c.item_id IS NULL)"
        elif source_type == "goods":
            type_filter = "AND g.goods_id IS NOT NULL"

        sql = (
            "SELECT c.id, c.item_id, c.created_at, c.is_pinned, "
            "       lm.content AS last_msg, lm.created_at AS last_msg_time, "
            "       other_u.uid AS other_uid, other_u.username AS other_name, "
            "       CASE "
            "         WHEN g.goods_id IS NOT NULL THEN 'goods' "
            "         WHEN li.lost_id IS NOT NULL OR fi.found_id IS NOT NULL THEN 'lost_found' "
            "         ELSE 'direct' "
            "       END AS source_type "
            "FROM conversations c "
            "JOIN conversation_participants p ON c.id = p.conversation_id "
            "JOIN conversation_participants other_p ON c.id = other_p.conversation_id AND other_p.uid != %s "
            "JOIN user other_u ON other_p.uid = other_u.uid "
            "LEFT JOIN lost_item li ON c.item_id = li.lost_id "
            "LEFT JOIN found_item fi ON c.item_id = fi.found_id "
            "LEFT JOIN goods g ON c.item_id = g.goods_id "
            "LEFT JOIN LATERAL ("
            "    SELECT content, created_at FROM messages m "
            "    WHERE m.conversation_id = c.id "
            "    ORDER BY m.created_at DESC LIMIT 1"
            ") lm ON TRUE "
            "WHERE p.uid = %s AND c.is_deleted = 0 "
            + type_filter +
            " ORDER BY c.is_pinned DESC, lm.created_at DESC"
        )
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (uid, uid))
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
    # 置顶 / 删除
    # ------------------------------------------------------------------

    def _set_pin_status(self, conv_id: int, uid: int, pinned: bool):
        """设置会话置顶状态（需验证用户是该会话参与者）。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE conversations c "
                    "JOIN conversation_participants cp ON c.id = cp.conversation_id AND cp.uid = %s "
                    "SET c.is_pinned = %s "
                    "WHERE c.id = %s",
                    (uid, 1 if pinned else 0, conv_id),
                )
                return cur.rowcount > 0

    def pin_conversation(self, conv_id: int, uid: int):
        """置顶会话（需验证用户是该会话参与者）。"""
        return self._set_pin_status(conv_id, uid, True)

    def unpin_conversation(self, conv_id: int, uid: int):
        """取消置顶会话。"""
        return self._set_pin_status(conv_id, uid, False)

    def soft_delete_conversation(self, conv_id: int, uid: int):
        """软删除会话（标记 is_deleted=1，需验证参与者身份）。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE conversations c "
                    "JOIN conversation_participants cp ON c.id = cp.conversation_id AND cp.uid = %s "
                    "SET c.is_deleted = 1 "
                    "WHERE c.id = %s",
                    (uid, conv_id),
                )
                return cur.rowcount > 0

    # ------------------------------------------------------------------
    # 消息
    # ------------------------------------------------------------------

    def send_message(self, conversation_id: int, sender_uid: int, content: str) -> int:
        """发送一条消息，返回 message_id。需验证 sender_uid 是会话参与者。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM conversation_participants "
                    "WHERE conversation_id = %s AND uid = %s",
                    (conversation_id, sender_uid),
                )
                if not cur.fetchone():
                    raise PermissionError("不是会话参与者，无法发送消息")

                cur.execute(
                    "INSERT INTO messages (conversation_id, sender_uid, content) VALUES (%s, %s, %s)",
                    (conversation_id, sender_uid, content),
                )
                return cur.lastrowid

    def get_messages(self, conversation_id: int, uid: int, limit: int = 50):
        """获取某个会话的消息列表（含发送者用户名），按时间升序。需验证 uid 是会话参与者。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM conversation_participants "
                    "WHERE conversation_id = %s AND uid = %s",
                    (conversation_id, uid),
                )
                if not cur.fetchone():
                    raise PermissionError("不是会话参与者，无法查看消息")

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
                conv_id = cur.lastrowid
                if not conv_id:
                    cur.execute("SELECT MAX(id) FROM conversations WHERE item_id IS NULL")
                    row = cur.fetchone()
                    conv_id = row[0] if row else 0

                cur.execute(
                    "INSERT INTO conversation_participants (conversation_id, uid) VALUES (%s, %s), (%s, %s)",
                    (conv_id, uid1, conv_id, uid2),
                )
                return conv_id

    # ------------------------------------------------------------------
    # 物品所有者查询（辅助）
    # ------------------------------------------------------------------

    def get_conversation_context(self, conv_id: int):
        """获取会话的上下文信息：物品ID、来源类型、物品标题。
        返回: {item_id, source_type, item_title, item_url} 或 None
        """
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT c.item_id FROM conversations c WHERE c.id = %s",
                    (conv_id,)
                )
                row = cur.fetchone()
                if not row or not row['item_id']:
                    return None

                item_id = row['item_id']

                # 检查 lost_item
                cur.execute(
                    "SELECT description FROM lost_item WHERE lost_id = %s", (item_id,)
                )
                li = cur.fetchone()
                if li:
                    return {
                        'item_id': item_id,
                        'source_type': 'lost_found',
                        'item_title': (li['description'] or '寻物启事')[:30],
                        'item_url': '/lost/' + str(item_id),
                    }

                # 检查 found_item
                cur.execute(
                    "SELECT description FROM found_item WHERE found_id = %s", (item_id,)
                )
                fi = cur.fetchone()
                if fi:
                    return {
                        'item_id': item_id,
                        'source_type': 'lost_found',
                        'item_title': (fi['description'] or '招领启事')[:30],
                        'item_url': '/lost/detail?id=' + str(item_id),
                    }

                # 检查 goods
                cur.execute(
                    "SELECT title FROM goods WHERE goods_id = %s", (item_id,)
                )
                g = cur.fetchone()
                if g:
                    return {
                        'item_id': item_id,
                        'source_type': 'goods',
                        'item_title': (g['title'] or '商品')[:30],
                        'item_url': '/goods?id=' + str(item_id),
                    }

                return {'item_id': item_id, 'source_type': 'direct', 'item_title': '物品 #' + str(item_id), 'item_url': '#'}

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

    # ------------------------------------------------------------------
    # 客服会话
    # ------------------------------------------------------------------

    def get_or_create_support_conversation(self, uid: int) -> int:
        """查找或创建用户的客服会话。每用户同一时间最多一个活跃客服会话。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT c.id FROM conversations c "
                    "JOIN conversation_participants p ON c.id = p.conversation_id AND p.uid = %s "
                    "WHERE c.type = 'support' AND c.is_deleted = 0 LIMIT 1",
                    (uid,),
                )
                row = cur.fetchone()
                if row:
                    return row[0]

                cur.execute(
                    "INSERT INTO conversations (item_id, type) VALUES (NULL, 'support')",
                )
                conv_id = cur.lastrowid
                if not conv_id:
                    cur.execute("SELECT MAX(id) FROM conversations WHERE type = 'support'")
                    row = cur.fetchone()
                    conv_id = row[0] if row else 0

                cur.execute(
                    "INSERT INTO conversation_participants (conversation_id, uid) VALUES (%s, %s)",
                    (conv_id, uid),
                )
                return conv_id

    def ensure_participant(self, conv_id: int, uid: int) -> bool:
        """确保用户是会话参与者。返回是否新插入。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM conversation_participants "
                    "WHERE conversation_id = %s AND uid = %s",
                    (conv_id, uid),
                )
                if cur.fetchone():
                    return False
                cur.execute(
                    "INSERT INTO conversation_participants (conversation_id, uid) VALUES (%s, %s)",
                    (conv_id, uid),
                )
                return True

    def get_support_conversations(self):
        """获取所有客服会话列表（供管理员查看）。"""
        sql = (
            "SELECT c.id, c.created_at, c.feedback_id, "
            "       lm.content AS last_msg, lm.created_at AS last_msg_time, "
            "       other_u.uid AS user_uid, other_u.username AS user_name "
            "FROM conversations c "
            "JOIN conversation_participants p ON c.id = p.conversation_id "
            "JOIN user other_u ON p.uid = other_u.uid "
            "LEFT JOIN LATERAL ("
            "    SELECT content, created_at FROM messages m "
            "    WHERE m.conversation_id = c.id "
            "    ORDER BY m.created_at DESC LIMIT 1"
            ") lm ON TRUE "
            "WHERE c.type = 'support' AND c.is_deleted = 0 "
            "ORDER BY lm.created_at DESC"
        )
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                return cur.fetchall()

    def get_conversation_info(self, conv_id: int):
        """获取会话基本信息（type, feedback_id等）。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, item_id, type, feedback_id, created_at "
                    "FROM conversations WHERE id = %s",
                    (conv_id,),
                )
                row = cur.fetchone()
                if row:
                    return {
                        "id": row[0], "item_id": row[1], "type": row[2],
                        "feedback_id": row[3],
                        "created_at": str(row[4]) if row[4] else None,
                    }
                return None

    def link_conversation_to_feedback(self, conv_id: int, feedback_id: int):
        """关联客服会话到反馈工单。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE conversations SET feedback_id = %s WHERE id = %s",
                    (feedback_id, conv_id),
                )
