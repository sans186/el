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

        # ===============account建表================
        """
        uid INT AUTO_INCREMENT PRIMARY KEY,
        phone_number VARCHAR(20) NOT NULL UNIQUE,
        password VARCHAR(255) NOT NULL,

        answer VARCHAR(255) NOT NULL DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        """
        with self.txn() as conn:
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
                    uid = row['uid'] if hasattr(row, 'keys') else row[0] if row else 0
                print(f"账户 {phone} 创建成功，uid={uid}")
            self._init_user(uid, conn)
            return uid
        # 自动提交 + 归还连接，异常时自动回滚

    def _init_user(self, uid, conn):
        """内部方法：在已有连接中初始化用户记录和文件系统"""
        # ==============user表================
        """
        CREATE TABLE IF NOT EXISTS user(
            uid INT PRIMARY KEY,
            username VARCHAR(255) NOT NULL,
            age INT DEFAULT 0,
            gender VARCHAR(255) DEFAULT '未设置',
            campus INT NOT NULL COMMENT '校区',
            
            lost_posted_count INT NOT NULL DEFAULT 0 COMMENT '发布失物总数',
            found_reported_count INT NOT NULL DEFAULT 0 COMMENT '发现失物总数',
            handover_success_count INT NOT NULL DEFAULT 0 COMMENT '成功移交失物总数',
            goods_on_sale_count INT NOT NULL DEFAULT 0 COMMENT '在卖商品数',
            goods_sold_count INT NOT NULL DEFAULT 0 COMMENT '已卖商品数',
            credit_score INT NOT NULL DEFAULT 100 COMMENT '信用值',
            FOREIGN KEY (uid) REFERENCES account(uid) ON DELETE CASCADE
        """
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
        else:
            raise ValueError("查询字段只能为 'uid' 或 'phone_number'")
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT uid, password, phone_number, answer FROM account WHERE `{col}` = %s",
                    (value,)
                )
                row = cur.fetchone()
                if row:
                    if hasattr(row, 'keys'):
                        uid_val = int(row['uid'])
                        pwd_val = row['password']
                        phone_val = row['phone_number']
                        ans_val = row['answer']
                    else:
                        uid_val = int(row[0])
                        pwd_val = row[1]
                        phone_val = row[2]
                        ans_val = row[3]
                    return Account(
                        uid=uid_val,
                        password=pwd_val,
                        phone_number=phone_val,
                        answer=ans_val
                    )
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