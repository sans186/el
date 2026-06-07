from dal.Both_find_and_lost import Both_find_and_lost
from dal.Lost_SQL import Lost_SQL
from dal.Find_SQL import Find_SQL
from dal.User_SQL import User_SQL
from utils.user_tool import User_tool
from pathlib import Path
from datetime import datetime


class MatchService:
    def __init__(self):
        self.cross_db = Both_find_and_lost()
        self.lost_db = Lost_SQL()
        self.find_db = Find_SQL()
        self.user_db = User_SQL()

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

        配对来源有二：
          1. AI 匹配建议（try_match_lost_found 实时计算）
          2. 已发起认领请求的配对（claim_request 表）

        每条配对记录包含 is_new_match 字段：
          - 对应的 found_item 的 create_time > 用户 last_match_view_time → True
          - 用户从未查看过匹配页面（last_match_view_time IS NULL）→ True

        返回格式：
        {
            "paired": [
                {
                    "lost": { "lost_id": 1, "title": "...", "location": "...", "time": "...",
                              "image": "...", "is_new_match": true },
                    "found": { "found_id": 3, "title": "...", "location": "...", "time": "...",
                               "image": "...", "is_new_match": true },
                    "similarity": 0.92
                },
                ...
            ]
        }
        """
        last_view = self.user_db.get_last_match_view_time(uid)
        lost_items = self.lost_db.get_user_lost_items(uid)
        paired = []
        seen_pairs = set()

        # 预取所有 found_item 的 create_time（用于判断 is_new_match）
        # 通过 get_found_item_time 逐条查询

        for row in lost_items:
            # 使用键名访问而非位置解包：API 网关可能按字母序重排列
            lost_id = row['lost_id']
            last_time = row['last_seen_time']
            last_loc = row['last_seen_location']
            desc = row['description']
            status = row['status']
            create_time = row['create_time']
            matches = self.cross_db.try_match_lost_found(lost_id)
            if matches:
                for m in matches:
                    pair_key = (lost_id, m.get("found_id"))
                    if pair_key in seen_pairs:
                        continue
                    seen_pairs.add(pair_key)

                    lost_image = self._get_item_images("lost", uid, lost_id)
                    found_image = self._get_item_images("found", m.get("finder_uid"), m.get("found_id"))

                    # 判断 found_item 是否是"新"的（比较 found_time 和 last_view）
                    found_time_str = m.get("found_time") or ""
                    found_is_new = (last_view is None or
                                    (found_time_str and str(found_time_str) > str(last_view)))
                    # 判断 lost_item 是否是"新"的
                    lost_is_new = (last_view is None or
                                   (create_time and str(create_time) > str(last_view)))

                    paired.append({
                        "lost": {
                            "lost_id": lost_id,
                            "title": desc[:30] if desc else "未命名物品",
                            "location": last_loc or "未知",
                            "time": str(last_time) if last_time else str(create_time) if create_time else "未知",
                            "image": lost_image or "",
                            "is_new_match": lost_is_new,
                        },
                        "found": {
                            "found_id": m.get("found_id"),
                            "title": (m.get("description") or "未命名物品")[:30],
                            "location": m.get("found_location") or "未知",
                            "time": m.get("found_time") or "未知",
                            "image": found_image or "",
                            "is_new_match": found_is_new,
                        },
                        "similarity": round(m.get("score", 0), 2),
                    })

        paired.sort(key=lambda x: x["similarity"], reverse=True)
        return {"paired": paired}

    def get_unmatched_lost(self, uid):
        """
        获取当前用户尚未匹配到任何招领启事的寻物启事列表。

        每条记录包含 is_new_match 字段：
          - lost_item 的 create_time > 用户 last_match_view_time → True
          - 用户从未查看过匹配页面（last_match_view_time IS NULL）→ True

        status 过滤规则（宽松）：
          - 接受：'searching'、None、空字符串（视作"寻找中"）
          - 排除：'found'（已找回）、'deleted'（已删除）、'claimed'（已认领）
        """
        last_view = self.user_db.get_last_match_view_time(uid)
        lost_items = self.lost_db.get_user_lost_items(uid)
        unmatched = []

        # 终止状态：这些状态的物品不应出现在未匹配列表中
        EXCLUDED_STATUSES = {'found', 'deleted', 'claimed', 'cancelled'}

        for row in lost_items:
            # 使用键名访问而非位置解包：API 网关可能按字母序重排列
            lost_id = row['lost_id']
            last_time = row['last_seen_time']
            last_loc = row['last_seen_location']
            desc = row['description']
            status = row['status']
            create_time = row['create_time']

            # 宽松检查：仅排除明确的终止状态，searching/None/空字符串 均视为有效
            if status and str(status).strip().lower() in EXCLUDED_STATUSES:
                continue

            if self.cross_db.has_claim_for_lost(lost_id):
                continue
            matches = self.cross_db.try_match_lost_found(lost_id)
            if matches:
                continue

            # 判断是否是"新"的物品
            is_new = (last_view is None or
                      (create_time and str(create_time) > str(last_view)))

            image = self._get_item_images("lost", uid, lost_id)
            unmatched.append({
                "lost_id": lost_id,
                "title": desc[:30] if desc else "未命名物品",
                "location": last_loc or "未知",
                "time": str(last_time) if last_time else str(create_time) if create_time else "未知",
                "image": image or "",
                "is_new_match": is_new,
            })
        return {"unmatched": unmatched}

    # ==================== 红点通知 ====================

    def has_new_matches(self, uid):
        """检查是否有新的匹配候选（用于铃铛红点）。

        逻辑（双向检查）：
        1. 同校区其他用户发布的 found_item 有 create_time > last_view（新招领可能匹配旧寻物）
        2. 用户自己发布了新的 lost_item（create_time > last_view）且同校区有可匹配的 found_item

        二者满足其一即返回 True。

        Returns: bool
        """
        last_view = self.user_db.get_last_match_view_time(uid)
        # 方向 1：新招领 → 可能匹配用户的旧寻物
        if self.user_db.has_new_found_items_since(uid, last_view):
            return True
        # 方向 2：用户新寻物 → 可能匹配已有招领
        if self.user_db.has_new_lost_items_for_matching(uid, last_view):
            return True
        return False

    def mark_as_read(self, uid):
        """标记用户已查看匹配页面（更新 last_match_view_time = NOW()）。"""
        self.user_db.update_last_match_view_time(uid)