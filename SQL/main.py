import os
from datetime import datetime, timedelta
from .SQL_config import CONNECTION_INFO, TABLES
from src.tools.user_tool import User_tool

USE_SQLITE = os.environ.get("USE_SQLITE", "").lower() == "true"

if USE_SQLITE:
    from .sqlite_backend import SQLitePool
    _pool = SQLitePool(size=5, name="main_pool")
    DictCursor = None  # SQLiteCursor always returns dicts
else:
    import pymysql
    DictCursor = pymysql.cursors.DictCursor

    class SimpleConnectionPool:
        """简单的连接池实现，使用 pymysql"""
        def __init__(self, size=5, name="pool", **kwargs):
            self.size = size
            self.name = name
            self.kwargs = kwargs

        def get_connection(self):
            return pymysql.connect(**self.kwargs)

    _pool = SimpleConnectionPool(
        size=5,
        name="main_pool",
        **CONNECTION_INFO
    )
print("连接池创建成功")


class MySQL:
    """基类：所有 SQL 业务类继承此类，共享全局 _pool。"""

    def __init__(self):
        # 不再创建新池，直接引用全局单例
        self.pool = _pool

    def connect(self):
        """从连接池获取一个连接"""
        try:
            return self.pool.get_connection()
        except Exception as e:
            print(f"数据库连接失败: {e}")
            print("请检查：")
            print("1. MySQL 服务是否已启动")
            print("2. .env 文件中 MYSQL_PASSWORD 是否正确配置")
            print("3. 数据库 'ourproject' 是否存在")
            raise ConnectionError(f"无法连接到数据库: {e}")

    # -------------------- 用户账户管理 --------------------
    def find_account(self, field, value):
        """
        根据指定字段查找用户账户
        field: 'phone_number' 或 'uid'
        value: 对应的值
        返回: 用户对象（包含 uid, phone_number, password, answer 等字段）或 None
        """
        allowed_fields = ['phone_number', 'uid']
        if field not in allowed_fields:
            raise ValueError(f"不允许的查询字段: {field}")
        
        conn = None
        try:
            conn = self.connect()
            with conn.cursor(DictCursor) as cur:
                cur.execute(
                    f"SELECT * FROM account WHERE {field} = %s",
                    (value,)
                )
                result = cur.fetchone()
                if result:
                    # 将字典转换为简单对象，方便访问属性
                    class Account:
                        def __init__(self, data):
                            for key, val in data.items():
                                setattr(self, key, val)
                    return Account(result)
                return None
        except Exception as e:
            print(f"查询用户失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def create_account(self, phone_number, hashed_password, hashed_answer):
        """
        创建新用户账户
        返回: 新用户的 uid
        """
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO account (phone_number, password, answer) VALUES (%s, %s, %s)",
                    (phone_number, hashed_password, hashed_answer)
                )
                uid = cur.lastrowid
                conn.commit()
                print(f"用户 {uid} 注册成功")
                return uid
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"用户注册失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    # -------------------- 基础管理 --------------------
    def create_table(self):
        """创建所有数据表"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                for table_name, ddl in TABLES.items():
                    if USE_SQLITE:
                        import re as _re
                        ddl = ddl.replace("ENGINE=InnoDB DEFAULT CHARSET=utf8mb4", "")
                        ddl = ddl.replace("AUTO_INCREMENT", "")
                        ddl = ddl.replace("ON UPDATE CURRENT_TIMESTAMP", "")
                        # UNIQUE KEY name (cols) → UNIQUE (cols)
                        ddl = _re.sub(r'UNIQUE KEY \w+ \(', 'UNIQUE (', ddl)
                        # 移除 COMMENT 'xxx' 注释
                        ddl = _re.sub(r"COMMENT\s+'[^']*'", "", ddl)
                    cur.execute(ddl)
                    print(f"{table_name} 表创建成功")
                conn.commit()
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"表创建失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def delete_table(self, name):
        """删除指定表（测试用）"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(f"DROP TABLE IF EXISTS {name}")
                print(f"{name} 表删除成功")
                conn.commit()
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"{name} 表删除失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    # -------------------- 用户统计增减（通用） --------------------
    def _change_user_stat(self, uid, field, delta, conn=None):
        """
        原子性修改用户统计字段值（支持正负 delta）。
        field: lost_posted_count, found_reported_count, handover_success_count,
               goods_on_sale_count, goods_sold_count, credit_score 等
        当 conn 由外部传入时，不提交事务（由调用方统一提交）。
        """
        allowed = [
            "lost_posted_count", "found_reported_count", "handover_success_count",
            "goods_on_sale_count", "goods_sold_count", "credit_score"
        ]
        if field not in allowed:
            raise ValueError(f"不允许修改的统计字段: {field}")
        need_close = False
        if conn is None:
            conn = self.connect()
            need_close = True
        try:
            with conn.cursor() as cur:
                if delta >= 0:
                    cur.execute(
                        f"UPDATE user SET {field} = {field} + %s WHERE uid = %s",
                        (delta, uid)
                    )
                else:
                    cur.execute(
                        f"UPDATE user SET {field} = GREATEST({field} + %s, 0) WHERE uid = %s",
                        (delta, uid)
                    )
            if need_close:
                conn.commit()
        except Exception as e:
            if need_close:
                conn.rollback()
            raise e
        finally:
            if need_close and conn:
                conn.close()

    def _increment_user_stat(self, uid, field, conn=None):
        """
        原子性增加用户统计字段值（+1），保留用于向后兼容。
        推荐新代码直接使用 _change_user_stat。
        """
        self._change_user_stat(uid, field, 1, conn)

    # -------------------- 过期处理 --------------------
    def expire_found_items(self, days=7):
        """
        将超过指定天数仍处于 pending 状态的 found_item 标记为 expired，
        同时将该物品下所有 pending 的认领请求标记为 expired。
        返回 (expired_items, expired_requests) 数量。
        """
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                expiry_date = datetime.now() - timedelta(days=days)

                cur.execute(
                    "UPDATE found_item SET status = 'expired' "
                    "WHERE status = 'pending' AND create_time <= %s",
                    (expiry_date,)
                )
                expired_items = cur.rowcount

                cur.execute(
                    "UPDATE claim_request "
                    "SET status = 'expired' "
                    "WHERE status = 'pending' "
                    "AND found_id IN ("
                    "  SELECT found_id FROM found_item WHERE status = 'expired'"
                    ")",
                )
                expired_requests = cur.rowcount

                conn.commit()
                if expired_items:
                    print(f"过期处理: {expired_items} 个 found_item 标记为 expired, "
                          f"{expired_requests} 个认领请求标记为 expired")
                return expired_items, expired_requests
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"过期处理失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    @staticmethod
    def is_expired(create_time, days=7):
        """检查给定创建时间是否已超过指定天数"""
        return datetime.now() - create_time > timedelta(days=days)

    # -------------------- 商品管理 --------------------
    def add_goods(self, seller_uid, title, description, price):
        """添加商品，同时增加卖家在售商品计数"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO goods (seller_uid, title, description, price) "
                    "VALUES (%s, %s, %s, %s)",
                    (seller_uid, title, description, price)
                )
                goods_id = cur.lastrowid
                self._change_user_stat(seller_uid, "goods_on_sale_count", 1, conn)
                conn.commit()
                print(f"商品 {goods_id} 发布成功")
                return goods_id
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"商品发布失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def update_goods_status(self, goods_id, new_status):
        """
        更新商品状态，同时维护卖家统计：
        - sold: goods_on_sale_count -1, goods_sold_count +1
        - off_shelf: goods_on_sale_count -1
        """
        allowed_status = ["on_sale", "sold", "off_shelf"]
        if new_status not in allowed_status:
            raise ValueError(f"状态值必须为: {allowed_status}")
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT seller_uid, status FROM goods WHERE goods_id = %s",
                    (goods_id,)
                )
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"商品 {goods_id} 不存在")
                seller_uid, old_status = row
                if old_status == new_status:
                    return

                cur.execute(
                    "UPDATE goods SET status = %s WHERE goods_id = %s",
                    (new_status, goods_id)
                )

                if old_status == "on_sale":
                    self._change_user_stat(seller_uid, "goods_on_sale_count", -1, conn)
                if new_status == "sold":
                    self._change_user_stat(seller_uid, "goods_sold_count", 1, conn)
                elif new_status == "on_sale":
                    self._change_user_stat(seller_uid, "goods_on_sale_count", 1, conn)

                conn.commit()
                print(f"商品 {goods_id} 状态更新为 {new_status}")
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"商品状态更新失败: {e}")
            raise
        finally:
            if conn:
                conn.close()


# ============================================================
# 全局实例（仅含基类方法：商品管理、过期处理等）
# 需要子类方法时应实例化对应子类
# ============================================================
mysql_db = MySQL()
