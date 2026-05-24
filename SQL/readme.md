# SQL 模块

失物招领 + 二手交易平台的数据库访问层，基于 PyMySQL + 自建连接池。

## 环境准备

在项目根目录 `.env` 中配置：

```env
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_PASSWORD=your_password
MYSQL_POOL_MIN=3        # 连接池最小连接数，默认3
MYSQL_POOL_MAX=15       # 连接池最大连接数，默认15
MYSQL_POOL_TIMEOUT=10   # 获取连接超时秒数，默认10
```

确保 MySQL 中已创建数据库 `ourproject`（库名在 `SQL_config.py` 的 `CONNECTION_INFO` 中配置）。

## 架构

```
SQL/
├── __init__.py          # 导出所有公开接口
├── main.py              # MySQL 基类 + ConnectionPool 连接池
├── SQL_config.py        # 数据库连接信息 + 6张表的 DDL
├── Account_SQL.py       # 账户管理（注册/登录/改密）
├── User_SQL.py          # 用户资料读写
├── Find_SQL.py          # 捡到失物上报 + 过期处理
├── Lost_SQL.py          # 寻物启事发布与删除
├── Goods_SQL.py         # 二手商品交易
├── Both_find_and_lost.py# 认领请求（核心交叉业务）
└── expire_found_items.py# 过期清理定时任务脚本
```

所有业务类均继承 `MySQL` 基类，共享全局单例连接池 `ConnectionPool`。每个业务类独立实例化，互不干扰。

## 快速开始

### 1. 建表

首次启动时自动建表（幂等，可重复执行）：

```python
from SQL import mysql_db
mysql_db.create_table()
```

Flask 应用已在 `app.py` 中自动调用。

### 2. 实例化业务类

```python
from SQL.Account_SQL import Account_SQL
from SQL.User_SQL import User_SQL
from SQL.Find_SQL import Find_SQL
from SQL.Lost_SQL import Lost_SQL
from SQL.Goods_SQL import Goods
from SQL.Both_find_and_lost import Both_find_and_lost

account_db = Account_SQL()
user_db = User_SQL()
find_db = Find_SQL()
lost_db = Lost_SQL()
goods_db = Goods()
claim_db = Both_find_and_lost()
```

也可以从 `SQL` 包直接导入：

```python
from SQL import Account_SQL, User_SQL, Find_SQL, Lost_SQL, Goods, Both_find_and_lost
```

## API 参考

### Account_SQL —— 账户管理

| 方法 | 参数 | 返回值 | 说明 |
|------|------|--------|------|
| `create_account(phone, pwd, ans)` | phone, password, answer | `int` uid | 创建账户，自动初始化 user 记录和文件目录 |
| `find_account(key, value)` | key: `'uid'` 或 `'phone_number'`, value: 对应值 | `Account` 或 `None` | 查询账户，返回 Account 对象（有 `.uid` `.password` `.phone_number` `.answer` 属性） |
| `change_pwd(uid, new_pwd)` | uid, 新密码 | 无 | 修改密码 |

**调用示例**（参考 `blueprints/auth.py`）：

```python
account_db = Account_SQL()

# 注册
uid = account_db.create_account(phone, hashed_pwd, hashed_ans)

# 登录验证
account = account_db.find_account("phone_number", phone)
if account and bcrypt.checkpw(password.encode(), account.password.encode()):
    session["uid"] = account.uid
```

### User_SQL —— 用户资料

| 方法 | 参数 | 返回值 | 说明 |
|------|------|--------|------|
| `find_user(uid)` | uid | `tuple` 或 `None` | 获取用户完整记录（按 user 表列顺序） |
| `update_user_info(uid, key, value)` | uid, 字段名, 新值 | 无 | 更新 username / age / gender / campus |

```python
user_db = User_SQL()
user = user_db.find_user(uid)
user_db.update_user_info(uid, "username", "新昵称")
```

### Find_SQL —— 捡到失物上报

| 方法 | 参数 | 返回值 | 说明 |
|------|------|--------|------|
| `report_found_item(finder_uid, found_time, location, description, images=None)` | 发现者uid, 发现时间, 地点, 描述, 图片列表(可选) | `int` found_id | 上报捡到失物，自动 +1 found_reported_count |
| `delete_found_item(found_id)` | found_id | 无 | 删除记录，清理图片，取消关联的 pending 认领请求 |
| `expire_found_items(days=7)` | 过期天数 | `(int, int)` | 将超时的 pending found_item 及关联 claim_request 标记为 expired |
| `is_expired(create_time, days=7)` | datetime, 天数 | `bool` | 静态方法，判断是否过期 |

```python
find_db = Find_SQL()
found_id = find_db.report_found_item(uid, datetime.now(), "仙林校区", "黑色钱包", images=["img1.jpg"])
```

### Lost_SQL —— 寻物启事

| 方法 | 参数 | 返回值 | 说明 |
|------|------|--------|------|
| `report_lost_item(owner_uid, last_seen_time, location, description, images)` | 失主uid, 最后见到时间, 地点, 描述, 图片列表 | `int` lost_id | 发布寻物启事，自动 +1 lost_posted_count |
| `delete_lost_item(lost_id)` | lost_id | 无 | 删除启事，清理图片，恢复计数 |

