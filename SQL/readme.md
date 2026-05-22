# SQL 层说明文档

## 1. 概述

SQL 层负责 jfoot 项目中所有数据库操作，包括建表、账户管理、失物招领、认领请求、商品交易以及用户统计维护。

- **语言/框架**: Python 3 + pymysqlpool + MySQL 8.0
- **设计模式**: 面向对象，单例连接池，类继承体系
- **与上层关系**: SQL 层与 Flask 蓝图（`blueprints/`）解耦，蓝图通过导入对应子类完成业务操作

---

## 2. 目录结构

```
SQL/
├── __init__.py               # 包标记
├── SQL_config.py             # 数据库连接信息 & 所有建表 DDL
├── main.py                   # 基类 MySQL：连接池、建表/删表、统计增减、过期处理、商品管理
├── Account_SQL.py            # 账户注册、查找、密码修改
├── User_SQL.py               # 用户资料查询、更新
├── Lost_SQL.py               # 失主发布寻物启事、删除
├── Find_SQL.py               # 发现者上报失物、删除
├── Both_find_and_lost.py     # 认领请求（创建/确认/拒绝）、查询、自动匹配（预留）
├── Goods_SQL.py              # 二手商品（预留）
├── expire_found_items.py     # 过期物品定时处理脚本
└── readme.md                 # 本文档
```

---

## 3. 数据库表一览

| 表名 | 用途 | 关键字段 |
|------|------|----------|
| `account` | 用户登录账户 | uid, phone_number, password, answer |
| `user` | 用户资料与行为统计 | uid, username, campus, credit_score 等 |
| `goods` | 二手商品 | goods_id, seller_uid, title, price, status |
| `found_item` | 捡到失物的上报记录 | found_id, finder_uid, found_time, found_location, status |
| `lost_item` | 失主发布的寻物启事 | lost_id, owner_uid, last_seen_time, last_seen_location, status |
| `claim_request` | 失主对 found_item 发起的认领请求 | request_id, owner_uid, found_id, lost_id, status |

详细字段说明见 `SQL_config.py` 末尾注释。

---

## 4. 模块说明

### 4.1 SQL_config.py —— 配置与建表

提供数据库连接参数和所有 6 张表的 CREATE TABLE 语句。

```python
CONNECTION_INFO = {
    'host': "localhost",
    'user': "root",
    'password': environ.get("MYSQL_PASSWORD"),
    'database': "ourproject",
    'charset': "utf8mb4"
}
```

密码通过环境变量 `MYSQL_PASSWORD` 注入，勿硬编码。

### 4.2 main.py —— 基类 MySQL

所有业务子类的基类，提供：

| 方法 | 说明 |
|------|------|
| `create_table()` | 一次性创建所有表（幂等） |
| `delete_table(name)` | 删除指定表（测试用） |
| `add_goods(seller_uid, title, description, price)` | 发布商品，同时 +1 在售计数 |
| `update_goods_status(goods_id, new_status)` | 更新商品状态，维护卖家统计 |
| `expire_found_items(days=7)` | 将超期 pending 的 found_item 及关联 claim_request 标记为 expired |
| `_change_user_stat(uid, field, delta)` | 原子性增减用户统计字段 |
| `_increment_user_stat(uid, field)` | +1 快捷方法（向后兼容） |

全局实例 `mysql_db = MySQL()` 可直接用于基类方法调用。

### 4.3 Account_SQL.py —— 账户管理

| 方法 | 说明 |
|------|------|
| `create_account(phone, pwd, ans)` | 创建账户 → 自动初始化 user 记录 → 创建用户文件目录 |
| `find_account(key, value)` | 按 uid 或 phone_number 查找账户，返回 dict |
| `change_pwd(uid, new_pwd)` | 修改密码 |

### 4.4 User_SQL.py —— 用户资料

| 方法 | 说明 |
|------|------|
| `find_user(uid)` | 获取用户完整资料（返回 row tuple） |
| `update_user_info(uid, key, value)` | 更新 username / age / gender / campus |

### 4.5 Lost_SQL.py —— 寻物启事

