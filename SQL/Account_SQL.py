from .main import MySQL
from src.tools.user_tool import User_tool


class Account:
    """账户信息对象 —— 支持属性访问。"""
    __slots__ = ('uid', 'password', 'phone_number', 'answer')

    def __init__(self, uid, password, phone_number, answer):
        self.uid = uid
        self.password = password
        self.phone_number = phone_number
        self.answer = answer


class Account_SQL(MySQL):
    """处理账户业务"""
    def __init__(self):
        super().__init__()

    # -------------------- 账户管理 --------------------
    def create_account(self, phone, pwd, ans):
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
                if not uid:
                    # API 模式下 lastrowid 可能为 0，回退查询
                    cur.execute(
                        "SELECT uid FROM account WHERE phone_number = %s",
                        (phone,)
                    )
                    row = cur.fetchone()
                    uid = row['uid'] if row else 0
                print(f"账户 {phone} 创建成功，uid={uid}")
            self._init_user(uid, conn)
            conn.commit()
            return uid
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
                    (uid, "用户名", 0, "未设置", 0)
                )
                print(f"用户 {uid} 资料初始化成功")
            tool = User_tool(uid)
            tool.new_user()
        except Exception as e:
            print(f"用户初始化失败: {e}")
            raise

    def find_account(self, key, value):
        if key == "uid":
            col = "uid"
        elif key == "phone_number":
            col = "phone_number"
        else:
            raise ValueError("查询字段只能为 'uid' 或 'phone_number'")
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT uid, password, phone_number, answer FROM account WHERE `{col}` = %s",
                    (value,)
                )
                row = cur.fetchone()
                if row:
                    return Account(
                        uid=int(row['uid']),
                        password=row['password'],
                        phone_number=row['phone_number'],
                        answer=row['answer']
                    )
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
                cur.execute(
                    "UPDATE account SET password = %s WHERE uid = %s",
                    (new_pwd, uid)
                )
                conn.commit()
                print(f"用户 {uid} 的密码已修改")
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"密码修改失败: {e}")
            raise
        finally:
            if conn:
                conn.close()
