# SQL 模块——数据库访问层完整参考

失物招领 + 二手交易平台的数据库访问层，支持 **pymysql 直连** 与 **远程 API 网关** 双模式切换。

---

## 目录

1. [架构总览](#1-架构总览)
2. [双模式架构（main vs remote_mysql）](#2-双模式架构main-vs-remote_mysql)
3. [数据库表结构](#3-数据库表结构)
4. [类与方法详解](#4-类与方法详解)
5. [调用链路](#5-调用链路)
6. [已发现的问题](#6-已发现的问题)
7. [生产优化记录（2026-05）](#7-生产优化记录2026-05)
8. [环境配置](#8-环境配置)

---

## 1. 架构总览

```
SQL/
├── __init__.py              # 统一导出（当前指向 remote_mysql）
├── main.py                  # pymysql 连接池 + MySQL 基类（底部被 remote_mysql 覆盖）
├── remote_mysql.py          # 远程 API 网关实现（当前激活）
├── sqlite_backend.py        # SQLite 兼容层（开发/测试用）
├── SQL_config.py            # 连接信息 + DDL + API 配置
├── Account_SQL.py           # 账户管理（注册/登录/改密）
├── User_SQL.py              # 用户资料读写
├── Find_SQL.py              # 捡到失物上报 + 过期处理
├── Lost_SQL.py              # 寻物启事发布、删除、查询
├── Goods_SQL.py             # 二手商品交易
├── Both_find_and_lost.py    # 认领请求 + 自动匹配（核心交叉业务）
├── Chat_SQL.py              # 聊天会话与消息
├── Feedback_SQL.py          # 用户反馈与回复
├── expire_found_items.py    # 过期清理定时任务脚本
└── readme.md                # 本文档
```

### 继承关系

```
MySQL (main.py 或 remote_mysql.py)
├── Account_SQL
├── User_SQL
├── Find_SQL
├── Lost_SQL
├── Goods
├── Both_find_and_lost
├── Chat_SQL
└── Feedback_SQL
```

所有业务类均继承 `MySQL` 基类，共享连接获取、事务管理、用户统计增减等通用能力。

---

## 2. 双模式架构（main vs remote_mysql）

### 2.1 当前激活模式：remote_mysql（API 网关）

`__init__.py` 第 2 行：
```python
from .remote_mysql import MySQL, mysql_db
```

`main.py` 底部也有覆盖导入：
```python
from .remote_mysql import MySQL  # 覆盖本地 MySQL 类
```

这意味着：**当前所有业务类实际继承的是 `remote_mysql.MySQL`**，所有 SQL 操作通过 HTTP 请求发往 `http://47.101.196.26:5000` 的 API 网关。

### 2.2 切换回 pymysql 直连模式

修改两处：

1. `__init__.py`：`from .remote_mysql import ...` → `from .main import ...`
2. `main.py`：注释掉底部的 `from .remote_mysql import MySQL`

### 2.3 两种模式的关键差异

| 特性 | main.py (pymysql) | remote_mysql.py (API) |
|------|-------------------|----------------------|
| 连接方式 | 本地连接池（Queue-based） | 每次 Connect() 返回模拟对象 |
| 事务支持 | 真实 DB 事务（BEGIN/COMMIT/ROLLBACK） | commit/rollback 为空操作，无原子性保证 |
| DDL 操作 | create_table/delete_table 可用 | raise NotImplementedError |
| 查询结果 | pymysql 原生 dict/tuple | Row 对象（兼容 dict/int 索引） |
| 连接池 | 单例 ConnectionPool（默认 3~15） | pool_status() 永远返回 {"size":0,"idle":0} |
| 适用场景 | 本地/内网开发、需要事务 | 生产环境通过网关隔离数据库 |

### 2.4 sqlite_backend.py（开发备用）

`sqlite_backend.py` 提供 SQLite 兼容层，将 `%s` 占位符自动转换为 `?`，接口兼容 pymysql。目前未被任何业务代码引用，可用于本地无 MySQL 环境的快速开发。

---

## 3. 数据库表结构

### 3.1 核心表（在 TABLES 字典中，DDL 可自动创建）

#### account（登录账户）

| 列名 | 类型 | 约束 | 说明 |
|------|------|------|------|
| uid | INT | PK, AUTO_INCREMENT | 用户唯一标识 |
| phone_number | VARCHAR(20) | NOT NULL, UNIQUE | 手机号 |
| password | VARCHAR(255) | NOT NULL | 加密密码 |
| answer | VARCHAR(255) | NOT NULL DEFAULT '' | 密保答案 |
| created_at | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | 创建时间 |
| updated_at | TIMESTAMP | ON UPDATE CURRENT_TIMESTAMP | 更新时间 |

#### user（用户资料 + 行为统计）

| 列名 | 类型 | 约束 | 说明 |
|------|------|------|------|
| uid | INT | PK, FK→account(uid) CASCADE | 关联账户 |
| username | VARCHAR(255) | NOT NULL | 昵称 |
| age | INT | DEFAULT 0 | 年龄 |
| gender | VARCHAR(255) | DEFAULT '未设置' | 性别 |
| campus | INT | NOT NULL | 校区：1鼓楼/2仙林/3苏州/4浦口/0未设置 |
| lost_posted_count | INT | DEFAULT 0 | 发布寻物启事数 |
| found_reported_count | INT | DEFAULT 0 | 捡到物品上报数 |
| handover_success_count | INT | DEFAULT 0 | 成功归还数 |
| goods_on_sale_count | INT | DEFAULT 0 | 在售商品数 |
| goods_sold_count | INT | DEFAULT 0 | 已售商品数 |
| credit_score | INT | DEFAULT 100 | 信用分 |

#### found_item（捡到失物记录）

| 列名 | 类型 | 约束 | 说明 |
|------|------|------|------|
| found_id | INT | PK, AUTO_INCREMENT | 记录ID |
| finder_uid | INT | FK→user(uid) CASCADE | 发现者 |
| found_time | DATETIME | NOT NULL | 发现时间 |
| found_location | VARCHAR(255) | NOT NULL | 发现地点 |
| description | TEXT | NOT NULL | 物品描述 |
| status | VARCHAR(50) | DEFAULT 'pending' | pending/claimed/expired |
| create_time | DATETIME | DEFAULT CURRENT_TIMESTAMP | 创建时间 |

#### lost_item（寻物启事）

| 列名 | 类型 | 约束 | 说明 |
|------|------|------|------|
| lost_id | INT | PK, AUTO_INCREMENT | 记录ID |
| owner_uid | INT | FK→user(uid) CASCADE | 失主 |
| last_seen_time | DATETIME | NOT NULL | 最后见到时间 |
| last_seen_location | VARCHAR(255) | NOT NULL | 最后见到地点 |
| description | TEXT | NOT NULL | 物品描述 |
| status | VARCHAR(50) | DEFAULT 'searching' | searching/found |
| create_time | DATETIME | DEFAULT CURRENT_TIMESTAMP | 创建时间 |

#### goods（二手商品）

| 列名 | 类型 | 约束 | 说明 |
|------|------|------|------|
| goods_id | INT | PK, AUTO_INCREMENT | 商品ID |
| seller_uid | INT | FK→user(uid) CASCADE | 卖家 |
| title | VARCHAR(255) | NOT NULL | 标题 |
| description | TEXT | — | 描述 |
| price | DECIMAL(10,2) | NOT NULL | 价格 |
| status | VARCHAR(50) | DEFAULT 'on_sale' | on_sale/sold/off_shelf |
| create_time | DATETIME | DEFAULT CURRENT_TIMESTAMP | 发布时间 |

#### feedback（用户反馈）

| 列名 | 类型 | 约束 | 说明 |
|------|------|------|------|
| feedback_id | INT | PK, AUTO_INCREMENT | 反馈ID |
| uid | INT | FK→user(uid) CASCADE | 反馈用户 |
| title | VARCHAR(255) | NOT NULL | 标题 |
| content | TEXT | NOT NULL | 内容 |
| type | VARCHAR(50) | DEFAULT 'other' | bug/suggestion/complaint/other |
| status | VARCHAR(50) | DEFAULT 'pending' | pending/processing/resolved |
| created_at | DATETIME | DEFAULT CURRENT_TIMESTAMP | — |
| updated_at | DATETIME | ON UPDATE CURRENT_TIMESTAMP | — |

#### claim_request（认领请求）

| 列名 | 类型 | 约束 | 说明 |
|------|------|------|------|
| request_id | INT | PK, AUTO_INCREMENT | 请求ID |
| owner_uid | INT | FK→user(uid) CASCADE | 失主（发起认领者） |
| found_id | INT | FK→found_item(found_id) CASCADE | 关联失物 |
| lost_id | INT | FK→lost_item(lost_id) SET NULL | 关联寻物启事（可选） |
| status | VARCHAR(50) | DEFAULT 'pending' | pending/confirmed/rejected/expired/cancelled |
| created_at | DATETIME | DEFAULT CURRENT_TIMESTAMP | — |
| updated_at | DATETIME | ON UPDATE CURRENT_TIMESTAMP | — |
| UNIQUE | (owner_uid, found_id) | — | 同一用户对同一物品只能请求一次 |

### 3.2 未在 TABLES 字典中注册的表

以下表在业务代码中被引用，但 **不在 `SQL_config.TABLES` 字典中**，`create_table()` 不会创建它们，需手动建表：

#### conversations（聊天会话）

```sql
CREATE TABLE IF NOT EXISTS conversations (
    id INT AUTO_INCREMENT PRIMARY KEY,
    item_id INT NOT NULL COMMENT '关联的失物/发现物ID',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

#### conversation_participants（会话参与者）

```sql
CREATE TABLE IF NOT EXISTS conversation_participants (
    id INT AUTO_INCREMENT PRIMARY KEY,
    conversation_id INT NOT NULL,
    uid INT NOT NULL,
    UNIQUE KEY uk_conv_uid (conversation_id, uid)
);
```

#### messages（聊天消息）

```sql
CREATE TABLE IF NOT EXISTS messages (
    id INT AUTO_INCREMENT PRIMARY KEY,
    conversation_id INT NOT NULL,
    sender_uid INT NOT NULL,
    content TEXT NOT NULL,
    is_read BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

#### feedback_replies（反馈回复）

```sql
CREATE TABLE IF NOT EXISTS feedback_replies (
    reply_id INT AUTO_INCREMENT PRIMARY KEY,
    feedback_id INT NOT NULL,
    uid INT NOT NULL,
    content TEXT NOT NULL,
    is_staff BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (feedback_id) REFERENCES feedback(feedback_id) ON DELETE CASCADE,
    FOREIGN KEY (uid) REFERENCES user(uid) ON DELETE CASCADE
);
```

### 3.3 表关系图

```
account (1) ────< (1) user
                    │
                    ├──< found_item ──< claim_request
                    │       │                │
                    │       │          (owner_uid, found_id)
                    │       │                │
                    ├──< lost_item ──────────┘  (lost_id, optional)
                    │
                    ├──< goods
                    │
                    ├──< feedback ──< feedback_replies
                    │
                    ├──< conversations ──< conversation_participants
                    │                         messages
```

---

## 4. 类与方法详解

### 4.1 MySQL 基类（main.py）

**核心：ConnectionPool**

线程安全的单例连接池，基于 `queue.Queue`：
- `get()`：获取连接代理（`_ConnectionProxy`），调用 `close()` 时自动归还池
- `put(conn)`：归还连接（ping 检查健康，不健康则关闭重建）
- `close_all()`：清空所有连接（应用关闭时调用）
- 环境变量：`MYSQL_POOL_MIN`(3) / `MYSQL_POOL_MAX`(15) / `MYSQL_POOL_TIMEOUT`(10)

| 方法 | 说明 |
|------|------|
| `connect()` | 从池获取连接代理，失败打印诊断信息 |
| `txn()` | 事务上下文管理器——自动 commit/rollback + 归还连接 |
| `create_table()` | 遍历 TABLES 字典执行所有 DDL（幂等） |
| `delete_table(name)` | 删除指定表（DROP IF EXISTS，测试用） |
| `_change_user_stat(uid, field, delta, conn)` | 原子修改用户统计字段，负数时用 GREATEST 防溢出 |
| `_increment_user_stat(uid, field, conn)` | `_change_user_stat` 的 +1 快捷方法 |
| `pool_status()` | 静态方法，返回 `{"size": N, "idle": M}` |
| `close_pool()` | 静态方法，清空连接池 |

### 4.2 MySQL 基类（remote_mysql.py）

**当前激活的基类**（通过 main.py 底部 `from .remote_mysql import MySQL` 覆盖）。

内置辅助类：
- `Row(keys, values)`：同时支持 `row[0]`、`row['col']`、`.get()`、`.keys()`、`.values()`
- `Cursor(api_executor)`：模拟 pymysql cursor，支持 execute/fetchone/fetchall/上下文管理器
- `Connection(api_executor)`：模拟 pymysql 连接，commit/rollback/close 均为空操作

| 方法 | 说明 |
|------|------|
| `connect()` | 返回 Connection 模拟对象 |
| `txn()` | 上下文管理器，保持接口兼容但无真实事务 |
| `create_table()` | **raise NotImplementedError** |
| `delete_table(name)` | **raise NotImplementedError** |
| `_change_user_stat(uid, field, delta, conn)` | 通过 API 网关发送 UPDATE，`conn` 参数被忽略 |
| `_increment_user_stat(uid, field, conn)` | 同上 |
| `pool_status()` | 永远返回 `{"size": 0, "idle": 0}` |
| `close_pool()` | 空操作 |

> **关键警告**：API 模式下每条 SQL 是独立 HTTP 请求。`confirm_claim_request` 等方法涉及多步写操作，任一步骤失败不会回滚已执行的步骤。参见 [问题 6.5](#65-api-模式无事务保证)。

---

### 4.3 Account_SQL

继承 `MySQL`，处理账户注册/登录/改密。

| 方法 | 签名 | 返回值 | 说明 |
|------|------|--------|------|
| `create_account` | `(phone, pwd, ans)` | `int` uid | 创建账户 → 自动初始化 user 记录 → 调用 `User_tool.new_user()` 创建文件目录 |
| `find_account` | `(key, value)` | `Account` 或 `None` | key 必须为 `'uid'` 或 `'phone_number'`；**2026-05：改用 if/elif 分支替代 f-string** |
| `change_pwd` | `(uid, new_pwd)` | None | 修改密码 |
| `_init_user` | `(uid, conn)` | None | 内部方法，在已有连接中初始化 user 行和文件系统 |

**Account 数据类**：`__slots__ = ('uid', 'password', 'phone_number', 'answer')`

**调用方**：`blueprints/auth.py`

**注意**：`_init_user` 在事务中混合了 DB 写操作和文件系统操作（`User_tool.new_user()`），文件系统操作失败会导致事务回滚，但已创建的文件目录不会自动清理。

---

### 4.4 User_SQL

继承 `MySQL`，用户资料读写。

| 方法 | 签名 | 返回值 | 说明 |
|------|------|--------|------|
| `find_user` | `(uid)` | `dict/tuple` 或 `None` | 获取 user 表全部字段 |
| `update_user_info` | `(uid, key, value)` | None | 仅允许 username/age/gender/campus；**2026-05：改用映射字典替代 f-string 拼接列名** |

**调用方**：`blueprints/auth.py`（通过 Account 间接）

---

### 4.5 Find_SQL

继承 `MySQL`，捡到失物上报、查询、删除、过期处理。

| 方法 | 签名 | 返回值 | 说明 |
|------|------|--------|------|
| `report_found_item` | `(finder_uid, found_time, location, description, found_id=None)` | `int` found_id | 上报失物；**2026-05：新增 `SELECT uid FROM user` 预校验**，防 FK 失败；自动 +1 found_reported_count |
| `delete_found_item` | `(found_id)` | None | 标记关联 claim_request 为 cancelled → 删除图片文件 → 删除记录 → -1 found_reported_count |
| `get_user_found_items` | `(uid)` | `list` | 用户上报的所有 found_item（含认领请求计数） |
| `get_found_library` | `(status='pending', campus=None, limit=50, offset=0)` | `list` | 失物库检索（可按状态/校区筛选） |
| `expire_found_items` | `(days=7)` | `(int, int)` | **2026-05：增加 `SELECT ... FOR UPDATE` 锁定后更新**，防并发不一致 |
| `is_expired` | `(create_time, days=7)` | `bool` | 静态方法，判断单条记录是否过期 |

**调用方**：`blueprints/find.py`, `blueprints/home.py`, `src/tools/home_tool.py`, `expire_found_items.py`

**注意**：`delete_found_item` 删除图片使用的是 `User_tool.delete_found_images()`——这是文件系统操作，发生在事务提交之前。如果文件删除成功但后续 DB 操作失败会回滚，图片已被删。

---

### 4.6 Lost_SQL

继承 `MySQL`，寻物启事发布、查询、删除。

| 方法 | 签名 | 返回值 | 说明 |
|------|------|--------|------|
| `report_lost_item` | `(owner_uid, last_seen_time, location, description, images)` | `int` lost_id | 发布寻物启事，自动 +1 lost_posted_count，保存图片 |
| `delete_lost_item` | `(lost_id)` | None | 删除启事 → 删除关联图片 → -1 lost_posted_count |
| `get_user_lost_items` | `(uid)` | `list` | 用户发布的所有 lost_item |
| `get_lost_library` | `(status='searching', campus=None, limit=50, offset=0)` | `list` | 失物库检索（可按状态/校区筛选） |
| `get_lost_item_by_id` | `(lost_id)` | `tuple` 或 `None` | 单条寻物启事详情（含发布者用户名） |

**调用方**：`blueprints/lost.py`, `src/tools/home_tool.py`

**注意**：
- `report_lost_item` 使用 `self.txn()`（事务上下文管理器），但其中包含文件系统写操作（`User_tool.insert_lost_images()`），文件操作失败会导致 DB 回滚。
- `get_lost_item_by_id` 使用 `self.txn()` 进行只读查询（使用事务包裹 SELECT 不是必要的，但不会出错）。

---

### 4.7 Goods

继承 `MySQL`，二手商品发布与状态管理。

| 方法 | 签名 | 返回值 | 说明 |
|------|------|--------|------|
| `add_goods` | `(seller_uid, title, description, price)` | `int` goods_id | 发布商品，自动 +1 goods_on_sale_count |
| `update_goods_status` | `(goods_id, new_status)` | None | 更新状态（on_sale/sold/off_shelf），**2026-05：SELECT 加 `FOR UPDATE` 行锁**防并发，自动维护卖家计数 |

**状态转换逻辑**：
- `on_sale → sold`：on_sale-1, sold+1
- `on_sale → off_shelf`：on_sale-1
- `off_shelf → on_sale`：on_sale+1
- `sold → off_shelf`：sold 不变（仅状态更新）

---

### 4.8 Both_find_and_lost

继承 `MySQL`，**核心交叉业务层**——认领请求 + 自动匹配。

#### 认领请求流程

```
create_claim_request (失主发起)
        │
        ├── 校验 found_item 存在且 status=pending
        ├── 校验无重复请求（同一 owner+found）
        └── INSERT → request_id
                │
        ┌───────┴────────┐
confirm_claim_request   reject_claim_request
   (发现者确认)            (发现者拒绝)
        │                      │
        ├── claim → confirmed   └── claim → rejected
        ├── found_item → claimed
        ├── 其他pending → rejected
        ├── finder +1 handover, +N credit
        └── 关联 lost_item → found
```

| 方法 | 签名 | 返回值 | 说明 |
|------|------|--------|------|
| `create_claim_request` | `(owner_uid, found_id, lost_id=None)` | `int` request_id | 发起认领请求，自动校验状态和重复 |
| `confirm_claim_request` | `(request_id, finder_uid, credit_bonus=30)` | None | 确认认领（多步写操作，见警告） |
| `reject_claim_request` | `(request_id, finder_uid)` | None | 拒绝认领（需验证 finder_uid 归属） |
| `get_claim_requests_for_item` | `(found_id)` | `list[tuple]` | 某物品的所有认领请求（含申请人用户名） |
| `get_claim_requests_by_owner` | `(owner_uid)` | `list[tuple]` | 某用户发起的所有认领请求 |
| `get_pending_claims_for_finder` | `(finder_uid)` | `list[tuple]` | 发现者待处理的认领请求 |
| `get_user_dashboard_connections` | `(uid)` | `dict` | 首页两库连接数据（my_found_claims + my_lost_claims） |
| `get_found_item_with_claims` | `(found_id)` | `dict` 或 `None` | found_item 详情 + 所有认领请求 |
| `get_lost_item_matches` | `(lost_id)` | `dict` 或 `None` | lost_item 详情 + 可能匹配的 found_item + 已有认领请求 |
| `claim_found_item` | `(found_id, owner_uid)` | None | **[已弃用]** 直接认领（绕过认领请求流程）；2026-05 添加了 `DeprecationWarning` |

**调用方**：`blueprints/find.py`, `blueprints/lost.py`, `blueprints/home.py`, `blueprints/match.py`, `src/tools/home_tool.py`

**2026-05 行锁加固**：`confirm_claim_request` 和 `reject_claim_request` 均使用 `SELECT ... FOR UPDATE` 先锁定 found_item 和 claim_request 行，再执行状态校验，防止并发竞态。

#### 自动匹配引擎

类级别配置常量：

| 常量 | 默认值 | 说明 |
|------|--------|------|
| `SIMILARITY_THRESHOLD` | 0.12 | Jaccard 相似度最低阈值 |
| `MAX_MATCHES` | 10 | 最多返回的匹配数量 |
| `USE_AI_MATCHING` | False | AI 语义匹配开关（关闭时使用规则匹配） |

| 方法 | 说明 |
|------|------|
| `try_match_found_lost(found_id)` | 新 found_item 发布后，在 lost_item 库中匹配（同校区 + 时间合理 + 文本相似度） |
| `try_match_lost_found(lost_id)` | 新 lost_item 发布后，在 found_item 库中匹配 |
| `_calculate_match_score(src, tgt)` | 综合评分：结构化字段匹配 70% + 全文 bigram 30%（无结构化描述时反之） |
| `_char_bigrams(text)` | 提取中文 bigram 集合 |
| `_text_similarity(t1, t2)` | Jaccard 相似度 |
| `_parse_structured_desc(desc)` | 解析 `【字段名】值` 格式的结构化描述 |
| `_field_match_score(f1, f2)` | 按权重（类别0.25/颜色0.20/品牌0.20/材质0.15/特征0.10/尺寸0.05/成色0.05）计算字段匹配分 |
| `_build_match_reason(d1, d2, score)` | 构建可读匹配理由 |
| `compare_descriptions_ai(d1, d2)` | AI 语义匹配占位（当前返回 0.0） |

**匹配范围限制**：仅在同校区内匹配，候选集上限 100 条，排除了发布者本人。

---

### 4.9 Chat_SQL

继承 `MySQL`，聊天会话与消息管理。

| 方法 | 签名 | 返回值 | 说明 |
|------|------|--------|------|
| `get_or_create_conversation` | `(item_id, user1_uid, user2_uid)` | `int` | 查找已有会话或创建新会话 + 参与者 |
| `get_user_conversations` | `(uid)` | `list` | 用户所有会话（含最新消息预览） |
| `send_message` | `(conversation_id, sender_uid, content)` | `int` message_id | 发送消息 |
| `get_messages` | `(conversation_id, limit=50)` | `list` | 会话消息列表（含发送者用户名，时间升序） |
| `get_lost_item_owner` | `(item_id)` | `int` 或 `None` | 寻物启事发布者 uid |
| `get_found_item_owner` | `(item_id)` | `int` 或 `None` | 获取发现物上报者 uid（2026-05 已修复 find_id→found_id） |

**调用方**：`blueprints/chat.py`

**特点**：`get_user_conversations` 使用 `LEFT JOIN LATERAL`（MySQL 8.0.14+）替代相关子查询获取最新消息预览，减少子查询开销。

---

### 4.10 Feedback_SQL

继承 `MySQL`，用户反馈与回复。

| 方法 | 签名 | 返回值 | 说明 |
|------|------|--------|------|
| `submit_feedback` | `(uid, title, content, fb_type="other")` | `int` feedback_id | 提交反馈 |
| `get_user_feedbacks` | `(uid, limit=20, offset=0)` | `list[tuple]` | 用户反馈历史（时间倒序） |
| `get_feedback_detail` | `(feedback_id)` | `tuple` 或 `None` | 单条反馈详情（含用户名） |
| `get_feedback_replies` | `(feedback_id)` | `list[tuple]` | 反馈的所有回复（时间升序） |
| `add_feedback_reply` | `(feedback_id, uid, content, is_staff=False)` | `int` reply_id | 添加回复 |

**调用方**：`blueprints/feedback.py`, `blueprints/home.py`

**特点**：写操作使用手动 connect/commit/rollback，读操作使用 connect() 直接获取连接（2026-05 从全部 `self.txn()` 重构）。

---

### 4.11 expire_found_items.py（定时任务脚本）

独立脚本，导入 `Find_SQL` 执行过期处理。支持三种运行方式：

| 方式 | 命令 |
|------|------|
| 单次执行 | `python -m SQL.expire_found_items` |
| 守护进程 | `python -m SQL.expire_found_items --daemon --interval 600` |
| MySQL Event | 纯 SQL EVENT，不依赖 Python（脚本注释中有完整 SQL） |

当前因 `Find_SQL` 继承自 `remote_mysql.MySQL`，实际通过 API 网关发送 HTTP 请求执行过期。

---

## 5. 调用链路

### 5.1 外部调用入口

```
blueprints/auth.py        → Account_SQL
blueprints/find.py        → Find_SQL, Both_find_and_lost
blueprints/lost.py        → Lost_SQL, Both_find_and_lost
blueprints/home.py        → Find_SQL, Both_find_and_lost, Feedback_SQL
blueprints/chat.py        → Chat_SQL
blueprints/feedback.py    → Feedback_SQL
blueprints/match.py       → Both_find_and_lost
src/tools/home_tool.py    → Find_SQL, Lost_SQL, Both_find_and_lost
```

### 5.2 类导入关系

```
Account_SQL   → .main.MySQL  → (被覆盖为) remote_mysql.MySQL
User_SQL      → .main.MySQL  → (被覆盖为) remote_mysql.MySQL
Find_SQL      → .main.MySQL  → (被覆盖为) remote_mysql.MySQL
Lost_SQL      → .main.MySQL  → (被覆盖为) remote_mysql.MySQL
Goods         → .main.MySQL  → (被覆盖为) remote_mysql.MySQL
Both_...      → .main.MySQL  → (被覆盖为) remote_mysql.MySQL
Chat_SQL      → SQL.main.MySQL (绝对导入) → (被覆盖为) remote_mysql.MySQL
Feedback_SQL  → SQL.main.MySQL (绝对导入) → (被覆盖为) remote_mysql.MySQL
```

所有业务类最终都使用 `remote_mysql.MySQL`，因为 `main.py` 底部的 `from .remote_mysql import MySQL` 会覆盖 `main.py` 中定义的本地 `MySQL` 类。

### 5.3 用户统计字段变更路径

```
add_goods / update_goods_status       ─┐
report_found_item                      ─┤
delete_found_item                      ─┼→ _change_user_stat(uid, field, delta, conn)
report_lost_item                       ─┤       │
delete_lost_item                       ─┤       ├── pymysql: UPDATE user SET field = field ± %s
confirm_claim_request                  ─┘       └── API: HTTP POST /api/execute
```

允许修改的字段白名单：`lost_posted_count`, `found_reported_count`, `handover_success_count`, `goods_on_sale_count`, `goods_sold_count`, `credit_score`。

---

## 6. 已发现的问题

### 6.1 Chat_SQL.get_found_item_owner 列名错误 ✅ 已修复

`Chat_SQL.py` 中 `find_id` 改为 `found_id`，`uid` 改为 `finder_uid`（2026-05 优化批次）。

### 6.2 缺失表的 DDL 未注册 ✅ 已修复

`SQL_config.py` 的 `TABLES` 字典已补全 `feedback_replies`、`conversations`、`conversation_participants`、`messages` 四张表（2026-05）。

### 6.3 Chat_SQL / Feedback_SQL 使用绝对导入 ✅ 已修复

已统一为 `from .main import MySQL` 相对导入（2026-05）。

### 6.4 文件系统操作混入 DB 事务 🟡

多处方法在数据库事务中混合了文件系统操作：

| 方法 | 文件操作 | 风险 |
|------|----------|------|
| `Account_SQL._init_user` | `User_tool(uid).new_user()` | 目录已创建但 DB 回滚 → 孤儿目录 |
| `Lost_SQL.report_lost_item` | `User_tool.insert_lost_images()` | 图片已保存但 DB 回滚 → 孤儿文件 |
| `Find_SQL.delete_found_item` | `User_tool.delete_found_images()` | 图片已删除但 DB 回滚 → 丢失图片 |
| `Lost_SQL.delete_lost_item` | `User_tool.delete_lost_images()` | 同上 |

建议：将文件操作移到事务外（先 DB 提交，再操作文件）。

### 6.5 API 模式无事务保证 🔴

`remote_mysql.MySQL` 中 `Connection.commit()` 和 `Connection.rollback()` 均为空操作。所有涉及多步写操作的方法在 API 模式下无法保证原子性。pymysql 直连模式下已增加 `FOR UPDATE` 行锁（`confirm_claim_request`、`reject_claim_request`、`update_goods_status`、`expire_found_items`）来防止竞态条件，但这些锁在 API 模式下降级为普通 SELECT。

解决方向：
- 在 API 网关侧实现事务批处理端点
- 将多步操作合并为单个存储过程调用
- 切回 pymysql 直连模式

### 6.6 导出不一致 🟡

`remote_mysql.MySQL` 的 `pool_status()` 永远返回 `{"size": 0, "idle": 0}`，`close_pool()` 为空操作——对外暴露的接口在两种模式下行为不一致。

### 6.7 find_account 的 SQL 注入风险（低） ✅ 已修复

已改用 if/elif 分支显式指定列名，不再使用 f-string 拼接（2026-05）。

### 6.8 Lost_SQL 查询方法编码风格不一致 🟡

同一类中查询方法混用 `self.txn()` 和手动 connect/commit，多数场景下 SELECT 不需要事务包裹。

### 6.9 Both_find_and_lost.claim_found_item 已弃用 ✅ 已标记

已添加 `DeprecationWarning`，调用方会收到标准弃用警告（2026-05）。

### 6.10 认领请求过期后无通知机制 🟡

`expire_found_items` 仅标记状态，未通知相关用户。

### 6.11 FK 外键约束失败（finder_uid 不存在） ✅ 已修复

`Find_SQL.report_found_item` 在执行 INSERT 前先 `SELECT uid FROM user WHERE uid = %s` 校验用户是否存在，失败时抛出清晰的 `ValueError`（2026-05）。

### 6.12 确认认领请求的竞态条件 ✅ 已修复

`confirm_claim_request` 使用 `SELECT ... FOR UPDATE` 先锁定 found_item 和 claim_request 行，再执行状态校验和更新，防止两个并发 confirm 同时通过状态检查（2026-05）。

---

## 7. 生产优化记录（2026-05）

### 7.1 行锁加固

以下方法已添加 `FOR UPDATE` 行锁（pymysql 直连模式有效）：

| 方法 | 文件 |
|------|------|
| `confirm_claim_request` | `Both_find_and_lost.py` |
| `reject_claim_request` | `Both_find_and_lost.py` |
| `update_goods_status` | `Goods_SQL.py` |
| `expire_found_items` | `Find_SQL.py` |

### 7.2 连接池安全增强

- `_ConnectionProxy.close()` 归还前自动 `rollback()`，确保下一个使用者拿到干净连接
- `ConnectionPool` 新增 `init_command`：`SET time_zone='+08:00', sql_mode='STRICT_TRANS_TABLES,NO_ENGINE_SUBSTITUTION'`

### 7.3 SQL 注入防护加固

- `User_SQL.update_user_info`：白名单映射为列名常量字典，key 不再直接插入 SQL
- `Account_SQL.find_account`：用 if/elif 分支替代 f-string 拼接

### 7.4 查询性能优化

- `Chat_SQL.get_user_conversations`：用 `LEFT JOIN LATERAL` 替代两个相关子查询，每会话从 2 次子查询降为 1 次 JOIN
- `Feedback_SQL`：读方法改为直接 `connect()` 而非 `self.txn()`，避免无意义的 commit 开销

### 7.5 推荐索引（需在数据库中手动执行）

```sql
-- found_item
ALTER TABLE found_item ADD INDEX idx_status_create (status, create_time);
ALTER TABLE found_item ADD INDEX idx_finder_create (finder_uid, create_time);

-- lost_item
ALTER TABLE lost_item ADD INDEX idx_status_create (status, create_time);
ALTER TABLE lost_item ADD INDEX idx_owner_create (owner_uid, create_time);

-- claim_request
ALTER TABLE claim_request ADD INDEX idx_found_status (found_id, status);
ALTER TABLE claim_request ADD INDEX idx_owner_created (owner_uid, created_at);

-- user
ALTER TABLE user ADD INDEX idx_campus (campus);

-- messages
ALTER TABLE messages ADD INDEX idx_conv_created (conversation_id, created_at);

-- conversation_participants
ALTER TABLE conversation_participants ADD INDEX idx_uid (uid);

-- feedback
ALTER TABLE feedback ADD INDEX idx_uid_created (uid, created_at);

-- goods
ALTER TABLE goods ADD INDEX idx_seller_time (seller_uid, create_time);
ALTER TABLE goods ADD INDEX idx_status (status);
```

### 7.6 API 网关模式风险

所有行锁 (`FOR UPDATE`) 在 API 模式下退化为普通 SELECT，无并发保护。多步写入无原子性保证。如对数据一致性有要求，应切换至 pymysql 直连模式：注释 `main.py` 末尾 `from .remote_mysql import MySQL` 行即可。

---

## 8. 环境配置

在项目根目录 `.env` 中配置：

```env
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_PASSWORD=your_password
MYSQL_POOL_MIN=3          # 连接池最小连接数，默认3（仅 pymysql 模式有效）
MYSQL_POOL_MAX=15         # 连接池最大连接数，默认15（仅 pymysql 模式有效）
MYSQL_POOL_TIMEOUT=10     # 获取连接超时秒数，默认10（仅 pymysql 模式有效）
```

确保 MySQL 中已创建数据库 `ourproject`（库名在 `SQL_config.py` `CONNECTION_INFO['database']` 中配置）。

### 快速开始

```python
# 建表（仅 pymysql 模式支持；API 模式需手动建表）
from SQL import mysql_db
mysql_db.create_table()

# 各业务类
from SQL import Account_SQL, User_SQL, Find_SQL, Lost_SQL, Goods, Both_find_and_lost, Feedback_SQL
from SQL.Chat_SQL import Chat_SQL

account_db = Account_SQL()
user_db = User_SQL()
find_db = Find_SQL()
lost_db = Lost_SQL()
goods_db = Goods()
claim_db = Both_find_and_lost()
chat_db = Chat_SQL()
feedback_db = Feedback_SQL()
```

### 过期清理部署

推荐使用 MySQL Event Scheduler（纯数据库方案，不依赖 Python 进程）：

```sql
CREATE EVENT IF NOT EXISTS expire_found_items_event
ON SCHEDULE EVERY 1 HOUR
DO
BEGIN
    UPDATE found_item SET status = 'expired'
    WHERE status = 'pending' AND create_time <= NOW() - INTERVAL 7 DAY;

    UPDATE claim_request SET status = 'expired'
    WHERE status = 'pending'
    AND found_id IN (SELECT found_id FROM found_item WHERE status = 'expired');
END;
```

或使用系统 cron/任务计划程序执行 `python -m SQL.expire_found_items`。
