"""
remote_mysql.py — API 网关数据库访问层

替换 pymysql 直连，所有 SQL 操作通过远程 API 网关完成。

注意：API 模式下每条 SQL 语句均为独立 HTTP 请求，无法保证多条写操作的事务原子性。
      涉及多步写操作的方法（如 confirm_claim_request、report_found_item 等）
      在迁移后将变为多条独立请求，任一步骤失败不会回滚已执行的步骤。
"""
import os
import requests
from contextlib import contextmanager
from .SQL_config import API_CONFIG, TABLES,UPGRADE_STATEMENTS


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
        """支持 for ... in row 和 zip/dict 等迭代操作"""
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


class Cursor:
    """模拟 pymysql Cursor，支持上下文管理器。"""

    __slots__ = ('_api', '_data', 'rowcount', 'lastrowid')

    def __init__(self, api_executor):
        self._api = api_executor
        self._data = []
        self.rowcount = 0
        self.lastrowid = 0

    def execute(self, sql, args=None):
        sql_stripped = sql.strip()
        upper = sql_stripped.upper()
        is_query = upper.startswith(('SELECT', 'SHOW', 'DESCRIBE', 'EXPLAIN'))

        if is_query:
            result = self._api('/api/query', sql, args)
            raw_rows = result.get('data', [])
            if raw_rows:
                columns = list(raw_rows[0].keys())
                self._data = [
                    Row(columns, [row[col] for col in columns])
                    for row in raw_rows
                ]
            else:
                self._data = []
            self.rowcount = result.get('row_count', len(self._data))
            self.lastrowid = 0
        else:
            result = self._api('/api/execute', sql, args)
            self._data = []
            self.rowcount = result.get('row_count', 0)
            self.lastrowid = result.get('lastrowid') or result.get('insert_id', 0)

        return self.rowcount

    def fetchone(self):
        if self._data:
            return self._data.pop(0)
        return None

    def fetchall(self):
        rows = self._data[:]
        self._data.clear()
        return rows

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass


class Connection:
    """模拟 pymysql Connection，支持上下文管理器。"""

    __slots__ = ('_api',)

    def __init__(self, api_executor):
        self._api = api_executor

    def cursor(self):
        return Cursor(self._api)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass


class MySQL:
    """基础设施基类 —— 通过远程 API 网关访问数据库。

    接口与 main.MySQL 完全兼容，所有业务子类无需任何代码改动。
    """

    def __init__(self):
        self._api_url = API_CONFIG['url']
        self._api_key = API_CONFIG['key']

    # -------------------- 内部：HTTP 请求 --------------------

    def _api_call(self, endpoint, sql, args=None):
        """向 API 网关发送请求并返回解析后的 JSON 数据。"""
        url = f"{self._api_url}{endpoint}"
        headers = {
            'Content-Type': 'application/json',
            'X-API-Key': self._api_key,
        }
        body = {'sql': sql, 'params': args if args is not None else []}

        # 注释掉所有调试打印
        # if os.environ.get('DEBUG_SQL', 'false').lower() == 'true':
        #     print(f"[API] {endpoint} → {sql[:100]}...")

        try:
            resp = requests.post(url, json=body, headers=headers, timeout=10)
            resp.raise_for_status()
            data = resp.json()
        except requests.exceptions.RequestException as e:
            detail = ""
            try:
                detail = f" | body={resp.text[:500]}"
            except Exception:
                pass
            raise ConnectionError(f"API 网关请求失败 [{endpoint}]: {e}{detail}")
        except ValueError as e:
            raise ConnectionError(f"API 网关返回非 JSON 数据 [{endpoint}]: {e}")

        if not data.get('success'):
            error_msg = data.get('error', '未知错误')
            raise RuntimeError(f"API 网关返回错误 [{endpoint}]: {error_msg}")

        return data

    # -------------------- 连接获取 --------------------

    def connect(self):
        """获取一个 Connection 实例（模拟连接池行为）。"""
        return Connection(self._api_call)

    @contextmanager
    def txn(self):
        """事务上下文管理器 —— 进入时返回 Connection，退出时自动 commit/rollback + 关闭连接。

        API 模式下 commit/rollback 均为空操作，但保持接口兼容。
        """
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
        """API 模式下建表 —— 幂等执行 TABLES 中所有 CREATE TABLE IF NOT EXISTS"""
        for table_name, ddl in TABLES.items():
            try:
                self._api_call('/api/execute', ddl)
                print(f"[create_table] {table_name} 表创建/已存在")
            except Exception as e:
                print(f"[create_table] {table_name} 表创建跳过: {e}")

    def upgrade_db(self):
        """执行数据库升级语句（幂等：已存在的列/表会被安全跳过）。
        在应用启动时调用一次即可，多次调用安全。
        """
        ok = 0
        skip = 0
        for ddl in UPGRADE_STATEMENTS:
            try:
                self._api_call('/api/execute', ddl)
                ok += 1
                print(f"[upgrade] OK: {ddl[:80]}...")
            except Exception as e:
                msg = str(e)
                # 列已存在 / 表已存在 — 正常情况，跳过
                if any(k in msg for k in (
                    'Duplicate column', 'Duplicate key name',
                    'already exists', '1050', '1060', '1061',
                )):
                    skip += 1
                    print(f"[upgrade] SKIP (已存在): {ddl[:80]}")
                else:
                    print(f"[upgrade] FAIL: {e}\n  SQL: {ddl[:120]}")
        print(f"[upgrade] 完成: {ok} 成功, {skip} 跳过")

    def delete_table(self, name):
        raise NotImplementedError("API 模式不支持删表操作，请手动在数据库中执行 DDL")

    # -------------------- 用户统计增减 --------------------

    def _change_user_stat(self, uid, field, delta, conn=None):
        """原子性修改用户统计字段值。

        API 模式下每条请求都是独立的，conn 参数被忽略。
        若调用方通过 conn 参数期望事务共享，该语义在 API 模式下不生效。
        """
        allowed = {
            "lost_posted_count", "found_reported_count", "handover_success_count",
            "goods_on_sale_count", "goods_sold_count", "credit_score"
        }
        if field not in allowed:
            raise ValueError(f"不允许修改的统计字段: {field}")

        if delta >= 0:
            sql = f"UPDATE user SET {field} = {field} + %s WHERE uid = %s"
        else:
            # 负数操作会被 GREATEST 保护不破 0，记录告警便于发现计数器漂移
            print(f"[WARN] 用户统计减少: uid={uid} field={field} delta={delta}")
            sql = f"UPDATE user SET {field} = GREATEST({field} + %s, 0) WHERE uid = %s"

        self._api_call('/api/execute', sql, (delta, uid))

    def _increment_user_stat(self, uid, field, conn=None):
        """+1 快捷方法，保留向后兼容。"""
        self._change_user_stat(uid, field, 1, conn)

    # -------------------- 连接池管理（兼容占位） --------------------

    @staticmethod
    def pool_status():
        return {"size": 0, "idle": 0}

    @staticmethod
    def close_pool():
        pass


# ============================================================
# 全局实例（向后兼容）
# ============================================================
mysql_db = MySQL()
