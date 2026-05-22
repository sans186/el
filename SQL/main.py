import pymysqlpool
from datetime import datetime, timedelta
from .SQL_config import CONNECTION_INFO, TABLES
from src.tools.user_tool import User_tool

# ============================================================
# 全局单例连接池 —— 整个进程共享，避免重复创建
# ============================================================
_pool = pymysqlpool.ConnectionPool(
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
        return self.pool.get_connection()

    # -------------------- 基础管理 --------------------
    def create_table(self):
        """创建所有数据表"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                for table_name, ddl in TABLES.items():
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
