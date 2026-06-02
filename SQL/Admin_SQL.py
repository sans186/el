"""
Admin_SQL.py — 系统管理员数据库操作层
"""
from .main import MySQL


class Admin_SQL(MySQL):
    """系统管理员业务"""

    # ------------------------------------------------------------------
    # 系统配置
    # ------------------------------------------------------------------

    def get_all_configs(self, category=None):
        """获取所有系统配置，可按分类筛选"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                if category:
                    cur.execute(
                        "SELECT config_key, config_value, config_type, description, category "
                        "FROM system_config WHERE category = %s ORDER BY id", (category,))
                else:
                    cur.execute(
                        "SELECT config_key, config_value, config_type, description, category "
                        "FROM system_config ORDER BY category, id")
                rows = cur.fetchall()
                cols = ['config_key', 'config_value', 'config_type', 'description', 'category']
                return [dict(zip(cols, row)) for row in rows]
        except Exception as e:
            print(f"查询系统配置失败: {e}")
            return []
        finally:
            if conn:
                conn.close()

    def get_configs_by_category(self):
        """按分类分组返回所有配置"""
        configs = self.get_all_configs()
        result = {}
        for c in configs:
            cat = c['category']
            if cat not in result:
                result[cat] = []
            result[cat].append(c)
        return result

    def get_config(self, key):
        """获取单个配置值（返回原始字符串）"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT config_value, config_type FROM system_config WHERE config_key = %s",
                    (key,))
                row = cur.fetchone()
                return {'value': row[0], 'type': row[1]} if row else None
        except Exception as e:
            print(f"查询配置 {key} 失败: {e}")
            return None
        finally:
            if conn:
                conn.close()

    def set_config(self, key, value):
        """更新单个配置值（不存在则插入）"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO system_config (config_key, config_value) "
                    "VALUES (%s, %s) ON DUPLICATE KEY UPDATE config_value = VALUES(config_value)",
                    (key, str(value)))

    def batch_set_configs(self, configs):
        """批量更新配置，configs = [{'key': '...', 'value': '...'}, ...]"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                for c in configs:
                    cur.execute(
                        "INSERT INTO system_config (config_key, config_value) "
                        "VALUES (%s, %s) ON DUPLICATE KEY UPDATE config_value = VALUES(config_value)",
                        (c['key'], str(c['value'])))

    # ------------------------------------------------------------------
    # 用户管理
    # ------------------------------------------------------------------

    def get_all_users(self, page=1, limit=20, search=None):
        """分页获取用户列表（含角色信息）"""
        offset = (page - 1) * limit
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                if search:
                    search_param = f"%{search}%"
                    cur.execute(
                        "SELECT u.uid, u.username, u.campus, u.credit_score, "
                        "u.goods_on_sale_count, u.goods_sold_count, "
                        "u.handover_success_count, a.phone_number "
                        "FROM user u JOIN account a ON u.uid = a.uid "
                        "WHERE u.username LIKE %s OR a.phone_number LIKE %s "
                        "ORDER BY u.uid DESC LIMIT %s OFFSET %s",
                        (search_param, search_param, limit, offset))
                else:
                    cur.execute(
                        "SELECT u.uid, u.username, u.campus, u.credit_score, "
                        "u.goods_on_sale_count, u.goods_sold_count, "
                        "u.handover_success_count, a.phone_number "
                        "FROM user u JOIN account a ON u.uid = a.uid "
                        "ORDER BY u.uid DESC LIMIT %s OFFSET %s",
                        (limit, offset))
                rows = cur.fetchall()
                cols = ['uid', 'username', 'campus', 'credit_score',
                        'goods_on_sale_count', 'goods_sold_count',
                        'handover_success_count', 'phone_number']
                users = [dict(zip(cols, row)) for row in rows]

                # 批量获取角色
                if users:
                    uids = [u['uid'] for u in users]
                    placeholders = ','.join(['%s'] * len(uids))
                    cur.execute(
                        f"SELECT ur.uid, r.name FROM user_roles ur "
                        f"JOIN roles r ON ur.role_id = r.id "
                        f"WHERE ur.uid IN ({placeholders})", uids)
                    role_map = {}
                    for row in cur.fetchall():
                        role_map.setdefault(row[0], []).append(row[1])
                    for u in users:
                        u['roles'] = role_map.get(u['uid'], [])

                return users
        except Exception as e:
            print(f"查询用户列表失败: {e}")
            return []
        finally:
            if conn:
                conn.close()

    def get_user_count(self, search=None):
        """获取用户总数"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                if search:
                    cur.execute(
                        "SELECT COUNT(*) FROM user u JOIN account a ON u.uid = a.uid "
                        "WHERE u.username LIKE %s OR a.phone_number LIKE %s",
                        (f"%{search}%", f"%{search}%"))
                else:
                    cur.execute("SELECT COUNT(*) FROM user")
                row = cur.fetchone()
                return row[0] if row else 0
        except Exception as e:
            print(f"查询用户总数失败: {e}")
            return 0
        finally:
            if conn:
                conn.close()

    def get_user_detail(self, uid):
        """获取用户详情（含角色和管理站点）"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT u.*, a.phone_number FROM user u "
                    "JOIN account a ON u.uid = a.uid WHERE u.uid = %s", (uid,))
                row = cur.fetchone()
                if not row:
                    return None
                cols = [desc[0] for desc in cur.description]
                user = dict(zip(cols, row))

                cur.execute(
                    "SELECT r.name FROM user_roles ur "
                    "JOIN roles r ON ur.role_id = r.id WHERE ur.uid = %s", (uid,))
                user['roles'] = [r[0] for r in cur.fetchall()]

                cur.execute(
                    "SELECT s.id, s.name FROM station_managers sm "
                    "JOIN stations s ON sm.station_id = s.id WHERE sm.uid = %s", (uid,))
                user['managed_stations'] = [{'id': row[0], 'name': row[1]}
                                            for row in cur.fetchall()]

                return user
        except Exception as e:
            print(f"查询用户详情失败: {e}")
            return None
        finally:
            if conn:
                conn.close()

    def assign_role(self, uid, role_name):
        """为用户分配角色"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM roles WHERE name = %s", (role_name,))
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"角色不存在: {role_name}")
                role_id = row[0]
                cur.execute(
                    "INSERT IGNORE INTO user_roles (uid, role_id) VALUES (%s, %s)",
                    (uid, role_id))
                conn.commit()
                return True
        except Exception as e:
            if conn:
                conn.rollback()
            raise
        finally:
            if conn:
                conn.close()

    def revoke_role(self, uid, role_name):
        """撤销用户角色"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE ur FROM user_roles ur "
                    "JOIN roles r ON ur.role_id = r.id "
                    "WHERE ur.uid = %s AND r.name = %s", (uid, role_name))
                conn.commit()
                return cur.rowcount > 0
        except Exception as e:
            if conn:
                conn.rollback()
            raise
        finally:
            if conn:
                conn.close()

    # ------------------------------------------------------------------
    # 反馈管理
    # ------------------------------------------------------------------

    def get_all_feedbacks(self, status=None, page=1, limit=20):
        """分页获取所有反馈"""
        offset = (page - 1) * limit
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                if status:
                    cur.execute(
                        "SELECT f.*, u.username FROM feedback f "
                        "JOIN user u ON f.uid = u.uid "
                        "WHERE f.status = %s ORDER BY f.created_at DESC "
                        "LIMIT %s OFFSET %s",
                        (status, limit, offset))
                else:
                    cur.execute(
                        "SELECT f.*, u.username FROM feedback f "
                        "JOIN user u ON f.uid = u.uid "
                        "ORDER BY f.created_at DESC LIMIT %s OFFSET %s",
                        (limit, offset))
                rows = cur.fetchall()
                cols = [desc[0] for desc in cur.description]
                return [dict(zip(cols, row)) for row in rows]
        except Exception as e:
            print(f"查询反馈列表失败: {e}")
            return []
        finally:
            if conn:
                conn.close()

    def get_feedback_count(self, status=None):
        """获取反馈总数"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                if status:
                    cur.execute("SELECT COUNT(*) FROM feedback WHERE status = %s", (status,))
                else:
                    cur.execute("SELECT COUNT(*) FROM feedback")
                row = cur.fetchone()
                return row[0] if row else 0
        except Exception as e:
            print(f"查询反馈总数失败: {e}")
            return 0
        finally:
            if conn:
                conn.close()

    def update_feedback_status(self, feedback_id, status):
        """更新反馈状态"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE feedback SET status = %s WHERE feedback_id = %s",
                    (status, feedback_id))

    def add_staff_reply(self, feedback_id, uid, content):
        """管理员回复反馈（is_staff=True）"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO feedback_replies (feedback_id, uid, content, is_staff) "
                    "VALUES (%s, %s, %s, TRUE)",
                    (feedback_id, uid, content))
                return cur.lastrowid

    def get_feedback_detail(self, feedback_id):
        """获取反馈详情（含回复）"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT f.*, u.username FROM feedback f "
                    "JOIN user u ON f.uid = u.uid WHERE f.feedback_id = %s",
                    (feedback_id,))
                row = cur.fetchone()
                if not row:
                    return None
                cols = [desc[0] for desc in cur.description]
                fb = dict(zip(cols, row))

                cur.execute(
                    "SELECT r.reply_id, r.uid, r.content, r.is_staff, "
                    "r.created_at, u.username FROM feedback_replies r "
                    "JOIN user u ON r.uid = u.uid "
                    "WHERE r.feedback_id = %s ORDER BY r.created_at ASC",
                    (feedback_id,))
                reply_cols = ['reply_id', 'uid', 'content', 'is_staff',
                              'created_at', 'username']
                fb['replies'] = [dict(zip(reply_cols, r)) for r in cur.fetchall()]

                return fb
        except Exception as e:
            print(f"查询反馈详情失败: {e}")
            return None
        finally:
            if conn:
                conn.close()

    # ------------------------------------------------------------------
    # 系统统计
    # ------------------------------------------------------------------

    def get_system_stats(self):
        """获取系统统计数据"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                stats = {}
                cur.execute("SELECT COUNT(*) FROM user")
                stats['total_users'] = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM goods WHERE status = 'on_sale'")
                stats['total_goods'] = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM found_item")
                stats['total_found'] = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM lost_item WHERE status = 'searching'")
                stats['total_lost'] = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM found_item WHERE status = 'claimed'")
                stats['total_handovers'] = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM feedback WHERE status = 'pending'")
                stats['pending_feedbacks'] = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM stations WHERE is_active = TRUE")
                stats['total_stations'] = cur.fetchone()[0]
                return stats
        except Exception as e:
            print(f"查询系统统计失败: {e}")
            return {}
        finally:
            if conn:
                conn.close()
