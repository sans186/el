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
        获取当前用户所有寻物启事及其匹配到的招领启事的配对结果（一对多结构）。

        配对来源（优先级）：
          1. match_result 表（发布时预计算的高质量匹配）
          2. try_match_lost_found 实时计算（向后兼容旧数据，无 match_result 时回退）

        每条配对记录包含 is_new_match 字段：
          - 对应的 found_item 的 create_time > 用户 last_match_view_time → True
          - 用户从未查看过匹配页面（last_match_view_time IS NULL）→ True

        返回格式（一对多：一个寻物 → 多个招领）：
        {
            "paired": [
                {
                    "lost": { "lost_id": 1, "title": "...", "location": "...", "time": "...",
                              "image": "...", "is_new_match": true },
                    "matches": [
                        { "found_id": 3, "title": "黑色书包", "location": "食堂",
                          "time": "...", "image": "...", "similarity": 0.92,
                          "is_new_match": true },
                        ...
                    ],
                    "top_similarity": 0.92
                },
                ...
            ]
        }
        """
        last_view = self.user_db.get_last_match_view_time(uid)
        lost_items = self.lost_db.get_user_lost_items(uid)

        # 按 lost_id 分组：{ lost_id: { lost_info, matches: [...] } }
        paired_map = {}  # lost_id -> { "lost": {...}, "matches": [...], "seen_found_ids": set() }

        # ── 步骤 1：先从 match_result 表读取预计算的匹配 ──
        try:
            mr_rows = self.cross_db.get_all_match_results_for_user(uid)
            if mr_rows:
                for mr in mr_rows:
                    lost_id = mr.get('lost_id', 0)
                    found_id = mr.get('found_id', 0)
                    score = mr.get('similarity_score', 0)

                    # 检查 lost_item 是否在当前用户的列表中
                    lost_row = None
                    for li in lost_items:
                        if li.get('lost_id') == lost_id:
                            lost_row = li
                            break
                    if not lost_row:
                        continue

                    last_time = lost_row.get('last_seen_time', '')
                    last_loc = lost_row.get('last_seen_location', '')
                    desc = lost_row.get('description', '')
                    create_time = lost_row.get('create_time', '')

                    # 延迟初始化该 lost_item 的条目
                    if lost_id not in paired_map:
                        lost_is_new = (last_view is None or
                                       (create_time and str(create_time) > str(last_view)))
                        lost_image = self._get_item_images("lost", uid, lost_id)
                        paired_map[lost_id] = {
                            "lost": {
                                "lost_id": lost_id,
                                "title": desc[:30] if desc else "未命名物品",
                                "location": last_loc or "未知",
                                "time": str(last_time) if last_time else str(create_time) if create_time else "未知",
                                "image": lost_image or "",
                                "is_new_match": lost_is_new,
                            },
                            "matches": [],
                            "seen_found_ids": set(),
                        }

                    entry = paired_map[lost_id]
                    if found_id in entry["seen_found_ids"]:
                        continue
                    entry["seen_found_ids"].add(found_id)

                    finder_uid = mr.get('finder_uid', '')
                    found_image = self._get_item_images("found", finder_uid, found_id)

                    found_time = mr.get('found_time', '')
                    found_time_str = str(found_time) if found_time else ""
                    found_is_new = (last_view is None or
                                    (found_time_str and str(found_time_str) > str(last_view)))

                    entry["matches"].append({
                        "found_id": found_id,
                        "finder_uid": finder_uid,
                        "title": (mr.get('found_desc') or "未命名物品")[:30],
                        "location": mr.get('found_location') or "未知",
                        "time": found_time_str or "未知",
                        "image": found_image or "",
                        "similarity": round(float(score), 2),
                        "is_new_match": found_is_new,
                    })
        except Exception as e:
            print(f"[get_paired_matches] 读取 match_result 失败（可能表未创建），回退实时计算: {e}")

        # ── 步骤 2：对 match_result 中没有匹配的 lost_item，回退实时计算 ──
        for row in lost_items:
            lost_id = row['lost_id']
            last_time = row['last_seen_time']
            last_loc = row['last_seen_location']
            desc = row['description']
            create_time = row['create_time']

            # 如果 match_result 中已有该 lost_item 的匹配，跳过实时计算
            if lost_id in paired_map and paired_map[lost_id]["matches"]:
                continue

            # 实时计算（兼容旧数据）
            matches = self.cross_db.try_match_lost_found(lost_id)
            if not matches:
                continue

            # 延迟初始化该 lost_item 的条目
            if lost_id not in paired_map:
                lost_is_new = (last_view is None or
                               (create_time and str(create_time) > str(last_view)))
                lost_image = self._get_item_images("lost", uid, lost_id)
                paired_map[lost_id] = {
                    "lost": {
                        "lost_id": lost_id,
                        "title": desc[:30] if desc else "未命名物品",
                        "location": last_loc or "未知",
                        "time": str(last_time) if last_time else str(create_time) if create_time else "未知",
                        "image": lost_image or "",
                        "is_new_match": lost_is_new,
                    },
                    "matches": [],
                    "seen_found_ids": set(),
                }

            entry = paired_map[lost_id]

            for m in matches:
                found_id = m.get("found_id")
                if found_id in entry["seen_found_ids"]:
                    continue
                entry["seen_found_ids"].add(found_id)

                found_image = self._get_item_images("found", m.get("finder_uid"), found_id)

                found_time_str = m.get("found_time") or ""
                found_is_new = (last_view is None or
                                (found_time_str and str(found_time_str) > str(last_view)))

                entry["matches"].append({
                    "found_id": found_id,
                    "finder_uid": m.get("finder_uid"),
                    "title": (m.get("description") or "未命名物品")[:30],
                    "location": m.get("found_location") or "未知",
                    "time": m.get("found_time") or "未知",
                    "image": found_image or "",
                    "similarity": round(m.get("score", 0), 2),
                    "is_new_match": found_is_new,
                })

        # 转换为列表并按 top_similarity 降序排列
        paired = []
        for lost_id, entry in paired_map.items():
            entry["matches"].sort(key=lambda x: x["similarity"], reverse=True)
            top_sim = entry["matches"][0]["similarity"] if entry["matches"] else 0
            del entry["seen_found_ids"]
            paired.append({
                "lost": entry["lost"],
                "matches": entry["matches"],
                "top_similarity": top_sim,
            })

        paired.sort(key=lambda x: x["top_similarity"], reverse=True)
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

            # ── 优先检查 match_result 表 ──
            has_match = False
            try:
                has_match = self.cross_db.has_match_results_for_lost(lost_id)
            except Exception as e:
                print(f"[get_unmatched_lost] 读取 match_result 失败（可能表未创建）: {e}")

            # ── 回退：实时计算 ──
            if not has_match:
                matches = self.cross_db.try_match_lost_found(lost_id)
                if matches:
                    continue
            else:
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