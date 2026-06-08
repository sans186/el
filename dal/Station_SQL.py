"""
Station_SQL.py — 线下站点与管理者数据库操作层
"""
import logging
from . import MySQL

logger = logging.getLogger(__name__)


class Station_SQL(MySQL):
    """线下站点管理"""

    # ------------------------------------------------------------------
    # 角色管理
    # ------------------------------------------------------------------

    def _ensure_roles_seeded(self, conn):
        """确保 roles 表至少包含默认角色（幂等）"""
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM roles")
                count = cur.fetchone()[0]
                if count == 0:
                    cur.execute(
                        "INSERT INTO roles (name, description) VALUES "
                        "('user', '普通用户'), "
                        "('station_manager', '站点管理者'), "
                        "('admin', '系统管理员')")
                    logger.info("Auto-seeded default roles (user, station_manager, admin)")
                    return True
        except Exception as e:
            logger.warning(f"Failed to seed roles: {e}")
        return False

    def get_user_roles(self, uid):
        """获取用户所有角色名称列表"""
        try:
            with self.txn() as conn:
                self._ensure_roles_seeded(conn)
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT r.name FROM user_roles ur "
                        "JOIN roles r ON ur.role_id = r.id "
                        "WHERE ur.uid = %s", (uid,))
                    return [row[0] for row in cur.fetchall()]
        except Exception as e:
            logger.warning(f"查询用户角色失败 (uid={uid}): {e}")
            return []

    def has_role(self, uid, role_name):
        """检查用户是否拥有指定角色"""
        try:
            with self.txn() as conn:
                self._ensure_roles_seeded(conn)
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT 1 FROM user_roles ur "
                        "JOIN roles r ON ur.role_id = r.id "
                        "WHERE ur.uid = %s AND r.name = %s", (uid, role_name))
                    return cur.fetchone() is not None
        except Exception as e:
            logger.warning(f"检查角色失败 (uid={uid}, role={role_name}): {e}")
            return False

    def assign_role(self, uid, role_name):
        """为用户分配角色（幂等）"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM roles WHERE name = %s", (role_name,))
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"角色不存在: {role_name}")
                role_id = row[0]
                cur.execute(
                    "INSERT IGNORE INTO user_roles (uid, role_id) VALUES (%s, %s)",
                    (uid, role_id))
                return True

    # ------------------------------------------------------------------
    # 站点 CRUD
    # ------------------------------------------------------------------

    def get_all_stations(self, active_only=True):
        """获取所有站点"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    if active_only:
                        cur.execute(
                            "SELECT id, name, campus, address, longitude, latitude, "
                            "phone, description, is_active "
                            "FROM stations WHERE is_active = TRUE ORDER BY id")
                    else:
                        cur.execute(
                            "SELECT id, name, campus, address, longitude, latitude, "
                            "phone, description, is_active "
                            "FROM stations ORDER BY id")
                    rows = cur.fetchall()
                    cols = ['id', 'name', 'campus', 'address', 'longitude', 'latitude',
                            'phone', 'description', 'is_active']
                    return [dict(zip(cols, row)) for row in rows]
        except Exception as e:
            print(f"查询站点列表失败: {e}")
            return []

    def get_station_by_id(self, station_id):
        """获取单个站点信息"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT id, name, campus, address, longitude, latitude, "
                        "phone, description, is_active "
                        "FROM stations WHERE id = %s", (station_id,))
                    row = cur.fetchone()
                    if not row:
                        return None
                    cols = ['id', 'name', 'campus', 'address', 'longitude', 'latitude',
                            'phone', 'description', 'is_active']
                    return dict(zip(cols, row))
        except Exception as e:
            print(f"查询站点失败: {e}")
            return None

    def create_station(self, name, campus, address, longitude, latitude,
                       phone=None, description=None):
        """创建新站点"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO stations (name, campus, address, longitude, latitude, phone, description) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (name, campus, address, longitude, latitude, phone, description))
                return cur.lastrowid

    def update_station(self, station_id, **kwargs):
        """更新站点信息"""
        allowed = ['name', 'campus', 'address', 'longitude', 'latitude',
                   'phone', 'description', 'is_active']
        updates = {k: v for k, v in kwargs.items() if k in allowed}
        if not updates:
            return
        with self.txn() as conn:
            with conn.cursor() as cur:
                set_clause = ', '.join(f"`{k}` = %s" for k in updates)
                values = list(updates.values()) + [station_id]
                cur.execute(f"UPDATE stations SET {set_clause} WHERE id = %s", values)

    # ------------------------------------------------------------------
    # 管理者
    # ------------------------------------------------------------------

    def get_station_managers(self, station_id):
        """获取某站点的所有管理者"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT u.uid, u.username FROM station_managers sm "
                        "JOIN user u ON sm.uid = u.uid "
                        "WHERE sm.station_id = %s", (station_id,))
                    rows = cur.fetchall()
                    return [{'uid': row[0], 'username': row[1]} for row in rows]
        except Exception as e:
            print(f"查询站点管理者失败: {e}")
            return []

    def get_managed_stations(self, uid):
        """获取某用户管理的所有站点"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT s.id, s.name, s.campus, s.address "
                        "FROM station_managers sm "
                        "JOIN stations s ON sm.station_id = s.id "
                        "WHERE sm.uid = %s AND s.is_active = TRUE", (uid,))
                    rows = cur.fetchall()
                    cols = ['id', 'name', 'campus', 'address']
                    return [dict(zip(cols, row)) for row in rows]
        except Exception as e:
            print(f"查询管理站点失败: {e}")
            return []

    def add_manager(self, station_id, uid):
        """添加站点管理者（幂等）"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT IGNORE INTO station_managers (station_id, uid) VALUES (%s, %s)",
                    (station_id, uid))
                return cur.rowcount > 0

    def remove_manager(self, station_id, uid):
        """移除站点管理者"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM station_managers WHERE station_id = %s AND uid = %s",
                    (station_id, uid))

    def is_station_manager(self, uid, station_id):
        """检查用户是否为指定站点的管理者"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT 1 FROM station_managers WHERE station_id = %s AND uid = %s",
                        (station_id, uid))
                    return cur.fetchone() is not None
        except Exception as e:
            print(f"检查站点管理权限失败: {e}")
            return False

    # ------------------------------------------------------------------
    # 站点物品管理
    # ------------------------------------------------------------------

    def get_station_items(self, station_id, status=None, limit=20, offset=0):
        """获取站点物品列表，可按 station_status 筛选"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    if status:
                        cur.execute(
                            "SELECT f.found_id, f.finder_uid, u.username AS finder_name, "
                            "f.found_time, f.found_location, f.description, "
                            "f.status, f.station_status, f.handover_action, "
                            "f.station_received_at, f.create_time "
                            "FROM found_item f "
                            "JOIN user u ON f.finder_uid = u.uid "
                            "WHERE f.station_id = %s AND f.station_status = %s "
                            "ORDER BY f.create_time DESC "
                            "LIMIT %s OFFSET %s",
                            (station_id, status, limit, offset))
                    else:
                        cur.execute(
                            "SELECT f.found_id, f.finder_uid, u.username AS finder_name, "
                            "f.found_time, f.found_location, f.description, "
                            "f.status, f.station_status, f.handover_action, "
                            "f.station_received_at, f.create_time "
                            "FROM found_item f "
                            "JOIN user u ON f.finder_uid = u.uid "
                            "WHERE f.station_id = %s "
                            "ORDER BY f.create_time DESC "
                            "LIMIT %s OFFSET %s",
                            (station_id, limit, offset))
                    rows = cur.fetchall()
                    cols = ['found_id', 'finder_uid', 'finder_name', 'found_time',
                            'found_location', 'description', 'status', 'station_status',
                            'handover_action', 'station_received_at', 'create_time']
                    return [dict(zip(cols, row)) for row in rows]
        except Exception as e:
            print(f"查询站点物品失败: {e}")
            return []

    def get_station_items_count(self, station_id, status=None):
        """获取站点物品数量"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    if status:
                        cur.execute(
                            "SELECT COUNT(*) FROM found_item "
                            "WHERE station_id = %s AND station_status = %s",
                            (station_id, status))
                    else:
                        cur.execute(
                            "SELECT COUNT(*) FROM found_item WHERE station_id = %s",
                            (station_id,))
                    row = cur.fetchone()
                    return row[0] if row else 0
        except Exception as e:
            print(f"查询物品数量失败: {e}")
            return 0

    def search_station_items(self, station_id, keyword="", status=None, limit=20, offset=0):
        """搜索站点物品（关键词匹配描述）"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    base = ("SELECT f.found_id, f.finder_uid, u.username AS finder_name, "
                            "f.found_time, f.found_location, f.description, "
                            "f.status, f.station_status, f.handover_action, "
                            "f.station_received_at, f.create_time "
                            "FROM found_item f "
                            "JOIN user u ON f.finder_uid = u.uid "
                            "WHERE f.station_id = %s")
                    params = [station_id]
                    if status:
                        base += " AND f.station_status = %s"
                        params.append(status)
                    if keyword:
                        base += " AND f.description LIKE %s"
                        params.append(f"%{keyword}%")
                    base += " ORDER BY f.create_time DESC LIMIT %s OFFSET %s"
                    params.extend([limit, offset])
                    cur.execute(base, params)
                    rows = cur.fetchall()
                    cols = ['found_id', 'finder_uid', 'finder_name', 'found_time',
                            'found_location', 'description', 'status', 'station_status',
                            'handover_action', 'station_received_at', 'create_time']
                    return [dict(zip(cols, row)) for row in rows]
        except Exception as e:
            print(f"搜索站点物品失败: {e}")
            return []

    def search_station_items_count(self, station_id, keyword="", status=None):
        """搜索站点物品数量"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    base = "SELECT COUNT(*) FROM found_item WHERE station_id = %s"
                    params = [station_id]
                    if status:
                        base += " AND station_status = %s"
                        params.append(status)
                    if keyword:
                        base += " AND description LIKE %s"
                        params.append(f"%{keyword}%")
                    cur.execute(base, params)
                    row = cur.fetchone()
                    return row[0] if row else 0
        except Exception as e:
            print(f"搜索物品数量失败: {e}")
            return 0

    def get_station_item_detail(self, found_id):
        """获取站点端物品详情（含发现者信息）"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT f.*, u.username AS finder_name "
                        "FROM found_item f "
                        "JOIN user u ON f.finder_uid = u.uid "
                        "WHERE f.found_id = %s", (found_id,))
                    row = cur.fetchone()
                    if not row:
                        return None
                    cols = [desc[0] for desc in cur.description]
                    return dict(zip(cols, row))
        except Exception as e:
            print(f"查询物品详情失败: {e}")
            return None

    def receive_item(self, found_id, station_id, operator_uid):
        """确认接收物品: pending_review → available，同时奖励发现者 +20 积分"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT station_id, station_status, finder_uid FROM found_item "
                    "WHERE found_id = %s FOR UPDATE", (found_id,))
                row = cur.fetchone()
                if not row:
                    raise ValueError("物品不存在")
                item_station_id = row['station_id'] if hasattr(row, 'keys') else row[0]
                current_status = row['station_status'] if hasattr(row, 'keys') else row[1]
                finder_uid = row['finder_uid'] if hasattr(row, 'keys') else row[2]
                if item_station_id != station_id:
                    raise ValueError("物品不属于此站点")
                if current_status != 'pending_review':
                    raise ValueError(f"物品状态为 {current_status}，无法确认接收")

                cur.execute(
                    "UPDATE found_item SET station_status = 'available', "
                    "station_received_at = NOW(), station_confirmed_by = %s "
                    "WHERE found_id = %s",
                    (operator_uid, found_id))

                # 奖励发现者 +20 积分（线下站点管理员确认入库）
                if finder_uid:
                    self._change_user_stat(finder_uid, "credit_score", 20, conn)
                    self._insert_credit_log(finder_uid, 20, "station_confirm",
                                            "物品送达线下站点并确认入库", found_id, conn)
                    print(f"站点确认入库 found_id={found_id}，发现者 uid={finder_uid} 积分+20")

                # 记录日志
                cur.execute(
                    "INSERT INTO station_item_log (found_id, station_id, operator_uid, action) "
                    "VALUES (%s, %s, %s, 'received')",
                    (found_id, station_id, operator_uid))

    def release_item(self, found_id, station_id, operator_uid, detail=None):
        """确认发放/领取物品: available → claimed"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT station_id, station_status FROM found_item "
                    "WHERE found_id = %s FOR UPDATE", (found_id,))
                row = cur.fetchone()
                if not row:
                    raise ValueError("物品不存在")
                item_station_id, current_status = row
                if item_station_id != station_id:
                    raise ValueError("物品不属于此站点")
                if current_status != 'available':
                    raise ValueError(f"物品状态为 {current_status}，无法确认领取")

                cur.execute(
                    "UPDATE found_item SET station_status = 'claimed', status = 'claimed' "
                    "WHERE found_id = %s", (found_id,))

                cur.execute(
                    "INSERT INTO station_item_log (found_id, station_id, operator_uid, action, detail) "
                    "VALUES (%s, %s, %s, 'released', %s)",
                    (found_id, station_id, operator_uid, detail or '确认领取'))

    def reject_item(self, found_id, station_id, operator_uid, reason):
        """退回物品: pending_review → NULL（物品未实际到达站点）"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT station_id, station_status FROM found_item "
                    "WHERE found_id = %s FOR UPDATE", (found_id,))
                row = cur.fetchone()
                if not row:
                    raise ValueError("物品不存在")
                item_station_id, current_status = row
                if item_station_id != station_id:
                    raise ValueError("物品不属于此站点")
                if current_status != 'pending_review':
                    raise ValueError(f"物品状态为 {current_status}，无法退回")

                cur.execute(
                    "UPDATE found_item SET station_status = NULL, station_id = NULL "
                    "WHERE found_id = %s", (found_id,))

                cur.execute(
                    "INSERT INTO station_item_log (found_id, station_id, operator_uid, action, detail) "
                    "VALUES (%s, %s, %s, 'rejected', %s)",
                    (found_id, station_id, operator_uid, reason))

    def register_item_direct(self, station_id, operator_uid, description, found_location,
                              found_time, finder_uid=None):
        """站点端直接登记物品（路人送到站点，管理者帮忙登记）"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                actual_finder = finder_uid if finder_uid else operator_uid
                cur.execute(
                    "INSERT INTO found_item (finder_uid, found_time, found_location, description, "
                    "status, station_id, handover_action, station_status, "
                    "station_received_at, station_confirmed_by) "
                    "VALUES (%s, %s, %s, %s, 'pending', %s, 'take_to_station', "
                    "'available', NOW(), %s)",
                    (actual_finder, found_time, found_location, description,
                     station_id, operator_uid))
                found_id = cur.lastrowid

                # 直接标记为 available，跳过审核
                cur.execute(
                    "INSERT INTO station_item_log (found_id, station_id, operator_uid, action, detail) "
                    "VALUES (%s, %s, %s, 'received', '站点端直接登记')",
                    (found_id, station_id, operator_uid))
                return found_id

    def add_remark(self, found_id, station_id, operator_uid, detail):
        """添加物品备注"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO station_item_log (found_id, station_id, operator_uid, action, detail) "
                    "VALUES (%s, %s, %s, 'remarked', %s)",
                    (found_id, station_id, operator_uid, detail))

    # ------------------------------------------------------------------
    # 日志
    # ------------------------------------------------------------------

    def get_item_logs(self, found_id):
        """获取某物品的所有操作日志"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT l.id, l.action, l.detail, l.created_at, u.username "
                        "FROM station_item_log l "
                        "JOIN user u ON l.operator_uid = u.uid "
                        "WHERE l.found_id = %s "
                        "ORDER BY l.created_at ASC", (found_id,))
                    rows = cur.fetchall()
                    cols = ['id', 'action', 'detail', 'created_at', 'operator_name']
                    return [dict(zip(cols, row)) for row in rows]
        except Exception as e:
            print(f"查询操作日志失败: {e}")
            return []

    def get_station_logs(self, station_id, limit=50, offset=0):
        """获取站点操作日志分页列表"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT l.id, l.found_id, l.action, l.detail, l.created_at, u.username "
                        "FROM station_item_log l "
                        "JOIN user u ON l.operator_uid = u.uid "
                        "WHERE l.station_id = %s "
                        "ORDER BY l.created_at DESC "
                        "LIMIT %s OFFSET %s",
                        (station_id, limit, offset))
                    rows = cur.fetchall()
                    cols = ['id', 'found_id', 'action', 'detail', 'created_at', 'operator_name']
                    return [dict(zip(cols, row)) for row in rows]
        except Exception as e:
            print(f"查询站点日志失败: {e}")
            return []

    # ------------------------------------------------------------------
    # 统计
    # ------------------------------------------------------------------

    def get_station_stats(self, station_id):
        """获取站点统计数据"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT "
                        "COUNT(*) AS total, "
                        "SUM(CASE WHEN station_status = 'pending_review' THEN 1 ELSE 0 END) AS pending_review, "
                        "SUM(CASE WHEN station_status = 'available' THEN 1 ELSE 0 END) AS available, "
                        "SUM(CASE WHEN station_status = 'claimed' THEN 1 ELSE 0 END) AS claimed "
                        "FROM found_item WHERE station_id = %s", (station_id,))
                    row = cur.fetchone()
                    return {
                        'total': row[0] or 0,
                        'pending_review': row[1] or 0,
                        'available': row[2] or 0,
                        'claimed': row[3] or 0,
                    }
        except Exception as e:
            print(f"查询站点统计失败: {e}")
            return {'total': 0, 'pending_review': 0, 'available': 0, 'claimed': 0}
