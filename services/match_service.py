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
        获取物品的第一张图片 URL。无图片返回 None。

        注意：此方法涉及文件系统访问（exists/listdir），在批量调用时请使用
        _get_item_images_cached() 避免重复磁盘 IO。
        """
        base_dir = Path(__file__).resolve().parent.parent / "static" / "users"
        upload_dir = base_dir / str(uid) / "upload" / item_type / str(item_id)
        if upload_dir.exists() and upload_dir.is_dir():
            for f in sorted(upload_dir.iterdir()):
                if f.is_file():
                    from urllib.parse import quote
                    return f"/static/users/{uid}/upload/{item_type}/{item_id}/{quote(f.name)}"
        return None

    @staticmethod
    def _get_item_images_cached(cache, item_type, uid, item_id):
        """带缓存的图片 URL 查找。cache 应为 dict，在同一请求内复用。"""
        key = (str(uid), item_type, str(item_id))
        if key not in cache:
            cache[key] = MatchService._get_item_images(item_type, uid, item_id)
        return cache[key]

    def get_paired_matches(self, uid):
        """
        获取当前用户所有寻物启事及其匹配到的招领启事的配对结果（一对多结构）。

        数据源：**仅**从 match_result 表 JOIN 读取，不使用实时计算。
        性能优化：
          - 单次 SQL JOIN 获取所有数据（不额外查 lost_item）
          - 图片路径使用请求级缓存（避免重复磁盘 IO）
        """
        import time as _time
        _t0 = _time.time()

        last_view = self.user_db.get_last_match_view_time(uid)
        img_cache = {}  # 请求级缓存: (uid, type, id) → url

        # 从 match_result 表读取（JOIN 已包含 lost_item + found_item 全量字段）
        paired_map = {}
        try:
            mr_rows = self.cross_db.get_all_match_results_for_user(uid)
        except Exception as e:
            print(f"[get_paired_matches] ❌ match_result 查询失败: {e}")
            mr_rows = []

        for mr in (mr_rows or []):
            lost_id = mr.get('lost_id', 0)
            found_id = mr.get('found_id', 0)
            similarity = mr.get('similarity', 0.0)

            # ── 延迟初始化 lost 条目（数据直接来自 match_result JOIN） ──
            if lost_id not in paired_map:
                lost_desc = mr.get('lost_desc', '')
                lost_create_time = mr.get('lost_create_time', '')
                lost_last_time = mr.get('last_seen_time', '')
                lost_last_loc = mr.get('last_seen_location', '')

                lost_is_new = (last_view is None or
                               (lost_create_time and str(lost_create_time) > str(last_view)))
                lost_image = self._get_item_images_cached(img_cache, "lost", uid, lost_id)

                paired_map[lost_id] = {
                    "lost": {
                        "lost_id": lost_id,
                        "title": lost_desc[:30] if lost_desc else "未命名物品",
                        "location": lost_last_loc or "未知",
                        "time": str(lost_last_time) if lost_last_time else str(lost_create_time) if lost_create_time else "未知",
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

            # ── found 条目 ──
            finder_uid = mr.get('finder_uid', '')
            found_image = self._get_item_images_cached(img_cache, "found", finder_uid, found_id)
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
                "similarity": round(float(similarity), 2),
                "is_new_match": found_is_new,
            })

        # 转换为排序列表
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

        _elapsed = (_time.time() - _t0) * 1000
        print(f"[get_paired_matches] {_elapsed:.0f}ms, paired={len(paired)}条"
              + (" ⚠️" if _elapsed > 500 else ""))

        return {"paired": paired}

    def get_unmatched_lost(self, uid):
        """
        获取当前用户尚未匹配到任何招领启事的寻物启事列表。

        判断逻辑（批量查询，避免 N+1）：
          1. 批量获取所有已有 match_result 的 lost_id（单次查询）
          2. 遍历用户 lost_items，排除已匹配/已认领/终止状态
        """
        import time as _time
        _t0 = _time.time()

        last_view = self.user_db.get_last_match_view_time(uid)
        lost_items = self.lost_db.get_user_lost_items(uid)
        unmatched = []
        img_cache = {}

        # ── 批量预取：一次性获取所有已匹配的 lost_id ──
        try:
            matched_ids = self.cross_db.get_all_matched_lost_ids(uid)
        except Exception as e:
            print(f"[get_unmatched_lost] 批量获取 matched_ids 失败: {e}")
            matched_ids = set()

        EXCLUDED_STATUSES = {'found', 'deleted', 'claimed', 'cancelled'}

        for row in lost_items:
            lost_id = row['lost_id']
            last_time = row['last_seen_time']
            last_loc = row['last_seen_location']
            desc = row['description']
            status = row['status']
            create_time = row['create_time']

            # 排除终止状态
            if status and str(status).strip().lower() in EXCLUDED_STATUSES:
                continue

            # 已有 match_result → 排除（O(1) 集合查找）
            if lost_id in matched_ids:
                continue

            # 已发起认领 → 排除
            if self.cross_db.has_claim_for_lost(lost_id):
                continue

            # 通过所有检查 → 确实未匹配
            is_new = (last_view is None or
                      (create_time and str(create_time) > str(last_view)))

            image = self._get_item_images_cached(img_cache, "lost", uid, lost_id)
            unmatched.append({
                "lost_id": lost_id,
                "title": desc[:30] if desc else "未命名物品",
                "location": last_loc or "未知",
                "time": str(last_time) if last_time else str(create_time) if create_time else "未知",
                "image": image or "",
                "is_new_match": is_new,
            })

        _elapsed = (_time.time() - _t0) * 1000
        print(f"[get_unmatched_lost] {_elapsed:.0f}ms, unmatched={len(unmatched)}条"
              + (" ⚠️" if _elapsed > 200 else ""))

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