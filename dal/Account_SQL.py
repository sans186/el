from .main import MySQL
from utils.user_tool import User_tool

class Account:
    __slots__ = ('uid', 'password', 'phone_number', 'answer', 'email')

    def __init__(self, uid, password, phone_number, answer, email):
        self.uid = uid
        self.password = password
        self.phone_number = phone_number
        self.answer = answer
        self.email = email


class Account_SQL(MySQL):
    def __init__(self):
        super().__init__()

    # -------------------- 账户管理 --------------------
    def create_account(self, email, pwd):
        """创建账户（邮箱+密码），自动初始化用户资料和文件目录"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO account(email, password) VALUES (%s, %s)",
                    (email, pwd)
                )
                uid = cur.lastrowid
                if not uid:
                    cur.execute(
                        "SELECT uid FROM account WHERE email = %s",
                        (email,)
                    )
                    row = cur.fetchone()
                    uid = row['uid'] if hasattr(row, 'keys') else row[0] if row else 0
                print(f"账户 {email} 创建成功，uid={uid}")
            self._init_user(uid, conn)
            return uid

    def _init_user(self, uid, conn):
        """内部方法：在已有连接中初始化用户记录和文件系统"""
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO user(uid, username, age, gender, campus) "
                "VALUES (%s, %s, %s, %s, %s)",
                (uid, "用户名", 0, "未设置", 0)
            )
            print(f"用户 {uid} 资料初始化成功")
        tool = User_tool(uid)
        tool.new_user()

    def find_account(self, key, value):
        if key == "uid":
            col = "uid"
        elif key == "phone_number":
            col = "phone_number"
        elif key == "email":
            col = "email"
        else:
            raise ValueError("查询字段只能为 'uid'、'phone_number' 或 'email'")
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT uid, password, phone_number, answer, email FROM account WHERE `{col}` = %s",
                    (value,)
                )
                row = cur.fetchone()
                if row:
                    if hasattr(row, 'keys'):
                        return Account(
                            uid=int(row['uid']),
                            password=row['password'],
                            phone_number=row['phone_number'] or '',
                            answer=row['answer'] or '',
                            email=row['email'] or ''
                        )
                    else:
                        return Account(
                            uid=int(row[0]),
                            password=row[1],
                            phone_number=row[2] or '',
                            answer=row[3] or '',
                            email=row[4] or ''
                        )
                return None

    def find_account_by_login(self, login):
        """自动识别邮箱或手机号登录"""
        import re
        if re.match(r"^1[3-9]\d{9}$", login):
            return self.find_account("phone_number", login)
        elif re.match(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", login):
            return self.find_account("email", login)
        else:
            return None

    def change_pwd(self, uid, new_pwd):
        """修改密码"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE account SET password = %s WHERE uid = %s",
                    (new_pwd, uid)
                )
                print(f"用户 {uid} 的密码已修改")

    def update_phone(self, uid, phone):
        """更新手机号"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE account SET phone_number = %s WHERE uid = %s",
                    (phone, uid)
                )
                print(f"用户 {uid} 的手机号已更新为 {phone}")