| 方法 | 说明 |
|------|------|
| `report_lost_item(owner_uid, last_seen_time, location, description, images)` | 发布寻物启事，自动 +1 lost_posted_count，写入图片 |
| `delete_lost_item(lost_id)` | 删除寻物启事，清理图片，-1 lost_posted_count |

### 4.6 Find_SQL.py —— 失物上报

| 方法 | 说明 |
|------|------|
| `report_found_item(finder_uid, found_time, location, description, images)` | 上报捡到物品，自动 +1 found_reported_count，写入图片 |
| `delete_found_item(found_id)` | 删除记录，清理图片，cancel 关联的 pending 认领请求，-1 found_reported_count |

### 4.7 Both_find_and_lost.py —— 认领请求与交叉业务

**核心认领流程（推荐）：**

| 方法 | 说明 |
|------|------|
| `create_claim_request(owner_uid, found_id, lost_id=None)` | 失主发起认领请求 |
| `confirm_claim_request(request_id, finder_uid, credit_bonus=30)` | 发现者确认认领 → found_item 变 claimed，其他请求变 rejected，lost_item 更新为 found，加信用分 |
| `reject_claim_request(request_id, finder_uid)` | 发现者拒绝认领请求 |

**查询方法：**

| 方法 | 说明 |
|------|------|
| `get_claim_requests_for_item(found_id)` | 某物品的所有认领请求（含用户名） |
| `get_claim_requests_by_owner(owner_uid)` | 某用户发起的全部认领请求 |
| `get_pending_claims_for_finder(finder_uid)` | 发现者待处理的认领请求 |

**预留接口：**

| 方法 | 说明 |
|------|------|
| `try_match_lost_found(lost_id)` | 发布寻物启事时自动匹配已有 found_item |
| `try_match_found_lost(found_id)` | 上报失物时自动匹配已有 lost_item |

**已弃用（保留兼容旧蓝图）：**

| 方法 | 说明 |
|------|------|
| `claim_found_item(found_id, owner_uid)` | 旧版直接认领，新代码请走 create → confirm 流程 |

### 4.8 Goods_SQL.py —— 商品（预留）

目前仅有空类骨架，商品业务已在基类 MySQL 中实现（`add_goods` / `update_goods_status`）。

### 4.9 expire_found_items.py —— 定时过期处理

独立脚本，将超过 7 天的 pending found_item 标记为 expired。

三种部署方式：
1. **cron / 任务计划程序**（推荐）：定时执行 `python SQL/expire_found_items.py`
2. **守护进程**：`python SQL/expire_found_items.py --daemon --interval 600`
3. **MySQL Event Scheduler**（纯 SQL，无需 Python）

---

## 5. 调用示例

### 5.1 初始化表

```python
from SQL.main import mysql_db
mysql_db.create_table()
```

### 5.2 账户注册

```python
from SQL.Account_SQL import Account_SQL

account = Account_SQL()
uid = account.create_account(phone="13800138000", pwd="hashed_pwd", ans="我的密保答案")
```

### 5.3 查找账户

```python
info = account.find_account("phone_number", "13800138000")
# 返回: {"uid": 1, "password": "...", "phone_number": "...", "answer": "..."}

info = account.find_account("uid", 1)
```

### 5.4 修改密码

```python
account.change_pwd(uid=1, new_pwd="new_hashed_pwd")
```

### 5.5 查询/更新用户资料

```python
from SQL.User_SQL import User_SQL

user = User_SQL()
row = user.find_user(uid=1)
user.update_user_info(uid=1, key="username", value="新昵称")
user.update_user_info(uid=1, key="campus", value="仙林")
```

### 5.6 发布寻物启事

```python
from SQL.Lost_SQL import Lost_SQL

lost = Lost_SQL()
lost_id = lost.report_lost_item(
    owner_uid=1,
    last_seen_time="2026-05-21 14:00:00",
    location="仙林校区图书馆",
    description="黑色双肩包，内有笔记本电脑",
    images=["/path/to/img1.jpg", "/path/to/img2.jpg"]
)
```

### 5.7 删除寻物启事

```python
lost.delete_lost_item(lost_id=1)
```

### 5.8 捡到物品上报

