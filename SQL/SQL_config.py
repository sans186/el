from os import environ

# ============================================================
# 远程 API 网关配置（取代 pymysql 直连）
# ============================================================
API_CONFIG = {
    'url': 'http://47.101.196.26:5000',
    'key': 'my_api_key_001'
}

# MySQL 数据库连接配置
# 注意：请确保 MySQL 服务已启动，并修改以下配置为您的实际数据库信息
CONNECTION_INFO = {
    'host': environ.get("MYSQL_HOST"),
    'port': int(environ.get("MYSQL_PORT",3306)),
    'user': "root",
    'password': environ.get("MYSQL_PASSWORD", ""),  # 从环境变量读取，默认为空
    'database': "ourproject",
    'charset': "utf8mb4"
}

TABLES = {
    "account": """
    CREATE TABLE IF NOT EXISTS account(
        uid INT AUTO_INCREMENT PRIMARY KEY,
        phone_number VARCHAR(20) NOT NULL UNIQUE,
        password VARCHAR(255) NOT NULL,
        answer VARCHAR(255) NOT NULL DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "user": """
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
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "goods": """
        CREATE TABLE IF NOT EXISTS goods(
            goods_id INT AUTO_INCREMENT PRIMARY KEY,
            seller_uid INT NOT NULL COMMENT '卖家uid',
            title VARCHAR(255) NOT NULL COMMENT '商品标题',
            description TEXT COMMENT '商品描述',
            price DECIMAL(10,2) NOT NULL COMMENT '售价',
            purchase_price DECIMAL(10,2) DEFAULT NULL COMMENT '买入价格（可选）',
            status VARCHAR(50) NOT NULL DEFAULT 'on_sale' COMMENT '状态: on_sale(在售), sold(已售), off_shelf(下架)',
            likes_count INT NOT NULL DEFAULT 0 COMMENT '想要人数',
            create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '发布时间',
            FOREIGN KEY (seller_uid) REFERENCES user(uid) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "user_wanted_goods": """
        CREATE TABLE IF NOT EXISTS user_wanted_goods(
            id INT AUTO_INCREMENT PRIMARY KEY,
            uid INT NOT NULL COMMENT '用户uid',
            goods_id INT NOT NULL COMMENT '商品id',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '想要时间',
            FOREIGN KEY (uid) REFERENCES user(uid) ON DELETE CASCADE,
            FOREIGN KEY (goods_id) REFERENCES goods(goods_id) ON DELETE CASCADE,
            UNIQUE KEY uk_uid_goods (uid, goods_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "found_item": """
        CREATE TABLE IF NOT EXISTS found_item(
            found_id INT AUTO_INCREMENT PRIMARY KEY,
            finder_uid INT NOT NULL COMMENT '发现者uid',
            found_time DATETIME NOT NULL COMMENT '发现时间',
            found_location VARCHAR(255) NOT NULL COMMENT '发现地点',
            description TEXT NOT NULL COMMENT '物品描述',
            status VARCHAR(50) NOT NULL DEFAULT 'pending' COMMENT '状态: pending(待认领), claimed(已认领), expired(已过期)',
            create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (finder_uid) REFERENCES user(uid) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "lost_item": """
        CREATE TABLE IF NOT EXISTS lost_item(
            lost_id INT AUTO_INCREMENT PRIMARY KEY,
            owner_uid INT NOT NULL COMMENT '失主uid',
            last_seen_time DATETIME NOT NULL COMMENT '最后见到时间',
            last_seen_location VARCHAR(255) NOT NULL COMMENT '最后见到地点',
            description TEXT NOT NULL COMMENT '物品描述',
            status VARCHAR(50) NOT NULL DEFAULT 'searching' COMMENT '状态: searching(寻找中), found(已找到)',
            create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (owner_uid) REFERENCES user(uid) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "feedback": """
        CREATE TABLE IF NOT EXISTS feedback(
            feedback_id INT AUTO_INCREMENT PRIMARY KEY,
            uid INT NOT NULL COMMENT '反馈用户uid',
            title VARCHAR(255) NOT NULL COMMENT '反馈标题',
            content TEXT NOT NULL COMMENT '反馈内容',
            type VARCHAR(50) NOT NULL DEFAULT 'other' COMMENT '反馈类型: bug(问题反馈), suggestion(建议), complaint(投诉), other(其他)',
            status VARCHAR(50) NOT NULL DEFAULT 'pending' COMMENT '处理状态: pending(待处理), processing(处理中), resolved(已解决)',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            FOREIGN KEY (uid) REFERENCES user(uid) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "feedback_replies": """
        CREATE TABLE IF NOT EXISTS feedback_replies(
            reply_id INT AUTO_INCREMENT PRIMARY KEY,
            feedback_id INT NOT NULL COMMENT '关联的反馈ID',
            uid INT NOT NULL COMMENT '回复者uid',
            content TEXT NOT NULL COMMENT '回复内容',
            is_staff BOOLEAN NOT NULL DEFAULT FALSE COMMENT '是否为管理员回复',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (feedback_id) REFERENCES feedback(feedback_id) ON DELETE CASCADE,
            FOREIGN KEY (uid) REFERENCES user(uid) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "conversations": """
        CREATE TABLE IF NOT EXISTS conversations(
            id INT AUTO_INCREMENT PRIMARY KEY,
            item_id INT NOT NULL COMMENT '关联的失物/发现物ID',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "conversation_participants": """
        CREATE TABLE IF NOT EXISTS conversation_participants(
            id INT AUTO_INCREMENT PRIMARY KEY,
            conversation_id INT NOT NULL,
            uid INT NOT NULL,
            UNIQUE KEY uk_conv_uid (conversation_id, uid)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "messages": """
        CREATE TABLE IF NOT EXISTS messages(
            id INT AUTO_INCREMENT PRIMARY KEY,
            conversation_id INT NOT NULL,
            sender_uid INT NOT NULL,
            content TEXT NOT NULL,
            is_read BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (sender_uid) REFERENCES user(uid) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "claim_request": """
        CREATE TABLE IF NOT EXISTS claim_request(
            request_id INT AUTO_INCREMENT PRIMARY KEY,
            owner_uid INT NOT NULL COMMENT '失主uid（发起认领请求者）',
            found_id INT NOT NULL COMMENT '关联的found_item',
            lost_id INT DEFAULT NULL COMMENT '失主关联的lost_item（可选，方便追溯）',
            status VARCHAR(50) NOT NULL DEFAULT 'pending' COMMENT '状态: pending(待确认), confirmed(已确认), rejected(已拒绝), expired(已过期), cancelled(已取消)',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            FOREIGN KEY (owner_uid) REFERENCES user(uid) ON DELETE CASCADE,
            FOREIGN KEY (found_id) REFERENCES found_item(found_id) ON DELETE CASCADE,
            FOREIGN KEY (lost_id) REFERENCES lost_item(lost_id) ON DELETE SET NULL,
            UNIQUE KEY unique_owner_found (owner_uid, found_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
}

# ============================================================
# 数据库表设计说明
# ============================================================

"""
account 表：用户登录账户
- uid         : 主键，自增，用户唯一标识
- password    : 加密后的密码
- phone_number: 手机号，可用于登录或找回密码
- answer      : 密保答案，用于找回密码
"""

"""
user 表：用户个人资料与行为统计
- uid                     : 主键，同时为外键，关联 account(uid)，级联删除
- username                : 用户昵称
- age                     : 年龄
- gender                  : 性别
- campus                  : 校区 1,2,3,4分别鼓楼，仙林，苏州，浦口。0表示未设置
- lost_posted_count       : 发布失物总数（用户发过的寻物启事数量）
- found_reported_count    : 发现失物总数（用户上传捡到物品的次数）
- handover_success_count  : 成功移交失物总数（捡到物品成功归还次数）
- goods_on_sale_count     : 在卖商品数（当前仍为 on_sale 状态的商品数）
- goods_sold_count        : 已卖商品数（历史售出的商品数）
- credit_score            : 信用值，默认 100，根据行为增减
"""

"""
goods 商品表：用户发布的出售商品
- goods_id    : 主键，自增
- seller_uid  : 卖家 uid，外键关联 user(uid)
- title       : 商品标题
- description : 商品描述
- price       : 价格（DECIMAL(10,2)）
- status      : 商品状态，on_sale(在售)、sold(已售)、off_shelf(下架)
- create_time : 发布时间，默认当前时间戳
"""

"""
found_item 发现失物表：用户捡到并上传的失物信息
- found_id      : 主键，自增
- finder_uid    : 发现者（捡到者）uid，外键关联 user(uid)
- found_time    : 发现失物的时间
- found_location: 发现地点
- description   : 物品外观、特征等描述
- status        : 状态，pending(待认领)、claimed(已认领)、expired(已过期)
- create_time   : 记录创建时间，默认当前时间戳
"""

"""
lost_item 发布失物表：用户遗失物品后发布的寻物信息
- lost_id          : 主键，自增
- owner_uid        : 失主 uid，外键关联 user(uid)
- last_seen_time   : 最后一次见到物品的时间
- last_seen_location: 最后一次见到物品的地点
- description      : 物品描述（品牌、颜色、特殊标记等）
- status           : 状态，searching(寻找中)、found(已找到)
- create_time      : 记录创建时间，默认当前时间戳
"""

"""
claim_request 认领请求表：失主对 found_item 发起的认领请求
- request_id  : 主键，自增
- owner_uid   : 发起认领请求的失主 uid
- found_id    : 关联的 found_item
- lost_id     : 可选，失主关联的 lost_item，便于追溯和自动匹配
- status      : pending(待确认)、confirmed(已确认)、rejected(已拒绝)、expired(已过期)、cancelled(已取消)
- created_at  : 请求创建时间
- updated_at  : 最后更新时间
- 约束        : 同一用户对同一 found_item 只能发起一次认领请求 (unique_owner_found)
"""

# ============================================================
# 数据库升级语句（按版本号排序，幂等执行）
# 每条语句的异常会被捕获并忽略（列/表已存在，重复执行安全）
# ============================================================
UPGRADE_STATEMENTS = [
    # v2: 商品表 — 买入价格字段
    "ALTER TABLE goods ADD COLUMN purchase_price DECIMAL(10,2) DEFAULT NULL COMMENT '买入价格（可选）'",
    # v2: 商品表 — 想要人数字段
    "ALTER TABLE goods ADD COLUMN likes_count INT NOT NULL DEFAULT 0 COMMENT '想要人数'",
    # v2: 用户想要商品记录表
    """CREATE TABLE IF NOT EXISTS user_wanted_goods(
        id INT AUTO_INCREMENT PRIMARY KEY,
        uid INT NOT NULL COMMENT '用户uid',
        goods_id INT NOT NULL COMMENT '商品id',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '想要时间',
        FOREIGN KEY (uid) REFERENCES user(uid) ON DELETE CASCADE,
        FOREIGN KEY (goods_id) REFERENCES goods(goods_id) ON DELETE CASCADE,
        UNIQUE KEY uk_uid_goods (uid, goods_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    # v3: 商品表 — AI标签与embedding字段
    "ALTER TABLE goods ADD COLUMN category VARCHAR(50) DEFAULT NULL COMMENT '分类'",
    "ALTER TABLE goods ADD COLUMN brand VARCHAR(100) DEFAULT NULL COMMENT '品牌'",
    "ALTER TABLE goods ADD COLUMN condition_grade VARCHAR(50) DEFAULT NULL COMMENT '成色'",
    "ALTER TABLE goods ADD COLUMN colors VARCHAR(255) DEFAULT NULL COMMENT '颜色，逗号分隔'",
    "ALTER TABLE goods ADD COLUMN keywords VARCHAR(500) DEFAULT NULL COMMENT '搜索关键词，逗号分隔'",
    "ALTER TABLE goods ADD COLUMN ai_summary TEXT DEFAULT NULL COMMENT 'AI 生成的商品描述'",
    "ALTER TABLE goods ADD COLUMN embedding JSON DEFAULT NULL COMMENT '128维特征向量'",
    # v3: 用户行为日志表（预留）
    """CREATE TABLE IF NOT EXISTS user_goods_log(
        id INT AUTO_INCREMENT PRIMARY KEY,
        uid INT NOT NULL,
        goods_id INT NOT NULL,
        action VARCHAR(50) NOT NULL COMMENT 'view, click, want',
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (uid) REFERENCES user(uid) ON DELETE CASCADE,
        FOREIGN KEY (goods_id) REFERENCES goods(goods_id) ON DELETE CASCADE,
        INDEX idx_uid (uid),
        INDEX idx_goods_id (goods_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]
