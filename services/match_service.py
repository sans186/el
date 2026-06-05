from dal.Both_find_and_lost import Both_find_and_lost
from dal.Lost_SQL import Lost_SQL
from dal.Find_SQL import Find_SQL
from utils.user_tool import User_tool
from pathlib import Path


class MatchService:
    def __init__(self):
        self.cross_db = Both_find_and_lost()
        self.lost_db = Lost_SQL()
        self.find_db = Find_SQL()

    def claim(self, uid, found_id):
        """失主发起认领"""
        request_id = self.cross_db.create_claim_request(uid, found_id)
        return request_id

    def notify(self, uid, lost_id):
        # 预留
        pass

    # ==================== AI 智能匹配页面 API ====================

    @staticmethod
    def _get_item_images(item_type, uid, item_id):
        """
        获取物品的图片 URL 列表。
        item_type: 'lost' 或 'found'。
        uid: 物品所属用户 ID。
        item_id: 物品 ID。
        返回第一张图片的 URL（字符串），无图片返回 None。
        """
        base_dir = Path(__file__).resolve().parent.parent / "static" / "users"
        upload_dir = base_dir / str(uid) / "upload" / item_type / str(item_id)
        if upload_dir.exists() and upload_dir.is_dir():
            for f in sorted(upload_dir.iterdir()):
                if f.is_file():
                    from urllib.parse import quote
                    return f"/static/users/{uid}/upload/{item_type}/{item_id}/{quote(f.name)}"
        return None

    def get_paired_matches(self, uid):
        """
        获取当前用户所有寻物启事及其匹配到的招领启事的配对结果。
        返回格式：
        {
            "paired": [
                {
                    "lost": { "lost_id": 1, "title": "...", "location": "...", "time": "...", "image": "..." },
                    "found": { "found_id": 3, "title": "...", "location": "...", "time": "...", "image": "..." },
                    "similarity": 0.92
                },
                ...
            ]
        }
        """
        lost_items = self.lost_db.get_user_lost_items(uid)
        paired = []
        for row in lost_items:
            lost_id, last_time, last_loc, desc, status, create_time = row
            # 调用 AI 匹配找到对应的 found_item
            matches = self.cross_db.try_match_lost_found(lost_id)
            if not matches:
                continue  # 没有匹配结果，跳过

            for m in matches:
                # 获取 lost item 图片
                lost_image = self._get_item_images("lost", uid, lost_id)
                # 获取 found item 图片（finder_uid 可能不是当前用户）
                found_image = self._get_item_images("found", m.get("finder_uid"), m.get("found_id"))

                paired.append({
                    "lost": {
                        "lost_id": lost_id,
                        "title": desc[:30] if desc else "未命名物品",
                        "location": last_loc or "未知",
                        "time": str(last_time) if last_time else str(create_time) if create_time else "未知",
                        "image": lost_image or "",
                    },
                    "found": {
                        "found_id": m.get("found_id"),
                        "title": (m.get("description") or "未命名物品")[:30],
                        "location": m.get("found_location") or "未知",
                        "time": m.get("found_time") or "未知",
                        "image": found_image or "",
                    },
                    "similarity": round(m.get("score", 0), 2),
                })
        # 按相似度降序排列
        paired.sort(key=lambda x: x["similarity"], reverse=True)
        return {"paired": paired}

    def get_unmatched_lost(self, uid):
        """
        获取当前用户尚未匹配到任何招领启事的寻物启事列表。
        返回格式：
        {
            "unmatched": [
                { "lost_id": 5, "title": "...", "location": "...", "time": "...", "image": "..." },
                ...
            ]
        }
        """
        lost_items = self.lost_db.get_user_lost_items(uid)
        unmatched = []
        for row in lost_items:
            lost_id, last_time, last_loc, desc, status, create_time = row
            # 只处理还在寻找中的物品
            if status != "searching":
                continue
            # 调用 AI 匹配
            matches = self.cross_db.try_match_lost_found(lost_id)
            if matches:
                continue  # 有匹配结果，跳过（已在 paired 中展示）

            image = self._get_item_images("lost", uid, lost_id)
            unmatched.append({
                "lost_id": lost_id,
                "title": desc[:30] if desc else "未命名物品",
                "location": last_loc or "未知",
                "time": str(last_time) if last_time else str(create_time) if create_time else "未知",
                "image": image or "",
            })
        return {"unmatched": unmatched}