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
        email VARCHAR(255) NOT NULL UNIQUE,
        phone_number VARCHAR(20) DEFAULT NULL UNIQUE,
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
            credit_score INT NOT NULL DEFAULT 500 COMMENT '信用值',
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
            category VARCHAR(50) DEFAULT NULL COMMENT '商品分类',
            brand VARCHAR(100) DEFAULT NULL COMMENT '品牌',
            condition_grade VARCHAR(50) DEFAULT NULL COMMENT '成色',
            colors VARCHAR(255) DEFAULT NULL COMMENT '颜色',
            keywords VARCHAR(500) DEFAULT NULL COMMENT 'AI关键词',
            ai_summary VARCHAR(255) DEFAULT NULL COMMENT 'AI摘要',
            embedding JSON DEFAULT NULL COMMENT '文本向量',
            first_image VARCHAR(500) DEFAULT NULL COMMENT '首图路径',
            INDEX idx_goods_category (category),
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
    "user_claim_found": """
        CREATE TABLE IF NOT EXISTS user_claim_found(
            id INT AUTO_INCREMENT PRIMARY KEY,
            found_id INT NOT NULL COMMENT '招领物品ID',
            claimant_uid INT NOT NULL COMMENT '认领人uid',
            status VARCHAR(50) NOT NULL DEFAULT 'active' COMMENT '认领状态: active(认领中), cancelled(已取消)',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            FOREIGN KEY (found_id) REFERENCES found_item(found_id) ON DELETE CASCADE,
            FOREIGN KEY (claimant_uid) REFERENCES user(uid) ON DELETE CASCADE,
            UNIQUE KEY uk_found_claimant (found_id, claimant_uid)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "user_claim_lost": """
        CREATE TABLE IF NOT EXISTS user_claim_lost(
            id INT AUTO_INCREMENT PRIMARY KEY,
            lost_id INT NOT NULL COMMENT '寻物物品ID',
            finder_uid INT NOT NULL COMMENT '找到者uid',
            status VARCHAR(50) NOT NULL DEFAULT 'active' COMMENT '认领状态: active(认领中), cancelled(已取消)',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            FOREIGN KEY (lost_id) REFERENCES lost_item(lost_id) ON DELETE CASCADE,
            FOREIGN KEY (finder_uid) REFERENCES user(uid) ON DELETE CASCADE,
            UNIQUE KEY uk_lost_finder (lost_id, finder_uid)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "goods_similarity": """
        CREATE TABLE IF NOT EXISTS goods_similarity(
            id INT AUTO_INCREMENT PRIMARY KEY,
            goods_id INT NOT NULL COMMENT '商品ID',
            similar_goods_id INT NOT NULL COMMENT '相似商品ID',
            similarity DECIMAL(5,4) NOT NULL COMMENT '协同相似度 (0~1)',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (goods_id) REFERENCES goods(goods_id) ON DELETE CASCADE,
            FOREIGN KEY (similar_goods_id) REFERENCES goods(goods_id) ON DELETE CASCADE,
            UNIQUE KEY uk_goods_pair (goods_id, similar_goods_id),
            INDEX idx_goods_id (goods_id),
            INDEX idx_similar_goods_id (similar_goods_id)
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
            claimed_by_uid INT DEFAULT NULL COMMENT '直接认领人uid（简化认领流程用，为NULL表示未被认领）',
            claimed_at DATETIME DEFAULT NULL COMMENT '直接认领时间',
            station_id INT DEFAULT NULL COMMENT '关联的线下站点ID',
            handover_action VARCHAR(50) NOT NULL DEFAULT 'keep_in_place' COMMENT 'keep_in_place / take_to_station',
            station_status VARCHAR(50) DEFAULT NULL COMMENT '站点端状态: pending_review, available, claimed',
            station_received_at TIMESTAMP NULL COMMENT '站点确认接收时间',
            station_confirmed_by INT DEFAULT NULL COMMENT '确认接收的管理者uid',
            latitude DECIMAL(10, 7) DEFAULT NULL COMMENT '发现纬度',
            longitude DECIMAL(10, 7) DEFAULT NULL COMMENT '发现经度',
            create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (finder_uid) REFERENCES user(uid) ON DELETE CASCADE,
            INDEX idx_station_id (station_id),
            INDEX idx_station_status (station_status)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "roles": """
        CREATE TABLE IF NOT EXISTS roles(
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(50) NOT NULL UNIQUE COMMENT 'user, station_manager, admin',
            description VARCHAR(255) DEFAULT NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "user_roles": """
        CREATE TABLE IF NOT EXISTS user_roles(
            id INT AUTO_INCREMENT PRIMARY KEY,
            uid INT NOT NULL,
            role_id INT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (uid) REFERENCES user(uid) ON DELETE CASCADE,
            FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE CASCADE,
            UNIQUE KEY uk_uid_role (uid, role_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "stations": """
        CREATE TABLE IF NOT EXISTS stations(
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(255) NOT NULL COMMENT '站点名称',
            campus INT NOT NULL DEFAULT 0 COMMENT '校区: 0=未设置,1=鼓楼,2=仙林,3=苏州,4=浦口',
            address VARCHAR(500) NOT NULL COMMENT '详细地址',
            longitude DOUBLE NOT NULL COMMENT '经度',
            latitude DOUBLE NOT NULL COMMENT '纬度',
            phone VARCHAR(50) DEFAULT NULL COMMENT '联系电话',
            description TEXT COMMENT '站点描述',
            is_active BOOLEAN NOT NULL DEFAULT TRUE COMMENT '是否启用',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "station_managers": """
        CREATE TABLE IF NOT EXISTS station_managers(
            id INT AUTO_INCREMENT PRIMARY KEY,
            station_id INT NOT NULL,
            uid INT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (station_id) REFERENCES stations(id) ON DELETE CASCADE,
            FOREIGN KEY (uid) REFERENCES user(uid) ON DELETE CASCADE,
            UNIQUE KEY uk_station_uid (station_id, uid)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "station_item_log": """
        CREATE TABLE IF NOT EXISTS station_item_log(
            id INT AUTO_INCREMENT PRIMARY KEY,
            found_id INT NOT NULL,
            station_id INT NOT NULL,
            operator_uid INT NOT NULL COMMENT '操作者uid',
            action VARCHAR(50) NOT NULL COMMENT 'received, released, rejected, remarked',
            detail TEXT COMMENT '操作备注',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (found_id) REFERENCES found_item(found_id) ON DELETE CASCADE,
            FOREIGN KEY (station_id) REFERENCES stations(id) ON DELETE CASCADE,
            FOREIGN KEY (operator_uid) REFERENCES user(uid) ON DELETE CASCADE,
            INDEX idx_found_id (found_id),
            INDEX idx_station_id (station_id)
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
            item_id INT NULL COMMENT '关联的失物/发现物ID（直接对话时为NULL）',
            is_pinned TINYINT(1) DEFAULT 0 COMMENT '是否置顶',
            is_deleted TINYINT(1) DEFAULT 0 COMMENT '是否已删除（软删除）',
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
    "system_config": """
        CREATE TABLE IF NOT EXISTS system_config(
            id INT AUTO_INCREMENT PRIMARY KEY,
            config_key VARCHAR(100) NOT NULL UNIQUE COMMENT '配置键',
            config_value TEXT NOT NULL COMMENT '配置值',
            config_type VARCHAR(20) NOT NULL DEFAULT 'string' COMMENT '值类型: string, int, float, bool, json',
            description VARCHAR(255) DEFAULT NULL COMMENT '说明',
            category VARCHAR(50) NOT NULL DEFAULT 'general' COMMENT '分类',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "credit_log": """
        CREATE TABLE IF NOT EXISTS credit_log(
            id INT AUTO_INCREMENT PRIMARY KEY,
            uid INT NOT NULL COMMENT '用户uid',
            points INT NOT NULL COMMENT '积分变动（正值增加，负值减少）',
            action VARCHAR(50) NOT NULL COMMENT '动作类型: publish_found, station_confirm, claim_confirm',
            title VARCHAR(255) NOT NULL COMMENT '变动标题',
            related_id INT DEFAULT NULL COMMENT '关联ID（found_id等）',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (uid) REFERENCES user(uid) ON DELETE CASCADE,
            INDEX idx_credit_uid (uid),
            INDEX idx_credit_created (created_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "search_history": """
        CREATE TABLE IF NOT EXISTS search_history(
            id INT AUTO_INCREMENT PRIMARY KEY,
            uid INT NOT NULL COMMENT '用户uid',
            keyword VARCHAR(255) NOT NULL COMMENT '搜索关键词',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '搜索时间',
            INDEX idx_search_history_uid (uid),
            INDEX idx_search_history_created (created_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "match_result": """
        CREATE TABLE IF NOT EXISTS match_result(
            id INT AUTO_INCREMENT PRIMARY KEY,
            lost_id INT NOT NULL COMMENT '寻物物品ID',
            found_id INT NOT NULL COMMENT '招领物品ID',
            similarity_score DECIMAL(5,4) NOT NULL COMMENT '相似度得分 (0~1)',
            match_details JSON DEFAULT NULL COMMENT '匹配详情JSON',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            FOREIGN KEY (lost_id) REFERENCES lost_item(lost_id) ON DELETE CASCADE,
            FOREIGN KEY (found_id) REFERENCES found_item(found_id) ON DELETE CASCADE,
            UNIQUE KEY uk_lost_found (lost_id, found_id),
            INDEX idx_lost_id (lost_id),
            INDEX idx_found_id (found_id),
            INDEX idx_create_time (created_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "recommend_log": """
        CREATE TABLE IF NOT EXISTS recommend_log(
            id INT AUTO_INCREMENT PRIMARY KEY,
            uid INT NOT NULL COMMENT '用户uid',
            goods_id INT NOT NULL COMMENT '商品id',
            position INT NOT NULL COMMENT '推荐位置',
            score DECIMAL(10,4) DEFAULT NULL COMMENT '推荐分数',
            is_clicked TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否点击',
            clicked_at DATETIME DEFAULT NULL COMMENT '点击时间',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
            INDEX idx_uid_goods (uid, goods_id),
            INDEX idx_created_at (created_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "user_goods_log": """
        CREATE TABLE IF NOT EXISTS user_goods_log(
            id INT AUTO_INCREMENT PRIMARY KEY,
            uid INT NOT NULL COMMENT '用户uid',
            goods_id INT NOT NULL COMMENT '商品id',
            action VARCHAR(50) NOT NULL COMMENT '行为: view, click, want',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (uid) REFERENCES user(uid) ON DELETE CASCADE,
            FOREIGN KEY (goods_id) REFERENCES goods(goods_id) ON DELETE CASCADE,
            INDEX idx_uid (uid),
            INDEX idx_goods_id (goods_id)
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
- credit_score            : 信用值，默认 500，根据行为增减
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
- found_id          : 主键，自增
- finder_uid        : 发现者（捡到者）uid，外键关联 user(uid)
- found_time        : 发现失物的时间
- found_location    : 发现地点
- description       : 物品外观、特征等描述
- status            : 状态，pending(待认领)、claimed(已认领)、expired(已过期)
- claimed_by_uid    : 直接认领人 uid（NULL=未被认领）。当前代码通过 claim_request 表实现，此列为可选优化
- claimed_at        : 直接认领时间
- station_id        : 关联的线下站点ID（NULL表示未送往站点）
- handover_action   : keep_in_place(留在原地) / take_to_station(送去站点)
- station_status    : 站点端状态 pending_review(待审核) / available(可领取) / claimed(已领取)
- station_received_at : 站点确认接收时间
- station_confirmed_by : 确认接收的管理者uid
- create_time       : 记录创建时间，默认当前时间戳
"""

"""
roles 角色表：定义系统角色
- id          : 主键，自增
- name        : 角色名称 user / station_manager / admin
- description : 角色描述
"""

"""
user_roles 用户角色关联表：用户与角色的多对多关系
- id      : 主键，自增
- uid     : 用户uid
- role_id : 角色id
"""

"""
stations 线下站点表：失物招领点
- id          : 主键，自增
- name        : 站点名称
- campus      : 所属校区 0=未设置,1=鼓楼,2=仙林,3=苏州,4=浦口
- address     : 详细地址
- longitude   : 经度
- latitude    : 纬度
- phone       : 联系电话
- description : 站点描述/备注
- is_active   : 是否启用
"""

"""
station_managers 站点管理者关联表
- id         : 主键，自增
- station_id : 站点id
- uid        : 用户uid
"""

"""
station_item_log 站点物品操作日志
- id           : 主键，自增
- found_id     : 关联的found_item
- station_id   : 关联的站点
- operator_uid : 操作者uid
- action       : received(接收) / released(发放) / rejected(退回) / remarked(备注)
- detail       : 操作备注
- created_at   : 操作时间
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

"""
match_result 匹配结果表：lost_item 与 found_item 的 AI 相似度匹配结果
- id              : 主键，自增
- lost_id         : 寻物物品 ID，外键关联 lost_item(lost_id)
- found_id        : 招领物品 ID，外键关联 found_item(found_id)
- similarity_score: 相似度得分 (0~1)
- match_details   : 匹配详情 JSON
- created_at      : 记录创建时间
- updated_at      : 最后更新时间
- 约束            : (lost_id, found_id) 唯一，同一配对不重复
"""

"""
recommend_log 推荐日志表：首页商品推荐曝光与点击记录
- id         : 主键，自增
- uid        : 用户 uid
- goods_id   : 商品 id
- position   : 推荐列表中的位置
- score      : 推荐分数
- is_clicked : 是否已点击
- clicked_at : 点击时间
- created_at : 记录创建时间
"""

"""
user_goods_log 用户商品行为日志：浏览/点击/想要等行为记录
- id         : 主键，自增
- uid        : 用户 uid
- goods_id   : 商品 id
- action     : 行为类型: view(浏览), click(点击), want(想要)
- created_at : 记录创建时间
"""

# ============================================================
# 数据库升级语句（按版本号排序，幂等执行）
# ============================================================

UPGRADE_STATEMENTS = [
    # --- v1.1 搜索历史表 ---
    """CREATE TABLE IF NOT EXISTS search_history(
        id INT AUTO_INCREMENT PRIMARY KEY,
        uid INT NOT NULL COMMENT '用户uid',
        keyword VARCHAR(255) NOT NULL COMMENT '搜索关键词',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '搜索时间',
        INDEX idx_search_history_uid (uid),
        INDEX idx_search_history_created (created_at)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",

    # --- v2.0 积分日志表 ---
    """CREATE TABLE IF NOT EXISTS credit_log(
        id INT AUTO_INCREMENT PRIMARY KEY,
        uid INT NOT NULL COMMENT '用户uid',
        points INT NOT NULL COMMENT '积分变动（正值增加，负值减少）',
        action VARCHAR(50) NOT NULL COMMENT '动作类型: publish_found, station_confirm, claim_confirm',
        title VARCHAR(255) NOT NULL COMMENT '变动标题',
        related_id INT DEFAULT NULL COMMENT '关联ID（found_id等）',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (uid) REFERENCES user(uid) ON DELETE CASCADE,
        INDEX idx_credit_uid (uid),
        INDEX idx_credit_created (created_at)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",

    # --- v2.1 匹配结果表 ---
    """CREATE TABLE IF NOT EXISTS match_result(
        id INT AUTO_INCREMENT PRIMARY KEY,
        lost_id INT NOT NULL COMMENT '寻物物品ID',
        found_id INT NOT NULL COMMENT '招领物品ID',
        similarity_score DECIMAL(5,4) NOT NULL COMMENT '相似度得分 (0~1)',
        match_details JSON DEFAULT NULL COMMENT '匹配详情JSON',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        FOREIGN KEY (lost_id) REFERENCES lost_item(lost_id) ON DELETE CASCADE,
        FOREIGN KEY (found_id) REFERENCES found_item(found_id) ON DELETE CASCADE,
        UNIQUE KEY uk_lost_found (lost_id, found_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",

    # --- v2.2 推荐日志表 ---
    """CREATE TABLE IF NOT EXISTS recommend_log(
        id INT AUTO_INCREMENT PRIMARY KEY,
        uid INT NOT NULL COMMENT '用户uid',
        goods_id INT NOT NULL COMMENT '商品id',
        position INT NOT NULL COMMENT '推荐位置',
        score DECIMAL(10,4) DEFAULT NULL COMMENT '推荐分数',
        is_clicked TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否点击',
        clicked_at DATETIME DEFAULT NULL COMMENT '点击时间',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
        INDEX idx_uid_goods (uid, goods_id),
        INDEX idx_created_at (created_at)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",

    # --- v2.3 用户商品行为日志表 ---
    """CREATE TABLE IF NOT EXISTS user_goods_log(
        id INT AUTO_INCREMENT PRIMARY KEY,
        uid INT NOT NULL COMMENT '用户uid',
        goods_id INT NOT NULL COMMENT '商品id',
        action VARCHAR(50) NOT NULL COMMENT '行为: view, click, want',
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (uid) REFERENCES user(uid) ON DELETE CASCADE,
        FOREIGN KEY (goods_id) REFERENCES goods(goods_id) ON DELETE CASCADE,
        INDEX idx_uid (uid),
        INDEX idx_goods_id (goods_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",

    # --- v2.4 认领记录表（招领） ---
    """CREATE TABLE IF NOT EXISTS user_claim_found(
        id INT AUTO_INCREMENT PRIMARY KEY,
        found_id INT NOT NULL COMMENT '招领物品ID',
        claimant_uid INT NOT NULL COMMENT '认领人uid',
        status VARCHAR(50) NOT NULL DEFAULT 'active' COMMENT '认领状态: active(认领中), cancelled(已取消)',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        FOREIGN KEY (found_id) REFERENCES found_item(found_id) ON DELETE CASCADE,
        FOREIGN KEY (claimant_uid) REFERENCES user(uid) ON DELETE CASCADE,
        UNIQUE KEY uk_found_claimant (found_id, claimant_uid)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",

    # --- v2.5 认领记录表（寻物） ---
    """CREATE TABLE IF NOT EXISTS user_claim_lost(
        id INT AUTO_INCREMENT PRIMARY KEY,
        lost_id INT NOT NULL COMMENT '寻物物品ID',
        finder_uid INT NOT NULL COMMENT '找到者uid',
        status VARCHAR(50) NOT NULL DEFAULT 'active' COMMENT '认领状态: active(认领中), cancelled(已取消)',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        FOREIGN KEY (lost_id) REFERENCES lost_item(lost_id) ON DELETE CASCADE,
        FOREIGN KEY (finder_uid) REFERENCES user(uid) ON DELETE CASCADE,
        UNIQUE KEY uk_lost_finder (lost_id, finder_uid)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",

    # --- v2.6 商品协同相似度表 ---
    """CREATE TABLE IF NOT EXISTS goods_similarity(
        id INT AUTO_INCREMENT PRIMARY KEY,
        goods_id INT NOT NULL COMMENT '商品ID',
        similar_goods_id INT NOT NULL COMMENT '相似商品ID',
        similarity DECIMAL(5,4) NOT NULL COMMENT '协同相似度 (0~1)',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (goods_id) REFERENCES goods(goods_id) ON DELETE CASCADE,
        FOREIGN KEY (similar_goods_id) REFERENCES goods(goods_id) ON DELETE CASCADE,
        UNIQUE KEY uk_goods_pair (goods_id, similar_goods_id),
        INDEX idx_goods_id (goods_id),
        INDEX idx_similar_goods_id (similar_goods_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",

    # --- v3.0 客服会话类型和反馈关联 ---
    """ALTER TABLE conversations ADD COLUMN IF NOT EXISTS type VARCHAR(20) DEFAULT 'item_chat' COMMENT '会话类型: item_chat, support'""",
    """ALTER TABLE conversations ADD COLUMN IF NOT EXISTS feedback_id INT NULL COMMENT '关联的反馈工单ID'""",
]