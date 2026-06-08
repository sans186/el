import pymysql
import pymysql.cursors
import threading
import queue
from contextlib import contextmanager
from os import environ as _environ
from dotenv import load_dotenv

load_dotenv()

from .SQL_config import CONNECTION_INFO, TABLES, UPGRADE_STATEMENTS


# ============================================================
# Row 与 DictCursor —— 让 pymysql 返回同时支持 row[0] 和 row['key'] 的行对象
# 与 API 模式 remote_mysql.Row 保持接口兼容
# ============================================================
class Row:
    """结果行 —— 同时支持整数索引 row[0] 和字符串键 row['col'] 访问。"""
    __slots__ = ('_keys', '_values', '_map')

    def __init__(self, keys, values):
        self._keys = tuple(keys)
        self._values = tuple(values)
        self._map = dict(zip(keys, values))

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        if isinstance(key, str):
            return self._map[key]
        raise TypeError(f"Row 索引必须为 int 或 str，不能为 {type(key).__name__}")

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)

    def __repr__(self):
        return f"Row({self._map})"

    def get(self, key, default=None):
        return self._map.get(key, default)

    def keys(self):
        return self._keys

    def values(self):
        return self._values

    def items(self):
        return tuple(self._map.items())


class DictCursor(pymysql.cursors.Cursor):
    """自定义 Cursor —— fetchone/fetchall 返回 Row 对象（同时支持索引和键访问）。"""

    def _wrap_row(self, row):
        if row is None:
            return None
        cols = [d[0] for d in self.description]
        return Row(cols, row)

    def fetchone(self):
        row = super().fetchone()
        return self._wrap_row(row)

    def fetchall(self):
        rows = super().fetchall()
        return [self._wrap_row(r) for r in rows]

    def fetchmany(self, size=None):
        rows = super().fetchmany(size)
        return [self._wrap_row(r) for r in rows]

# ============================================================
# 连接池配置（可通过环境变量覆盖）
# ============================================================
POOL_MIN = int(_environ.get("MYSQL_POOL_MIN", 3))
POOL_MAX = int(_environ.get("MYSQL_POOL_MAX", 15))
POOL_TIMEOUT = int(_environ.get("MYSQL_POOL_TIMEOUT", 10))


class _ConnectionProxy:
    """连接代理 —— close() 归还连接池而非真正关闭，其余调用透传到真实连接。

    归还前强制回滚未提交事务，确保下一个使用者拿到干净的连接。
    """
    __slots__ = ('_conn', '_pool')

    def __init__(self, conn, pool):
        self._conn = conn
        self._pool = pool

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        try:
            self._conn.rollback()
        except Exception:
            pass
        self._pool.put(self._conn)


