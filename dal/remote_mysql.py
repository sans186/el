"""
remote_mysql.py — API 网关数据库访问层

替换 pymysql 直连，所有 SQL 操作通过远程 API 网关完成。

注意：API 模式下每条 SQL 语句均为独立 HTTP 请求，无法保证多条写操作的事务原子性。
      涉及多步写操作的方法（如 confirm_claim_request、report_found_item 等）
      在迁移后将变为多条独立请求，任一步骤失败不会回滚已执行的步骤。
"""
import os
import re
import requests
from contextlib import contextmanager
from .SQL_config import API_CONFIG, TABLES, UPGRADE_STATEMENTS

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

    DDL_KEYWORDS = (
        'CREATE', 'ALTER', 'DROP', 'TRUNCATE', 'RENAME',
        'GRANT', 'REVOKE',
    )

    def execute(self, sql, args=None):
        sql_stripped = sql.strip()
        upper = sql_stripped.upper()
        is_query = upper.startswith(('SELECT', 'SHOW', 'DESCRIBE', 'EXPLAIN'))

        if is_query:
            result = self._api('/api/query', sql, args)
            raw_rows = result.get('data', [])
            # 防御：API 网关可能返回非列表数据（如 int），导致下标访问崩溃
            if isinstance(raw_rows, list) and raw_rows:
                try:
                    columns = list(raw_rows[0].keys())
                    self._data = [
                        Row(columns, [row.get(col) for col in columns])
                        for row in raw_rows
                    ]
                except (TypeError, AttributeError) as e:
                    # 行数据格式异常时回退为空列表（例如 raw_rows[0] 不是 dict）
                    print(f"[remote_mysql] 查询结果格式异常: {e}, data={str(raw_rows)[:200]}")
                    self._data = []
            else:
                self._data = []
            self.rowcount = result.get('row_count', len(self._data))
            self.lastrowid = 0
        else:
            if upper.startswith(self.DDL_KEYWORDS):
                raise RuntimeError(
                    f"API 网关模式禁止执行 DDL 操作，请手动在数据库中执行:\n"
                    f"  {sql_stripped[:200]}"
                )
            result = self._api('/api/execute', sql, args)
            self._data = []
            self.rowcount = result.get('row_count', 0)
            # 使用 is not None 而非 or，避免 lastrowid=0 时被当作 falsy 跳过
            lastrowid = result.get('lastrowid')
            if lastrowid is not None and lastrowid > 0:
                self.lastrowid = lastrowid
            else:
                self.lastrowid = result.get('insert_id', 0)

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

    # 常见的非 MySQL 日期格式 → 正则 + 预编译
    _RFC1123_RE = re.compile(
        r'^(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun),\s*\d{1,2}\s+'
        r'(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{4}\s+'
        r'\d{2}:\d{2}:\d{2}\s+GMT$'
    )
    _ISO8601_RE = re.compile(
        r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?$'
    )

    @staticmethod
    def _normalize_date_string(value):
        """将非 MySQL 格式的日期字符串转换为 YYYY-MM-DD HH:MM:SS。

        处理 API 网关可能返回的 RFC 1123 / ISO 8601 等格式，
        确保作为 SQL 参数传回 MySQL 时不被拒绝。
        """
        from datetime import datetime
        import re as _re

        s = value.strip()
        if not s:
            return value

        # 已经是 MySQL DATETIME 格式 (YYYY-MM-DD HH:MM:SS)
        if _re.match(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$', s):
            return value

        # RFC 1123: "Sat, 06 Jun 2026 17:01:00 GMT"
        if MySQL._RFC1123_RE.match(s):
            try:
                dt = datetime.strptime(s, '%a, %d %b %Y %H:%M:%S GMT')
                return dt.strftime('%Y-%m-%d %H:%M:%S')
            except ValueError:
                pass

        # ISO 8601: "2026-06-06T17:01:00" / "2026-06-06T17:01:00.000Z"
        if MySQL._ISO8601_RE.match(s):
            try:
                # 去掉时区后缀，只保留到秒
                clean = _re.sub(r'[+-]\d{2}:\d{2}$', '', s)
                clean = clean.replace('Z', '').replace('T', ' ')
                # 截断到秒（去掉毫秒）
                clean = _re.sub(r'\.\d+', '', clean)
                return clean
            except ValueError:
                pass

        # 其他尝试：dateutil.parser（如果可用）
        try:
            from dateutil.parser import parse as dateutil_parse
            dt = dateutil_parse(s)
            return dt.strftime('%Y-%m-%d %H:%M:%S')
        except (ImportError, ValueError):
            pass

        return value

    @staticmethod
    def _serialize_param(value):
        """将参数值转为 JSON 可序列化类型（datetime → str，并规范化日期字符串）。"""
        from datetime import datetime, date
        if isinstance(value, (datetime, date)):
            return value.strftime('%Y-%m-%d %H:%M:%S')
        if isinstance(value, str):
            return MySQL._normalize_date_string(value)
        return value

    def _api_call(self, endpoint, sql, args=None):
        """向 API 网关发送请求并返回解析后的 JSON 数据。"""
        url = f"{self._api_url}{endpoint}"
        headers = {
            'Content-Type': 'application/json',
            'X-API-Key': self._api_key,
        }
        # 序列化参数，确保 datetime 等对象转为字符串后再 JSON 序列化
        if args is not None:
            args = tuple(self._serialize_param(v) for v in args)
        else:
            args = []
        body = {'sql': sql, 'params': args}

        # 注释掉所有调试打印
        # if os.environ.get('DEBUG_SQL', 'false').lower() == 'true':
        #     print(f"[API] {endpoint} → {sql[:100]}...")

        try:
            resp = requests.post(url, json=body, headers=headers, timeout=2)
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
        except requests.exceptions.Timeout:
            raise ConnectionError(f"API 网关超时 [{endpoint}]，请检查网络或切换为直连模式 (DATABASE_MODE=direct)")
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
        raise NotImplementedError(
            "API 网关模式禁止执行 DDL 操作（CREATE TABLE），请手动在数据库中执行"
        )

    def upgrade_db(self):
        raise NotImplementedError(
            "API 网关模式禁止执行 DDL 操作（ALTER/CREATE INDEX），请手动在数据库中执行"
        )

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

    def _insert_credit_log(self, uid, points, action, title, related_id=None, conn=None):
        """插入积分变动日志。API 模式下 conn 参数被忽略。"""
        sql = ("INSERT INTO credit_log (uid, points, action, title, related_id) "
               "VALUES (%s, %s, %s, %s, %s)")
        self._api_call('/api/execute', sql, (uid, points, action, title, related_id))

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
