from os import environ

# ============================================================
# 远程 API 网关配置（取代 pymysql 直连）
# ============================================================
API_CONFIG = {
    'url': 'http://47.101.196.26:5000',
    'key': 'my_api_key_001'
}

# MySQL 数据库连接配置
CONNECTION_INFO = {
    'host': environ.get("MYSQL_HOST"),
    'port': int(environ.get("MYSQL_PORT", 3306)),
    'user': "root",
    'password': environ.get("MYSQL_PASSWORD", ""),
    'database': "ourproject",
    'charset': "utf8mb4"
}

# admin.py 兼容别名
DB_CONFIG = CONNECTION_INFO

# ============================================================
# 建表语句（按外键依赖顺序排列，可直接用于迁移）
# ============================================================

TABLES = {
    # --- 无依赖的基础表 ---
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
            last_match_view_time DATETIME DEFAULT NULL COMMENT '用户最后一次查看AI匹配页面的时间',
            FOREIGN KEY (uid) REFERENCES account(uid) ON DELETE CASCADE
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

    "roles": """
        CREATE TABLE IF NOT EXISTS roles(
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(50) NOT NULL UNIQUE COMMENT 'user, station_manager, admin',
            description VARCHAR(255) DEFAULT NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,

    # --- 依赖 user 的表 ---
    "found_item": """
        CREATE TABLE IF NOT EXISTS found_item(
            found_id INT AUTO_INCREMENT PRIMARY KEY,
            finder_uid INT NOT NULL COMMENT '发现者uid',
            found_time DATETIME NOT NULL COMMENT '发现时间',
            found_location VARCHAR(255) NOT NULL COMMENT '发现地点',
            description TEXT NOT NULL COMMENT '物品描述',
            status VARCHAR(50) NOT NULL DEFAULT 'pending' COMMENT '状态: pending(待认领), claimed(已认领), expired(已过期)',
            claimed_by_uid INT DEFAULT NULL COMMENT '直接认领人uid',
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

    # --- 依赖 user + roles 的表 ---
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

    # --- 依赖 stations + user 的表 ---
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

    # --- 依赖 found_item + stations + user 的表 ---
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

    # --- 会话相关 ---
    "conversations": """
        CREATE TABLE IF NOT EXISTS conversations(
            id INT AUTO_INCREMENT PRIMARY KEY,
            item_id INT NULL COMMENT '关联的失物/发现物ID（直接对话时为NULL）',
            type VARCHAR(20) DEFAULT 'item_chat' COMMENT '会话类型: item_chat, support',
            feedback_id INT NULL COMMENT '关联的反馈工单ID',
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

    # --- 认领 / 匹配 ---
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

    # --- 反馈 ---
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

    # --- 商品关联 ---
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

    # --- 日志 / 记录 ---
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

    # --- AI 匹配红点 ---
    "user_card_read_status": """
        CREATE TABLE IF NOT EXISTS user_card_read_status(
            id INT AUTO_INCREMENT PRIMARY KEY,
            uid INT NOT NULL COMMENT '用户ID',
            item_type VARCHAR(10) NOT NULL COMMENT '物品类型: lost 或 found',
            item_id INT NOT NULL COMMENT '物品ID (lost_id 或 found_id)',
            read_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '标记已读时间',
            UNIQUE KEY unique_user_card (uid, item_type, item_id),
            INDEX idx_uid (uid)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户单卡片已读状态（独立红点逻辑）'
    """,
}

# ============================================================
# 完整迁移 SQL（按外键依赖顺序，可直接在 MySQL 中执行）
# ============================================================

MIGRATION_SQL = """
-- ============================================================
-- jfoot 项目完整数据库迁移脚本
-- 用法: mysql -u root -p ourproject < migration.sql
-- ============================================================

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- 1. account 用户账户表
""" + TABLES["account"] + """

-- 2. user 用户资料表
""" + TABLES["user"] + """

-- 3. stations 线下站点表
""" + TABLES["stations"] + """

-- 4. roles 角色表
""" + TABLES["roles"] + """

-- 5. found_item 发现失物表
""" + TABLES["found_item"] + """

-- 6. lost_item 发布失物表
""" + TABLES["lost_item"] + """

-- 7. goods 商品表
""" + TABLES["goods"] + """

-- 8. user_roles 用户角色关联表
""" + TABLES["user_roles"] + """

-- 9. station_managers 站点管理者关联表
""" + TABLES["station_managers"] + """

-- 10. station_item_log 站点物品操作日志
""" + TABLES["station_item_log"] + """

-- 11. conversations 会话表
""" + TABLES["conversations"] + """

-- 12. conversation_participants 会话参与者表
""" + TABLES["conversation_participants"] + """

-- 13. messages 消息表
""" + TABLES["messages"] + """

-- 14. claim_request 认领请求表
""" + TABLES["claim_request"] + """

-- 15. user_claim_found 招领认领记录表
""" + TABLES["user_claim_found"] + """

-- 16. user_claim_lost 寻物认领记录表
""" + TABLES["user_claim_lost"] + """

-- 17. match_result AI匹配结果表
""" + TABLES["match_result"] + """

-- 18. feedback 用户反馈表
""" + TABLES["feedback"] + """

-- 19. feedback_replies 反馈回复表
""" + TABLES["feedback_replies"] + """

-- 20. goods_similarity 商品协同相似度表
""" + TABLES["goods_similarity"] + """

-- 21. user_wanted_goods 用户想要商品表
""" + TABLES["user_wanted_goods"] + """

-- 22. credit_log 积分日志表
""" + TABLES["credit_log"] + """

-- 23. search_history 搜索历史表
""" + TABLES["search_history"] + """

-- 24. system_config 系统配置表
""" + TABLES["system_config"] + """

-- 25. recommend_log 推荐日志表
""" + TABLES["recommend_log"] + """

-- 26. user_goods_log 用户商品行为日志表
""" + TABLES["user_goods_log"] + """

-- 27. user_card_read_status 用户卡片已读状态表
""" + TABLES["user_card_read_status"] + """

-- 插入默认角色数据
INSERT IGNORE INTO roles(id, name, description) VALUES
    (1, 'user', '普通用户'),
    (2, 'station_manager', '站点管理员'),
    (3, 'admin', '系统管理员');

SET FOREIGN_KEY_CHECKS = 1;
"""

# ============================================================
# 数据库升级语句（仅保留 ALTER TABLE，用于已有安装的增量升级）
# 新安装只需执行 TABLES 或 MIGRATION_SQL 即可
# ============================================================

UPGRADE_STATEMENTS = [
    # --- v3.0 客服会话类型和反馈关联 ---
    """ALTER TABLE conversations ADD COLUMN IF NOT EXISTS type VARCHAR(20) DEFAULT 'item_chat' COMMENT '会话类型: item_chat, support'""",
    """ALTER TABLE conversations ADD COLUMN IF NOT EXISTS feedback_id INT NULL COMMENT '关联的反馈工单ID'""",

    # --- v3.1 用户最后查看AI匹配页面时间 ---
    """ALTER TABLE user ADD COLUMN IF NOT EXISTS last_match_view_time DATETIME DEFAULT NULL COMMENT '用户最后一次查看AI匹配页面的时间'""",
]