class ConnectionPool:
    """线程安全的数据库连接池 —— 单例。"""
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if hasattr(self, '_ready'):
            return
        self._ready = True
        self._queue = queue.Queue(maxsize=POOL_MAX)
        self._size = 0
        self._size_lock = threading.Lock()
        self._config = {
            'host': CONNECTION_INFO['host'],
            'port': CONNECTION_INFO['port'],
            'user': CONNECTION_INFO['user'],
            'password': CONNECTION_INFO['password'],
            'database': CONNECTION_INFO['database'],
            'charset': CONNECTION_INFO.get('charset', 'utf8mb4'),
            'connect_timeout': 5,
            'read_timeout': 30,
            'write_timeout': 30,
            'autocommit': False,
            'cursorclass': DictCursor,
            'init_command': "SET time_zone='+08:00', sql_mode='STRICT_TRANS_TABLES,NO_ENGINE_SUBSTITUTION'",
        }
        # API 网关模式下跳过预创建，连接在 get() 时按需创建

    def _create(self):
        return pymysql.connect(**self._config)

    def _fill(self, n):
        for _ in range(n):
            try:
                self._queue.put_nowait(self._create())
                self._size += 1
            except Exception as e:
                print(f"[连接池] 预创建失败: {e}")

    def get(self):
        """获取连接代理，调用者 close() 时自动归还池。"""
        conn = None
        try:
            conn = self._queue.get_nowait()
        except queue.Empty:
            with self._size_lock:
                if self._size < POOL_MAX:
                    conn = self._create()
                    self._size += 1
                else:
                    try:
                        conn = self._queue.get(timeout=POOL_TIMEOUT)
                    except queue.Empty:
                        raise ConnectionError("连接池耗尽，无法在超时时间内获取连接")

        try:
            conn.ping(reconnect=True)
        except Exception:
            try:
                conn.close()
            except Exception:
                pass
            with self._size_lock:
                self._size -= 1
            conn = self._create()
            with self._size_lock:
                self._size += 1

        return _ConnectionProxy(conn, self)

    def put(self, conn):
        """归还连接。"""
        if conn is None:
            return
        try:
            conn.ping(reconnect=True)
            self._queue.put_nowait(conn)
        except Exception:
            with self._size_lock:
                self._size -= 1
            try:
                conn.close()
            except Exception:
                pass

    def close_all(self):
        """清空连接池（通常在应用关闭时调用）。"""
        while True:
            try:
                conn = self._queue.get_nowait()
                try:
                    conn.close()
                except Exception:
                    pass
                self._size -= 1
            except queue.Empty:
                break

    @property
    def size(self):
        return self._size

    @property
    def idle(self):
        return self._queue.qsize()


# ============================================================
# 全局单例连接池
_pool = ConnectionPool()
# ============================================================


