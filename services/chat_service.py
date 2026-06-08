"""
聊天服务层 —— 封装会话与消息的所有业务逻辑
"""

import traceback
from typing import Optional

from dal.Chat_SQL import Chat_SQL
from dal.User_SQL import User_SQL


class ChatService:
    """聊天业务逻辑服务"""

    def __init__(self):
        self.chat_db = Chat_SQL()

    # ==================== 会话列表 ====================

    def get_conversations(self, uid: int, source_type: Optional[str] = None):
        """获取用户会话列表（已序列化）。

        Args:
            uid: 当前用户 UID
            source_type: 'lost_found' | 'goods' | None（None=全部）

        Returns:
            list[dict]
        """
        conversations = self.chat_db.get_user_conversations(uid, source_type=source_type)
        result = []
        for c in conversations:
            result.append({
                "id": c["id"],
                "item_id": c["item_id"],
                "created_at": str(c["created_at"]) if c["created_at"] else None,
                "last_msg": c["last_msg"],
                "last_msg_time": str(c["last_msg_time"]) if c["last_msg_time"] else None,
                "other_uid": c["other_uid"],
                "other_name": c["other_name"] or "对方",
                "is_pinned": bool(c.get("is_pinned", 0)),
                "source_type": c.get("source_type", "direct"),
            })
        return result

    # ==================== 置顶 / 取消置顶 ====================

    def pin_conversation(self, conv_id: int, uid: int) -> bool:
        """置顶会话。返回是否成功。"""
        return self.chat_db.pin_conversation(conv_id, uid)

    def unpin_conversation(self, conv_id: int, uid: int) -> bool:
        """取消置顶。返回是否成功。"""
        return self.chat_db.unpin_conversation(conv_id, uid)

    # ==================== 删除会话 ====================

    def soft_delete_conversation(self, conv_id: int, uid: int) -> bool:
        """软删除会话。返回是否成功。"""
        return self.chat_db.soft_delete_conversation(conv_id, uid)

    # ==================== 发起会话 ====================

    def start_conversation(self, uid: int, item_id: int, item_type: str = None):
        """根据物品 ID 发起聊天。

        根据 item_type 优先查找对应表的所有者，避免 lost_item / found_item
        独立自增 ID 碰撞导致连接到错误用户。

        item_type: 'seeking' (寻物/lost_item) | 'found' (招领/found_item) | 'goods' | None

        Returns:
            {'success': True, 'conv_id': int} | {'success': False, 'error': str}
        """
        owner_uid = None
        if item_type == 'seeking':
            owner_uid = self.chat_db.get_lost_item_owner(item_id)
            if owner_uid is None:
                owner_uid = self.chat_db.get_found_item_owner(item_id)
        elif item_type == 'found':
            owner_uid = self.chat_db.get_found_item_owner(item_id)
            if owner_uid is None:
                owner_uid = self.chat_db.get_lost_item_owner(item_id)
        elif item_type == 'goods':
            owner_uid = self.chat_db.get_goods_owner(item_id)
            if owner_uid is None:
                owner_uid = self.chat_db.get_lost_item_owner(item_id)
                if owner_uid is None:
                    owner_uid = self.chat_db.get_found_item_owner(item_id)
        else:
            # 向后兼容：未指定类型时依次查找
            owner_uid = self.chat_db.get_lost_item_owner(item_id)
            if owner_uid is None:
                owner_uid = self.chat_db.get_found_item_owner(item_id)
        if owner_uid is None:
            owner_uid = self.chat_db.get_goods_owner(item_id)

        if owner_uid is None:
            return {"success": False, "error": "物品不存在或已被删除"}

        if owner_uid == uid:
            return {"success": False, "error": "不能与自己聊天"}

        try:
            conv_id = self.chat_db.get_or_create_conversation(item_id, uid, owner_uid)
            return {"success": True, "conv_id": conv_id}
        except Exception as e:
            traceback.print_exc()
            return {"success": False, "error": str(e)}

    # ==================== 直接对话 ====================

    def start_direct_conversation(self, uid: int, target_uid: int):
        """发起不关联物品的直接对话。

        Returns:
            {'success': True, 'conv_id': int} | {'success': False, 'error': str}
        """
        if target_uid == uid:
            return {"success": False, "error": "不能与自己聊天"}

        # 验证目标用户存在
        try:
            user_sql = User_SQL()
            if user_sql.find_user_public(target_uid) is None:
                return {"success": False, "error": "用户不存在"}
        except Exception:
            pass

        try:
            conv_id = self.chat_db.get_or_create_direct_conversation(uid, target_uid)
            return {"success": True, "conv_id": conv_id}
        except Exception as e:
            traceback.print_exc()
            return {"success": False, "error": str(e)}

    # ==================== 客服会话 ====================

    def start_support_conversation(self, uid: int):
        """发起客服对话。

        Returns:
            {'success': True, 'conv_id': int} | {'success': False, 'error': str}
        """
        try:
            conv_id = self.chat_db.get_or_create_support_conversation(uid)
            return {"success": True, "conv_id": conv_id}
        except Exception as e:
            traceback.print_exc()
            return {"success": False, "error": str(e)}

    # ==================== 聊天室数据 ====================

    def get_room_data(self, uid: int, conv_id: int):
        """获取聊天室所需数据：消息列表、对方信息、会话上下文。

        Returns:
            {'success': True, 'messages': list, 'other_uid': int|None,
             'other_name': str, 'context': dict|None}
            或 {'success': False, 'error': str, 'status': int}
        """
        try:
            messages = self.chat_db.get_messages(conv_id, uid)
        except PermissionError:
            return {"success": False, "error": "无权访问此会话", "status": 403}

        other = self.chat_db.get_conversation_other_participant(conv_id, uid)
        if other:
            other_uid = other["uid"]
            other_name = other["username"] or "对方"
        else:
            other_uid = None
            other_name = "对方"

        ctx = self.chat_db.get_conversation_context(conv_id)

        return {
            "success": True,
            "messages": messages,
            "other_uid": other_uid,
            "other_name": other_name,
            "context": ctx,
        }

    # ==================== 会话信息 API ====================

    def get_conversation_info(self, uid: int, conv_id: int):
        """获取会话对方用户信息。

        Returns:
            {'success': True, 'other_uid': int|None, 'other_name': str}
            或 {'success': False, 'error': str, 'status': int}
        """
        try:
            self.chat_db.get_messages(conv_id, uid, limit=0)
        except PermissionError:
            return {"success": False, "error": "无权访问此会话", "status": 403}

        other = self.chat_db.get_conversation_other_participant(conv_id, uid)
        if other:
            return {
                "success": True,
                "other_uid": other["uid"],
                "other_name": other["username"] or "对方",
            }
        return {"success": True, "other_uid": None, "other_name": "对方"}

    # ==================== 消息 ====================

    def send_message(self, uid: int, conv_id: int, content: str):
        """发送消息。

        Returns:
            {'success': True, 'message_id': int}
            或 {'success': False, 'error': str, 'status': int}
        """
        if not content or not content.strip():
            return {"success": False, "error": "消息不能为空", "status": 400}

        try:
            msg_id = self.chat_db.send_message(conv_id, uid, content.strip())
            return {"success": True, "message_id": msg_id}
        except PermissionError as e:
            return {"success": False, "error": str(e), "status": 403}
        except Exception as e:
            traceback.print_exc()
            return {"success": False, "error": str(e), "status": 500}

    def get_messages(self, uid: int, conv_id: int):
        """获取消息列表（已序列化）。

        Returns:
            list[dict] — 正常情况
            或抛出 PermissionError
        """
        messages = self.chat_db.get_messages(conv_id, uid)
        result = []
        for m in messages:
            result.append({
                "id": m["id"],
                "sender_uid": m["sender_uid"],
                "username": m.get("username", ""),
                "content": m["content"],
                "created_at": str(m.get("created_at", "")),
            })
        return result
