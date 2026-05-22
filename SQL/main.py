import pymysqlpool
import sys
import os

# 添加项目根目录到 Python 路径
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

import pymysqlpool
from SQL import SQL_config
from src.tools.user_tool import User_tool

class MySQL:
    def __init__(self):
        self.pool = pymysqlpool.ConnectionPool(
            size=5,
            name="main_pool",
            **SQL_config.CONNECTION_INFO
        )
        print("连接池创建成功")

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
                for table_name, ddl in SQL_config.TABLES.items():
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
    # -------------------- 账户管理 --------------------
    def create_account(self,phone , pwd , ans):
        """创建账户并自动初始化用户资料和文件目录"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO account(phone_number, password, answer) VALUES (%s, %s, %s)",
                    (phone, pwd, ans)
                )
                uid = cur.lastrowid
                print(f"账户 {phone} 创建成功，uid={uid}")
            # 初始化用户资料
            self._init_user(uid, conn)
            conn.commit()
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"账户创建失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def _init_user(self, uid, conn):
        """内部方法：在已有连接中初始化用户记录和文件系统"""
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO user(uid, username, age, gender, campus) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (uid, "用户名", 0, "未设置", "未设置")
                )
                conn.commit()
                print(f"用户 {uid} 资料初始化成功")
            # 创建用户文件目录
            tool = User_tool(uid)
            tool.new_user()
        except Exception as e:
            conn.rollback()
            print(f"用户初始化失败: {e}")
            raise

    def find_account(self, key, value):
        """
        根据字段查找账户，返回(uid, password, phone_number)
        key 必须为 'uid' 或 'phone_number'
        """
        if key not in ("phone_number", "uid"):
            raise ValueError("查询字段只能为 'uid' 或 'phone_number'")
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(f"SELECT uid, password, phone_number FROM account WHERE {key} = %s", (value,))
                row = cur.fetchone()
                if row:
                    return {"uid": row[0], "password": row[1], "phone_number": row[2],"answer": row[3]}
                else:
                    return None
        except Exception as e:
            print(f"账号查找失败: {e}")
            raise
        finally:
            if conn:
                conn.close()
    def change_pwd(self, uid, new_pwd):
        """修改密码"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute("UPDATE account SET password = %s WHERE uid = %s", (new_pwd, uid))
                conn.commit()
                print(f"用户 {uid} 的密码已修改")
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"密码修改失败: {e}")
    # -------------------- 用户资料 --------------------
    def find_user(self, uid):
        """获取用户完整资料"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM user WHERE uid = %s", (uid,))
                return cur.fetchone()
        except Exception as e:
            print(f"用户查找失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def update_user_info(self, uid, key, value):
        """
        更新用户基本字段：username, age, gender, campus
        （其他统计字段请使用专用方法）
        """
        allowed_fields = ["username", "age", "gender", "campus"]
        if key not in allowed_fields:
            raise ValueError(f"仅允许更新 {allowed_fields} 字段")
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(f"UPDATE user SET {key} = %s WHERE uid = %s", (value, uid))
                conn.commit()
                print(f"用户 {uid} 的 {key} 已更新为 {value}")
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"用户资料更新失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def _increment_user_stat(self, uid, field, conn=None):
        """
        原子性增加用户统计字段值，支持外部传入连接以复用事务。
        field: lost_posted_count, found_reported_count, handover_success_count,
               goods_on_sale_count, goods_sold_count, credit_score 等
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
                cur.execute(f"UPDATE user SET {field} = {field} + 1 WHERE uid = %s", (uid,))
                conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            if need_close and conn:
                conn.close()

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
                # 增加在售商品计数
                self._increment_user_stat(seller_uid, "goods_on_sale_count", conn)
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
                # 获取当前状态和卖家
                cur.execute("SELECT seller_uid, status FROM goods WHERE goods_id = %s", (goods_id,))
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"商品 {goods_id} 不存在")
                seller_uid, old_status = row
                if old_status == new_status:
                    return  # 无需变更

                # 更新状态
                cur.execute("UPDATE goods SET status = %s WHERE goods_id = %s", (new_status, goods_id))

                # 维护计数
                if old_status == "on_sale":
                    # 从在售移出
                    cur.execute("UPDATE user SET goods_on_sale_count = GREATEST(goods_on_sale_count - 1, 0) WHERE uid = %s", (seller_uid,))
                if new_status == "sold":
                    cur.execute("UPDATE user SET goods_sold_count = goods_sold_count + 1 WHERE uid = %s", (seller_uid,))
                elif new_status == "on_sale":
                    # 如果从其他状态重新上架
                    cur.execute("UPDATE user SET goods_on_sale_count = goods_on_sale_count + 1 WHERE uid = %s", (seller_uid,))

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

    # -------------------- 失物招领管理 --------------------
    def report_found_item(self, finder_uid, found_time, location, description):
        """捡到失物上报，同时增加 finder 的 found_reported_count"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO found_item (finder_uid, found_time, found_location, description) "
                    "VALUES (%s, %s, %s, %s)",
                    (finder_uid, found_time, location, description)
                )
                found_id = cur.lastrowid
                self._increment_user_stat(finder_uid, "found_reported_count", conn)
                conn.commit()
                print(f"失物招领 {found_id} 已登记")
                return found_id
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"捡到物品登记失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def report_lost_item(self, owner_uid, last_seen_time, location, description):
        """发布寻物启事，同时增加 owner 的 lost_posted_count"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO lost_item (owner_uid, last_seen_time, last_seen_location, description) "
                    "VALUES (%s, %s, %s, %s)",
                    (owner_uid, last_seen_time, location, description)
                )
                lost_id = cur.lastrowid
                self._increment_user_stat(owner_uid, "lost_posted_count", conn)
                conn.commit()
                print(f"寻物启事 {lost_id} 已发布")
                return lost_id
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"寻物启事发布失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def claim_found_item(self, found_id, owner_uid):
        """
        确认失主领取物品：
        - 更新 found_item 状态为 claimed
        - 增加 finder 的 handover_success_count
        """
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute("SELECT finder_uid, status FROM found_item WHERE found_id = %s", (found_id,))
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"失物记录 {found_id} 不存在")
                finder_uid, status = row
                if status == "claimed":
                    raise ValueError("该物品已被认领")
                cur.execute("UPDATE found_item SET status = 'claimed' WHERE found_id = %s", (found_id,))
                self._increment_user_stat(finder_uid, "handover_success_count", conn)
                conn.commit()
                print(f"失物 {found_id} 已标记为认领，归还人 uid={finder_uid}")
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"认领操作失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    # -------------------- 偏好初始化 --------------------
    def init_preference(self):
        """
        初始化系统偏好设置表（如果存在）
        依赖 SQL_config 中的 preferences 字典
        """
        # 注意：原代码中 preferences 并未在 SQL_config 中定义，此处按原逻辑保留，但需确保 SQL_config.preferences 存在
        sql = "INSERT INTO preference(id, name, min_people_number, max_people_number, consistence) VALUES (%s, %s, %s, %s, %s)"
        conn = None
        try:
            conn = self.connect()
            # 假设 SQL_config 中有 preferences 变量，格式如 {"运动": (1, 2, 5, 0.8), ...}
            from SQL_config import preferences
            with conn.cursor() as cur:
                for k, v in preferences.items():
                    data = (v[0], k, v[1], v[2], v[3])
                    cur.execute(sql, data)
                    print(f"{data[1]} 偏好初始化成功")
                conn.commit()
        except ImportError:
            print("未找到 SQL_config.preferences，跳过偏好初始化")
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"偏好初始化失败: {e}")
            raise
        finally:
            if conn:
                conn.close()


mysql_db = MySQL()