```python
from SQL.Find_SQL import Find_SQL

find = Find_SQL()
found_id = find.report_found_item(
    finder_uid=2,
    found_time="2026-05-22 10:00:00",
    location="仙林校区食堂",
    description="黑色钱包",
    images=["/path/to/img.jpg"]
)
```

### 5.9 删除失物记录

```python
find.delete_found_item(found_id=1)
```

### 5.10 认领请求（完整流程）

```python
from SQL.Both_find_and_lost import Both_find_and_lost

bfal = Both_find_and_lost()

# 步骤 1: 失主发起认领
request_id = bfal.create_claim_request(
    owner_uid=1,        # 失主 uid
    found_id=10,        # 看中的 found_item
    lost_id=3           # 关联的寻物启事（可选）
)

# 步骤 2: 发现者确认认领
bfal.confirm_claim_request(
    request_id=request_id,
    finder_uid=2,       # 只有物品发现者才能确认
    credit_bonus=30     # 发现者可获信用分加成
)

# 或步骤 2': 发现者拒绝认领
bfal.reject_claim_request(request_id=request_id, finder_uid=2)
```

### 5.11 查询认领请求

```python
# 查看某个物品的所有认领请求
bfal.get_claim_requests_for_item(found_id=10)

# 查看某用户发起的全部认领
bfal.get_claim_requests_by_owner(owner_uid=1)

# 发现者查看自己待处理的认领请求
bfal.get_pending_claims_for_finder(finder_uid=2)
```

### 5.12 发布商品

```python
from SQL.main import mysql_db

goods_id = mysql_db.add_goods(
    seller_uid=1,
    title="二手教科书",
    description="九成新，无笔记",
    price=25.00
)
```

### 5.13 更新商品状态

```python
mysql_db.update_goods_status(goods_id=1, new_status="sold")    # 售出
mysql_db.update_goods_status(goods_id=2, new_status="off_shelf") # 下架
```

### 5.14 过期处理

```python
# 编程调用
mysql_db.expire_found_items(days=7)

# 命令行
# python SQL/expire_found_items.py
# python SQL/expire_found_items.py --daemon --interval 600
```

---

## 6. 架构设计

### 6.1 连接池

`main.py` 模块加载时创建**全局单例连接池**（`_pool`），大小 5。所有子类共享此池，避免重复建池。

### 6.2 类继承关系

```
MySQL (main.py)                          ← 连接池、建表、统计增减、过期、商品
  ├── Account_SQL (Account_SQL.py)       ← 账户 CRUD
  ├── User_SQL (User_SQL.py)             ← 用户资料
  ├── Lost_SQL (Lost_SQL.py)             ← 寻物启事
  ├── Find_SQL (Find_SQL.py)             ← 捡到上报
  ├── Both_find_and_lost (Both...)       ← 认领请求、匹配
  └── Goods (Goods_SQL.py)               ← 商品（预留）
```

### 6.3 设计原则

- **原子性**：统计字段增减通过 `_change_user_stat` + 事务保证，避免计数漂移
- **数据完整性**：删除失物记录时同步 cancel 关联的 pending 认领请求、清理图片文件
- **防冒领**：refund_item 必须走 `create_claim_request → confirm_claim_request` 流程，由发现者确认后方可完成移交
- **唯一约束**：同一用户对同一 found_item 只能发起一次认领请求（`unique_owner_found`）

### 6.4 外部依赖

```python
from src.tools.user_tool import User_tool  # 文件系统操作（图片存储、读写）
```

---

## 7. 注意事项

1. **环境变量**：部署前务必将 `MYSQL_PASSWORD` 设置到 `.env` 或系统环境变量中，否则连接失败
2. **数据库编码**：所有表使用 `utf8mb4`，支持 emoji 和生僻字
3. **外键级联**：删除 account 会级联删除其 user 记录及所有关联的 lost_item / found_item / goods
4. **商品管理**：直接在基类 `mysql_db` 上调用，`Goods_SQL.py` 为预留扩展位
5. **统计字段下限**：`_change_user_stat` 对负 delta 使用 `GREATEST(field + delta, 0)` 保证计数不会降至负数
6. **旧接口兼容**：`claim_found_item()` 已标记弃用，新代码请使用完整的认领请求流程