class MySQL:
    """基础设施基类 —— 所有 SQL 业务类继承此类，共享全局连接池。

    仅包含：连接获取/归还、建表/删表、用户统计增减等通用能力。
    具体业务方法见各子类：
      - Account_SQL   → 账户管理
      - User_SQL      → 用户资料
      - Find_SQL      → 失物上报 + 过期处理
      - Lost_SQL      → 寻物启事
      - Goods_SQL     → 商品交易
      - Both_find_and_lost → 认领请求
    """

    def __init__(self):
        self.pool = _pool

    def connect(self):
        """从连接池获取一个连接（代理），使用完毕后 close() 即归还。"""
        try:
            return self.pool.get()
        except Exception as e:
            print(f"数据库连接失败: {e}")
            print("请检查：")
            print("1. MySQL 服务是否已启动")
            print("2. .env 文件中 MYSQL_PASSWORD / MYSQL_HOST 是否正确配置")
            print("3. 数据库 'ourproject' 是否存在")
            raise ConnectionError(f"无法连接到数据库: {e}")

    @contextmanager
    def txn(self):
        """事务上下文管理器 —— 自动 commit/rollback + 归还连接。"""
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # -------------------- 表管理 --------------------
    def create_table(self):
        """创建所有数据表（幂等）。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                for table_name, ddl in TABLES.items():
                    cur.execute(ddl)
                    print(f"{table_name} 表创建成功")

    def upgrade_db(self):
        """执行数据库升级语句（幂等：已存在的列/表会被安全跳过）。"""
        ok = 0
        skip = 0
        with self.txn() as conn:
            with conn.cursor() as cur:
                for ddl in UPGRADE_STATEMENTS:
                    try:
                        cur.execute(ddl)
                        ok += 1
                        print(f"[upgrade] OK: {ddl[:80]}...")
                    except Exception as e:
                        msg = str(e)
                        if any(k in msg for k in (
                            'Duplicate column', 'Duplicate key name',
                            'already exists', '1050', '1060', '1061',
                        )):
                            skip += 1
                            print(f"[upgrade] SKIP (已存在): {ddl[:80]}")
                        else:
                            print(f"[upgrade] FAIL: {e}\n  SQL: {ddl[:120]}")
                            raise
        print(f"[upgrade] 完成: {ok} 成功, {skip} 跳过")

    def delete_table(self, name):
        """删除指定表（测试用）。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(f"DROP TABLE IF EXISTS {name}")
                print(f"{name} 表删除成功")

    # -------------------- 用户统计增减（通用） --------------------
    def _change_user_stat(self, uid, field, delta, conn=None):
        """
        原子性修改用户统计字段值。
        conn 由外部传入时不提交（由调用方统一提交）。
        """
        allowed = {
            "lost_posted_count", "found_reported_count", "handover_success_count",
            "goods_on_sale_count", "goods_sold_count", "credit_score"
        }
        if field not in allowed:
            raise ValueError(f"不允许修改的统计字段: {field}")

        # 如果没有传入连接，开启独立事务
        if conn is None:
            with self.txn() as new_conn:
                return self._change_user_stat(uid, field, delta, new_conn)

        # 在已有事务中执行
        with conn.cursor() as cur:
            if delta >= 0:
                cur.execute(
                    f"UPDATE user SET {field} = {field} + %s WHERE uid = %s",
                    (delta, uid)
                )
            else:
                # 读取当前值，若减少后会变负数则记录告警（便于发现计数器漂移）
                cur.execute(f"SELECT {field} FROM user WHERE uid = %s", (uid,))
                row = cur.fetchone()
                current = row[0] if row else 0
                if current + delta < 0:
                    print(f"[WARN] 用户统计异常: uid={uid} field={field} "
                          f"current={current} delta={delta} would go negative, floor to 0")
                cur.execute(
                    f"UPDATE user SET {field} = GREATEST({field} + %s, 0) WHERE uid = %s",
                    (delta, uid)
                )

    def _insert_credit_log(self, uid, points, action, title, related_id=None, conn=None):
        """插入积分变动日志，conn 由外部事务传入时不提交。"""
        if conn is None:
            with self.txn() as new_conn:
                return self._insert_credit_log(uid, points, action, title, related_id, new_conn)

        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO credit_log (uid, points, action, title, related_id) "
                "VALUES (%s, %s, %s, %s, %s)",
                (uid, points, action, title, related_id)
            )

    def _increment_user_stat(self, uid, field, conn=None):
        """+1 快捷方法，保留向后兼容。"""
        self._change_user_stat(uid, field, 1, conn)

    def get_credit_log(self, uid, limit=30, offset=0):
        """获取用户积分变动记录"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, uid, points, action, title, related_id, created_at "
                    "FROM credit_log WHERE uid = %s "
                    "ORDER BY created_at DESC LIMIT %s OFFSET %s",
                    (uid, limit, offset)
                )
                rows = cur.fetchall()
                result = []
                for row in rows:
                    result.append({
                        'id': row[0] if not hasattr(row, 'keys') else row['id'],
                        'uid': row[1] if not hasattr(row, 'keys') else row['uid'],
                        'points': row[2] if not hasattr(row, 'keys') else row['points'],
                        'action': row[3] if not hasattr(row, 'keys') else row['action'],
                        'title': row[4] if not hasattr(row, 'keys') else row['title'],
                        'related_id': row[5] if not hasattr(row, 'keys') else row['related_id'],
                        'created_at': str(row[6]) if not hasattr(row, 'keys') else str(row['created_at']),
                    })
                return result

    def get_total_platform_points(self):
        """获取全平台用户积分总和（用于首页统计展示）"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT SUM(credit_score) FROM user")
                row = cur.fetchone()
                total = row[0] if row else 0
                return total or 0

    # -------------------- 连接池管理 --------------------
    @staticmethod
    def pool_status():
        """返回连接池状态 (size, idle)。"""
        return {"size": _pool.size, "idle": _pool.idle}

    @staticmethod
    def close_pool():
        """关闭连接池所有连接。"""
        _pool.close_all()


# ============================================================
# 全局实例（向后兼容 —— 仅基础设施：建表、连接池管理等）
# 具体业务请使用对应子类
# ============================================================
mysql_db = MySQL()

if __name__ == "__main__":
    mysql_db.create_table()