```python
lost_db = Lost_SQL()
lost_id = lost_db.report_lost_item(uid, datetime.now(), "鼓楼校区", "蓝色书包", images=[])
```

### Goods —— 商品交易

| 方法 | 参数 | 返回值 | 说明 |
|------|------|--------|------|
| `add_goods(seller_uid, title, description, price)` | 卖家uid, 标题, 描述, 价格 | `int` goods_id | 发布商品，自动 +1 goods_on_sale_count |
| `update_goods_status(goods_id, new_status)` | goods_id, 新状态 | 无 | 更新状态（on_sale / sold / off_shelf），自动维护卖家计数 |

```python
goods_db = Goods()
goods_id = goods_db.add_goods(uid, "二手教材", "九成新", 25.00)
goods_db.update_goods_status(goods_id, "sold")  # 售出时自动: on_sale-1, sold+1
```

### Both_find_and_lost —— 认领请求

这是失物与招领的交叉业务层，核心流程为：

```
失主发起认领请求  →  发现者确认/拒绝  →  物品移交 / 请求关闭
```

| 方法 | 参数 | 返回值 | 说明 |
|------|------|--------|------|
| `create_claim_request(owner_uid, found_id, lost_id=None)` | 失主uid, found_id, 关联lost_id(可选) | `int` request_id | 发起认领请求，自动校验 found_item 状态和重复请求 |
| `confirm_claim_request(request_id, finder_uid, credit_bonus=30)` | request_id, 发现者uid, 信用加分 | 无 | 确认认领：found_item→claimed，其他pending请求→rejected，finder统计更新 |
| `reject_claim_request(request_id, finder_uid)` | request_id, 发现者uid | 无 | 拒绝认领请求 |
| `get_claim_requests_for_item(found_id)` | found_id | `list[tuple]` | 查询某物品的所有认领请求（含申请人用户名） |
| `get_claim_requests_by_owner(owner_uid)` | owner_uid | `list[tuple]` | 查询某用户发起的所有认领请求 |
| `get_pending_claims_for_finder(finder_uid)` | finder_uid | `list[tuple]` | 查询发现者待处理的认领请求 |

**完整认领流程示例**：

```python
claim_db = Both_find_and_lost()

# 失主看到某个 found_item，发起认领
req_id = claim_db.create_claim_request(owner_uid=10, found_id=5, lost_id=3)

# 发现者查看自己物品的待处理请求
pending = claim_db.get_pending_claims_for_finder(finder_uid=8)
for req in pending:
    print(req)  # (request_id, owner_uid, found_id, lost_id, status, created_at, username, description)

# 发现者确认某个请求（物品正式移交）
claim_db.confirm_claim_request(request_id=req_id, finder_uid=8)

# 或拒绝
claim_db.reject_claim_request(request_id=req_id, finder_uid=8)
```

> **注意**：`claim_found_item(found_id, owner_uid)` 为旧版直接认领接口（已弃用），新代码请走 `create_claim_request → confirm_claim_request` 流程。

## 连接池管理

```python
from SQL import pool_status, close_pool

# 查看连接池状态
print(pool_status())  # {"size": 5, "idle": 3}

# 应用关闭时释放所有连接
close_pool()
```

## 事务支持

基类提供 `txn()` 上下文管理器，自动 commit/rollback + 归还连接：

```python
class MyBusiness(MySQL):
    def transfer(self):
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE ...")
                cur.execute("UPDATE ...")
            # 正常退出自动 commit，异常自动 rollback
```

## 过期清理

`found_item` 超过 7 天未认领会自动标记为 `expired`，支持三种部署方式：

**方式一：系统 cron（推荐）**

```bash
# Linux crontab，每10分钟执行一次
*/10 * * * * cd /path/to/jfoot && python -m SQL.expire_found_items
```

```cmd
# Windows 任务计划程序
python SQL\expire_found_items.py
```

**方式二：守护进程**

```bash
python -m SQL.expire_found_items --daemon --interval 600
```

**方式三：MySQL Event Scheduler（纯数据库，无需 Python）**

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

## 数据库表概览

| 表名 | 用途 | 关键字段 |
|------|------|----------|
| `account` | 登录账户 | uid, phone_number, password, answer |
| `user` | 用户资料与统计 | uid, username, campus, *_count, credit_score |
| `found_item` | 捡到失物记录 | found_id, finder_uid, found_time, found_location, status |
| `lost_item` | 寻物启事 | lost_id, owner_uid, last_seen_time, last_seen_location, status |
| `goods` | 二手商品 | goods_id, seller_uid, title, price, status |
| `claim_request` | 认领请求 | request_id, owner_uid, found_id, lost_id, status |

表间关系：`account` 1:1 `user`，`user` 1:N `found_item` / `lost_item` / `goods`，`found_item` 1:N `claim_request`。

详细字段和约束见 `SQL_config.py` 中的 `TABLES` 字典及注释。