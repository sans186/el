import sqlite3
import os

# SQLite 数据库文件路径
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'dev.db')


class SQLiteCursor:
    """包装 sqlite3 cursor，使其接口兼容 pymysql cursor"""
    def __init__(self, conn):
        self.cur = conn.cursor()

    def execute(self, query, args=None):
        query = query.replace('%s', '?')
        return self.cur.execute(query, args or ())

    def fetchone(self):
        row = self.cur.fetchone()
        return dict(row) if row else None

    def fetchall(self):
        return [dict(row) for row in self.cur.fetchall()]

    @property
    def rowcount(self):
        return self.cur.rowcount

    @property
    def lastrowid(self):
        return self.cur.lastrowid

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class SQLiteConnection:
    """包装 sqlite3 connection，使其接口兼容 pymysql connection"""
    def __init__(self, db_path):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode=WAL")

    def cursor(self, cursor_type=None):
        return SQLiteCursor(self.conn)

    def close(self):
        self.conn.close()

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()


class SQLitePool:
    """模拟连接池接口 — 每次返回新连接（因为调用方会 close）"""
    def __init__(self, size=5, name="pool", db_path=DB_PATH):
        self.db_path = db_path
        self.name = name

    def get_connection(self):
        return SQLiteConnection(self.db_path)
