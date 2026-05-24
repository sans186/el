from SQL.Find_SQL import Find_SQL
from SQL.Lost_SQL import Lost_SQL
from SQL.Both_find_and_lost import Both_find_and_lost


class HomeTool:
    """首页数据聚合工具 —— 组合两库数据与跨库连接"""

    def __init__(self):
        self.find_db = Find_SQL()
        self.lost_db = Lost_SQL()
        self.cross_db = Both_find_and_lost()

    def get_user_dashboard(self, uid):
        """获取用户首页仪表盘数据

        返回结构:
        {
            "stats": {...},            # 统计数据
            "my_found_items": [...],   # 我发现的失物（发现者失物库中属于我的）
            "my_lost_items": [...],    # 我遗失的物品（失主失物库中属于我的）
            "connections": {           # 两库之间的连接
                "found_claimed": [...],  # 我发现的物品被认领的情况
                "lost_claiming": [...]   # 我丢失的物品发起的认领情况
            }
        }
        """
        # 并行获取数据
        found_items = self.find_db.get_user_found_items(uid)
        lost_items = self.lost_db.get_user_lost_items(uid)
        connections = self.cross_db.get_user_dashboard_connections(uid)

        return {
            "stats": self._build_stats(found_items, lost_items, connections),
            "my_found_items": self._format_found_items(found_items),
            "my_lost_items": self._format_lost_items(lost_items),
            "connections": self._format_connections(connections),
        }

    def get_found_library(self, uid=None, campus=None, status='pending', limit=20, offset=0):
        """获取发现者失物库（所有 found_item）

        uid: 可选，传入时排除自己的物品（避免自己认领自己发现的）
        campus: 可选，按校区分组筛选
        """
        items = self.find_db.get_found_library(status=status, campus=campus, limit=limit, offset=offset)

        result = []
        for row in items:
            found_id, finder_uid, found_time, location, desc, st, create_time, username, campus = row
            if uid and finder_uid == uid:
                continue  # 排除自己发现的物品
            result.append({
                "found_id": found_id,
                "finder_uid": finder_uid,
                "finder_name": username,
                "found_time": str(found_time) if found_time else None,
                "found_location": location,
                "description": desc,
                "status": st,
                "campus": campus,
                "create_time": str(create_time) if create_time else None,
            })
        return result

    def get_lost_library(self, uid=None, campus=None, status='searching', limit=20, offset=0):
        """获取失主失物库（所有 lost_item）

        uid: 可选，传入时排除自己的物品
        campus: 可选，按校区分组筛选
        """
        items = self.lost_db.get_lost_library(status=status, campus=campus, limit=limit, offset=offset)

        result = []
        for row in items:
            lost_id, owner_uid, last_time, location, desc, st, create_time, username, campus = row
            if uid and owner_uid == uid:
                continue
            result.append({
                "lost_id": lost_id,
                "owner_uid": owner_uid,
                "owner_name": username,
                "last_seen_time": str(last_time) if last_time else None,
                "last_seen_location": location,
                "description": desc,
                "status": st,
                "campus": campus,
                "create_time": str(create_time) if create_time else None,
            })
        return result

    def get_item_detail(self, item_type, item_id):
        """获取单个物品详情（含跨库连接）

        item_type: "found" 或 "lost"
        """
        if item_type == "found":
            data = self.cross_db.get_found_item_with_claims(item_id)
            if not data:
                return None
            item = data["item"]
            claims = data["claims"]
            return {
                "found_id": item[0],
                "finder_uid": item[1],
                "finder_name": item[7],
                "found_time": str(item[2]) if item[2] else None,
                "found_location": item[3],
                "description": item[4],
                "status": item[5],
                "create_time": str(item[6]) if item[6] else None,
                "claims": [
                    {
                        "request_id": c[0],
                        "owner_uid": c[1],
                        "lost_id": c[2],
                        "status": c[3],
                        "created_at": str(c[4]) if c[4] else None,
                        "owner_name": c[5],
                    }
                    for c in claims
                ],
            }
        elif item_type == "lost":
            data = self.cross_db.get_lost_item_matches(item_id)
            if not data:
                return None
            item = data["item"]
            matches = data["matches"]
            claims = data["claims"]
            return {
                "lost_id": item[0],
                "owner_uid": item[1],
                "owner_name": item[7],
                "last_seen_time": str(item[2]) if item[2] else None,
                "last_seen_location": item[3],
                "description": item[4],
                "status": item[5],
                "campus": item[8],
                "create_time": str(item[6]) if item[6] else None,
                "potential_matches": [
                    {
                        "found_id": m[0],
                        "finder_uid": m[1],
                        "finder_name": m[6],
                        "found_time": str(m[2]) if m[2] else None,
                        "found_location": m[3],
                        "description": m[4],
                    }
                    for m in matches
                ],
                "claims": [
                    {
                        "request_id": c[0],
                        "found_id": c[1],
                        "status": c[2],
                        "created_at": str(c[3]) if c[3] else None,
                    }
                    for c in claims
                ],
            }
        return None

    # ==================== 内部格式化 ====================

    def _build_stats(self, found_items, lost_items, connections):
        return {
            "found_count": len(found_items),
            "lost_count": len(lost_items),
            "pending_claims_on_my_found": len(
                [c for c in connections["my_found_claims"] if c[3] == "pending"]
            ),
            "confirmed_handovers": len(
                [c for c in connections["my_found_claims"] if c[3] == "confirmed"]
            ),
            "my_pending_claims": len(
                [c for c in connections["my_lost_claims"] if c[3] == "pending"]
            ),
        }

    def _format_found_items(self, rows):
        return [
            {
                "found_id": r[0],
                "found_time": str(r[1]) if r[1] else None,
                "found_location": r[2],
                "description": r[3],
                "status": r[4],
                "create_time": str(r[5]) if r[5] else None,
                "claim_count": r[6],
            }
            for r in rows
        ]

    def _format_lost_items(self, rows):
        return [
            {
                "lost_id": r[0],
                "last_seen_time": str(r[1]) if r[1] else None,
                "last_seen_location": r[2],
                "description": r[3],
                "status": r[4],
                "create_time": str(r[5]) if r[5] else None,
            }
            for r in rows
        ]

    def _format_connections(self, connections):
        """格式化两库连接数据"""
        return {
            "found_claimed": [
                {
                    "request_id": c[0],
                    "found_id": c[1],
                    "lost_id": c[2],
                    "status": c[3],
                    "created_at": str(c[4]) if c[4] else None,
                    "claimant_uid": c[5],
                    "claimant_name": c[6],
                    "found_desc": c[7],
                    "type": "someone_claimed_my_found",
                }
                for c in connections["my_found_claims"]
            ],
            "lost_claiming": [
                {
                    "request_id": c[0],
                    "found_id": c[1],
                    "lost_id": c[2],
                    "status": c[3],
                    "created_at": str(c[4]) if c[4] else None,
                    "finder_uid": c[5],
                    "finder_name": c[6],
                    "found_desc": c[7],
                    "found_location": c[8],
                    "type": "i_claimed_someones_found",
                }
                for c in connections["my_lost_claims"]
            ],
        }
