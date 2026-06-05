# found_item 生命周期管理升级指南

> **版本**: v1.0  
> **日期**: 2026-06-05  
> **适用项目**: jfoot (404 Has Found)  
> **目标**: 实现招领启事的 30 天认领期 + 7 天删除倒计时 + 认领暂停/恢复机制

---

## ⚠️ 重要提醒

- **执行任何数据库修改前，请务必备份数据。**
- 建议先在测试环境验证所有变更，确认无问题后再上线。
- 所有 SQL 模板仅供参考，请根据实际列名、数据类型调整。
- 本指南不包含可直接执行的 SQL 语句，仅提供模板和操作说明。

---

## 目录

1. [现有数据库结构分析](#1-现有数据库结构分析)
2. [数据库修改建议](#2-数据库修改建议)
3. [数据库操作步骤（模板）](#3-数据库操作步骤模板)
4. [DAL 层修改指南](#4-dal-层修改指南)
5. [Service 层修改指南](#5-service-层修改指南)
6. [Blueprint 路由修改指南](#6-blueprint-路由修改指南)
7. [定时清理任务设计](#7-定时清理任务设计)
8. [前端修改指南](#8-前端修改指南)
9. [配置管理](#9-配置管理)
10. [测试验证方案](#10-测试验证方案)
11. [回滚方案](#11-回滚方案)

---

## 1. 现有数据库结构分析

### 1.1 `found_item` 表（当前字段）

基于 `dal/SQL_config.py` 中的 DDL，当前 `found_item` 表结构如下：

| 字段 | 类型 | 说明 |
|------|------|------|
| `found_id` | INT AUTO_INCREMENT PK | 主键 |
| `finder_uid` | INT NOT NULL | 发现者 UID |
| `found_time` | DATETIME NOT NULL | 发现时间 |
| `found_location` | VARCHAR(255) NOT NULL | 发现地点 |
| `description` | TEXT NOT NULL | 物品描述 |
| `status` | VARCHAR(50) DEFAULT 'pending' | pending / claimed / expired |
| `station_id` | INT NULL | 关联站点 ID |
| `handover_action` | VARCHAR(50) DEFAULT 'keep_in_place' | 处理方式 |
| `station_status` | VARCHAR(50) NULL | 站点端状态 |
| `station_received_at` | TIMESTAMP NULL | 站点接收时间 |
| `station_confirmed_by` | INT NULL | 确认管理者 UID |
| `create_time` | DATETIME DEFAULT CURRENT_TIMESTAMP | 创建时间 |

### 1.2 `claim_request` 表（当前字段）

| 字段 | 类型 | 说明 |
|------|------|------|
| `request_id` | INT AUTO_INCREMENT PK | 主键 |
| `owner_uid` | INT NOT NULL | 认领发起者 UID |
| `found_id` | INT NOT NULL | 关联 found_item |
| `lost_id` | INT NULL | 关联 lost_item |
| `status` | VARCHAR(50) DEFAULT 'pending' | pending / confirmed / rejected / expired / cancelled |
| `created_at` | DATETIME DEFAULT CURRENT_TIMESTAMP | 创建时间 |
| `updated_at` | DATETIME ON UPDATE CURRENT_TIMESTAMP | 更新时间 |

### 1.3 现有过期逻辑

当前 `dal/Find_SQL.py` 中的 `expire_found_items(days=7)` 方法：
- 将超过 7 天的 `pending` 状态 `found_item` 标记为 `expired`
- 同时将关联的 `claim_request` 标记为 `expired`
- **问题**: 认领期仅 7 天，不符合 30 天要求；无认领暂停/恢复机制

### 1.4 现有认领逻辑

当前 `dal/Both_find_and_lost.py` 中的 `claim_request` 机制：
- `create_claim_request()`: 失主发起认领请求 → 状态 `pending`
- `confirm_claim_request()`: 发现者确认 → 状态 `confirmed`，`found_item.status → 'claimed'`
- `reject_claim_request()`: 发现者拒绝 → 状态 `rejected`
- **缺失**: 无法"取消认领并恢复计时"，认领期间计时不会暂停

---

## 2. 数据库修改建议

### 2.1 需要新增的字段

在 `found_item` 表中新增以下 4 个字段：

| 字段名 | 类型 | 默认值 | NULL | 说明 |
|--------|------|--------|------|------|
| `claimed_by_uid` | INT | NULL | YES | 认领该物品的用户 UID；NULL 表示未被认领 |
| `claimed_at` | DATETIME | NULL | YES | 认领时间戳；用于 7 天删除倒计时 |
| `total_paused_seconds` | INT | 0 | NO | 累计暂停秒数（原 30 天计时中因认领而暂停的总时长） |
| `last_claim_start` | DATETIME | NULL | YES | 最近一次认领开始时间；用于计算本次认领已持续的时长 |
| `expired_at` | DATETIME | NULL | YES | 过期时间戳（可选，用于加速查询） |

#### 字段详细说明

**`claimed_by_uid`**
- 当用户认领物品时，记录该用户的 UID。
- 通过检查此字段是否为 NULL 来判断物品是否已被认领。
- 建议添加索引（见 2.2 节）。

**`claimed_at`**
- 记录认领发生的时间。
- 用于"认领后 7 天物理删除"的倒计时计算。
- 每次新的认领（取消后重新认领）时更新为当前时间。

**`total_paused_seconds`**
- 当物品被认领时，原 30 天倒计时暂停。
- 取消认领时，本次认领持续的秒数累加到此字段。
- 计算实际过期时间时：`expire_time = found_time + 30天 + total_paused_seconds`

**`last_claim_start`**
- 记录最近一次认领开始的时间。
- 取消认领时：`paused_duration = NOW() - last_claim_start`，然后累加到 `total_paused_seconds`。
- 清空（设置为 NULL）当认领被取消或确认时。

**`expired_at`（可选）**
- 可预先计算并存储过期时间，避免每次查询都动态计算。
- 发布时设置：`expired_at = found_time + INTERVAL 30 DAY`。
- 认领时清空（重新计算）。
- 取消认领时更新：`expired_at = found_time + INTERVAL 30 DAY + INTERVAL total_paused_seconds SECOND`。
- 如果不用此字段，可以在查询时动态计算。

### 2.2 索引建议

建议添加以下索引以加速查询：

| 索引名 | 字段 | 用途 |
|--------|------|------|
| `idx_claimed_by_uid` | `claimed_by_uid` | 查询某用户认领的所有物品 |
| `idx_status_claimed` | `status`, `claimed_at` | 清理任务：查找已认领超过 7 天的物品 |
| `idx_status_expire` | `status`, `create_time` | 清理任务：查找待过期的物品 |

### 2.3 状态机变更

当前状态流转：
```
pending ──(7天)──→ expired
pending ──(认领)──→ claimed
```

新的状态流转：
```
pending ──(30天+暂停)──→ expired ──(7天)──→ 物理删除
pending ──(认领)──→ claimed ──(7天)──→ 物理删除
claimed ──(取消认领)──→ pending（恢复30天计时，扣除已暂停时长）
expired ──(7天)──→ 物理删除
```

---

## 3. 数据库操作步骤（模板）

### 3.1 操作前准备

1. **导出当前表结构**（用于对比验证）：
   ```sql
   -- 在 MySQL 客户端执行（示例）
   DESCRIBE found_item;
   SHOW CREATE TABLE found_item;
   ```

2. **备份数据**：
   ```bash
   # 使用 mysqldump 备份（示例命令）
   mysqldump -u root -p ourproject found_item > found_item_backup_$(date +%Y%m%d).sql
   ```

3. **确认当前表中数据量**：
   ```sql
   SELECT COUNT(*) FROM found_item;
   SELECT status, COUNT(*) FROM found_item GROUP BY status;
   ```

### 3.2 添加字段操作模板

以下为操作模板，请根据实际环境调整后执行：

```sql
-- ⚠️ 以下为模板，请根据实际数据库类型和版本调整后执行
-- ⚠️ 建议在测试环境先执行

-- 步骤 1：添加 claimed_by_uid 字段
ALTER TABLE found_item
ADD COLUMN claimed_by_uid INT NULL COMMENT '认领该物品的用户ID，NULL表示未认领'
AFTER status;

-- 步骤 2：添加 claimed_at 字段
ALTER TABLE found_item
ADD COLUMN claimed_at DATETIME NULL COMMENT '认领时间，用于7天删除倒计时'
AFTER claimed_by_uid;

-- 步骤 3：添加 total_paused_seconds 字段
ALTER TABLE found_item
ADD COLUMN total_paused_seconds INT NOT NULL DEFAULT 0 COMMENT '累计暂停秒数（因认领而暂停的总时长）'
AFTER claimed_at;

-- 步骤 4：添加 last_claim_start 字段
ALTER TABLE found_item
ADD COLUMN last_claim_start DATETIME NULL COMMENT '最近一次认领开始时间'
AFTER total_paused_seconds;

-- 步骤 5（可选）：添加 expired_at 字段
ALTER TABLE found_item
ADD COLUMN expired_at DATETIME NULL COMMENT '预计过期时间'
AFTER last_claim_start;
```

> **提示**: 如果表数据量很大（>100 万行），建议使用 `pt-online-schema-change` 或分步执行以避免锁表。

### 3.3 添加索引操作模板

```sql
-- ⚠️ 以下为模板，请根据实际情况调整

-- 索引 1：加速按认领者查询
ALTER TABLE found_item
ADD INDEX idx_claimed_by_uid (claimed_by_uid);

-- 索引 2：加速清理任务（查询已认领超 7 天的记录）
ALTER TABLE found_item
ADD INDEX idx_status_claimed_at (status, claimed_at);

-- 索引 3（可选）：加速过期查询
ALTER TABLE found_item
ADD INDEX idx_status_expired_at (status, expired_at);
```

### 3.4 验证修改

```sql
-- 验证字段是否添加成功
DESCRIBE found_item;

-- 验证索引是否添加成功
SHOW INDEX FROM found_item;

-- 验证现有数据完整性
SELECT 
  found_id,
  status,
  claimed_by_uid,
  claimed_at,
  total_paused_seconds,
  last_claim_start
FROM found_item
LIMIT 10;
```

预期结果：
- 所有现有行的 `claimed_by_uid` 为 NULL
- 所有现有行的 `total_paused_seconds` 为 0
- 所有现有行的 `claimed_at` 和 `last_claim_start` 为 NULL
- 对于已有 `status='claimed'` 的行，需要手动回填 `claimed_at` 为 `create_time`（或最近的更新时间）

### 3.5 现有数据迁移

如果表中已有 `status='claimed'` 的记录，需要回填认领相关字段：

```sql
-- ⚠️ 模板：从 claim_request 表获取认领时间
-- 思路：找到 confirmed 状态的 claim_request，用其 updated_at 回填 found_item.claimed_at
-- 请根据实际情况调整字段名和条件

UPDATE found_item fi
JOIN claim_request cr ON fi.found_id = cr.found_id AND cr.status = 'confirmed'
SET 
  fi.claimed_by_uid = cr.owner_uid,
  fi.claimed_at = cr.updated_at
WHERE fi.status = 'claimed' AND fi.claimed_at IS NULL;
```

---

## 4. DAL 层修改指南

### 4.1 修改 `dal/Find_SQL.py`

在现有的 `Find_SQL` 类中新增以下方法：

```python
# ==================== 新增方法：生命周期管理 ====================

def claim_item(self, found_id, owner_uid):
    """
    认领物品：设置 claimed_by_uid、claimed_at、last_claim_start，
    状态改为 claimed。

    前置条件：
      - found_item 存在且 status = 'pending'
      - 该物品未被其他人认领（claimed_by_uid IS NULL）

    返回: True 表示成功
    抛出: ValueError 如果条件不满足
    """
    with self.txn() as conn:
        with conn.cursor() as cur:
            # 锁定行防止并发认领
            cur.execute(
                "SELECT status, claimed_by_uid FROM found_item "
                "WHERE found_id = %s FOR UPDATE",
                (found_id,)
            )
            row = cur.fetchone()
            if not row:
                raise ValueError(f"物品 {found_id} 不存在")
            if row['status'] != 'pending':
                raise ValueError(f"物品状态为 '{row['status']}'，无法认领")
            if row['claimed_by_uid'] is not None:
                raise ValueError("该物品已被其他用户认领")

            # 执行认领
            cur.execute(
                "UPDATE found_item SET "
                "status = 'claimed', "
                "claimed_by_uid = %s, "
                "claimed_at = NOW(), "
                "last_claim_start = NOW() "
                "WHERE found_id = %s",
                (owner_uid, found_id)
            )
            print(f"物品 {found_id} 已被用户 {owner_uid} 认领")
            return True


def cancel_claim(self, found_id, owner_uid):
    """
    取消认领：计算本次认领持续的秒数并累加到 total_paused_seconds，
    清空认领相关字段，恢复 status 为 pending。

    前置条件：
      - found_item 存在且 status = 'claimed'
      - claimed_by_uid == owner_uid（只有认领者本人可以取消）

    返回: 本次认领持续的秒数
    抛出: ValueError 如果条件不满足
    """
    with self.txn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT status, claimed_by_uid, last_claim_start, total_paused_seconds "
                "FROM found_item WHERE found_id = %s FOR UPDATE",
                (found_id,)
            )
            row = cur.fetchone()
            if not row:
                raise ValueError(f"物品 {found_id} 不存在")
            if row['status'] != 'claimed':
                raise ValueError(f"物品状态为 '{row['status']}'，无法取消认领")
            if row['claimed_by_uid'] != owner_uid:
                raise ValueError("只有认领者本人才能取消认领")

            # 计算本次认领持续秒数
            # 使用 TIMESTAMPDIFF 计算 last_claim_start 到现在的秒数
            cur.execute(
                "SELECT TIMESTAMPDIFF(SECOND, last_claim_start, NOW()) "
                "FROM found_item WHERE found_id = %s",
                (found_id,)
            )
            paused_seconds = cur.fetchone()[0] or 0

            # 更新：累加暂停秒数、清空认领字段、恢复状态
            cur.execute(
                "UPDATE found_item SET "
                "status = 'pending', "
                "claimed_by_uid = NULL, "
                "claimed_at = NULL, "
                "total_paused_seconds = total_paused_seconds + %s, "
                "last_claim_start = NULL "
                "WHERE found_id = %s",
                (paused_seconds, found_id)
            )

            print(f"物品 {found_id} 取消认领，本次暂停 {paused_seconds} 秒")
            return paused_seconds


def get_claim_status(self, found_id):
    """
    获取物品的认领状态信息。

    返回字典:
    {
        'found_id': int,
        'status': str,            # 'pending' | 'claimed' | 'expired'
        'claimed_by_uid': int|None,
        'claimed_at': str|None,
        'total_paused_seconds': int,
        'last_claim_start': str|None,
        'is_expired': bool,       # 是否已过 30 天认领期
        'days_until_expire': int, # 距离过期还有多少天（负数表示已过期）
    }
    """
    with self.txn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT fi.found_id, fi.status, fi.claimed_by_uid, "
                "fi.claimed_at, fi.total_paused_seconds, fi.last_claim_start, "
                "fi.found_time, fi.create_time, u.username "
                "FROM found_item fi "
                "LEFT JOIN user u ON fi.claimed_by_uid = u.uid "
                "WHERE fi.found_id = %s",
                (found_id,)
            )
            row = cur.fetchone()
            if not row:
                return None

            # 动态计算过期状态
            from datetime import datetime, timedelta
            found_time = row['found_time']
            total_paused = row['total_paused_seconds'] or 0
            expire_deadline = found_time + timedelta(days=30, seconds=total_paused)
            now = datetime.now()
            is_expired = now > expire_deadline
            days_until = (expire_deadline - now).days

            return {
                'found_id': row['found_id'],
                'status': row['status'],
                'claimed_by_uid': row['claimed_by_uid'],
                'claimed_by_name': row['username'] or '',
                'claimed_at': str(row['claimed_at']) if row['claimed_at'] else None,
                'total_paused_seconds': total_paused,
                'last_claim_start': str(row['last_claim_start']) if row['last_claim_start'] else None,
                'found_time': str(found_time) if found_time else None,
                'is_expired': is_expired,
                'days_until_expire': max(0, days_until),
            }
```

### 4.2 修改现有 `expire_found_items` 方法

将 `days=7` 改为 `days=30`，并在过期逻辑中考虑 `total_paused_seconds`：

```python
def expire_found_items(self, days=None):
    """
    将超时 pending 的 found_item 标记为 expired。
    
    新逻辑：
      - expire_time = found_time + 30天 + total_paused_seconds
      - 如果 NOW() > expire_time 且 status = 'pending'，标记为 expired
      - 如果 status = 'claimed'，不处理（由 clean_claimed_items 处理）
    
    参数 days: 保留参数用于向后兼容，但不直接使用。改为使用配置项
               FOUND_ITEM_EXPIRE_DAYS（默认 30 天）。
    """
    if days is None:
        try:
            from utils.config_loader import ConfigLoader
            expire_days = ConfigLoader.get_int('found_item_expire_days', 30)
        except Exception:
            expire_days = 30
    else:
        expire_days = days

    with self.txn() as conn:
        with conn.cursor() as cur:
            # 锁定所有待过期的行
            # 关键：计算过期时间时要加上 total_paused_seconds
            cur.execute(
                "SELECT found_id FROM found_item "
                "WHERE status = 'pending' "
                "AND DATE_ADD(found_time, INTERVAL %s DAY) "
                "    + INTERVAL total_paused_seconds SECOND <= NOW() "
                "FOR UPDATE",
                (expire_days,)
            )
            expired_ids = [r[0] for r in cur.fetchall()]

            if not expired_ids:
                return 0, 0

            # 标记为 expired
            cur.execute(
                "UPDATE found_item SET status = 'expired' "
                "WHERE status = 'pending' "
                "AND DATE_ADD(found_time, INTERVAL %s DAY) "
                "    + INTERVAL total_paused_seconds SECOND <= NOW()",
                (expire_days,)
            )
            expired_items = cur.rowcount

            # 处理关联的 claim_request
            cur.execute(
                "UPDATE claim_request SET status = 'expired' "
                "WHERE status = 'pending' "
                "AND found_id IN ("
                "  SELECT found_id FROM found_item WHERE status = 'expired'"
                ")"
            )
            expired_requests = cur.rowcount

            # 减扣 finder 的 found_reported_count
            if expired_ids:
                # ...（保持现有逻辑）
                pass

            if expired_items:
                print(f"过期处理: {expired_items} 个 found_item 标记为 expired, "
                      f"{expired_requests} 个认领请求过期")
            return expired_items, expired_requests
```

### 4.3 新增物理删除方法

```python
def clean_expired_items(self, retention_days=7):
    """
    物理删除过期的物品：
      - 已过期（status='expired'）且过期超过 retention_days 天
      - 已认领（status='claimed'）且 claimed_at 超过 retention_days 天

    返回: (deleted_from_expired, deleted_from_claimed)
    """
    with self.txn() as conn:
        with conn.cursor() as cur:
            # 清理 expired 状态的记录
            cur.execute(
                "DELETE FROM found_item "
                "WHERE status = 'expired' "
                "AND create_time <= DATE_SUB(NOW(), INTERVAL %s DAY)",
                (retention_days,)
            )
            expired_deleted = cur.rowcount

            # 清理 claimed 状态的记录（认领后 7 天删除）
            cur.execute(
                "DELETE FROM found_item "
                "WHERE status = 'claimed' "
                "AND claimed_at IS NOT NULL "
                "AND claimed_at <= DATE_SUB(NOW(), INTERVAL %s DAY)",
                (retention_days,)
            )
            claimed_deleted = cur.rowcount

            print(f"物理删除: {expired_deleted} 条过期 + {claimed_deleted} 条已认领")
            return expired_deleted, claimed_deleted
```

---

## 5. Service 层修改指南

### 5.1 修改 `services/find_service.py`

新增认领业务逻辑方法：

```python
def claim_item(self, uid, found_id):
    """
    用户认领物品（简化版：直接认领，无需发现者确认）。
    
    如果需要保留"发现者确认"流程，请调用 Both_find_and_lost 的
    create_claim_request 后再调用 confirm_claim_request。
    """
    try:
        self.find_db.claim_item(found_id, uid)
        # 可选：同时创建 claim_request 记录用于追溯
        # self.cross_db.create_claim_request(uid, found_id)
        return {'success': True, 'message': '认领成功'}
    except ValueError as e:
        return {'success': False, 'message': str(e)}


def cancel_claim(self, uid, found_id):
    """取消认领，恢复计时"""
    try:
        paused = self.find_db.cancel_claim(found_id, uid)
        return {
            'success': True,
            'message': f'已取消认领，恢复原计时',
            'paused_seconds': paused,
        }
    except ValueError as e:
        return {'success': False, 'message': str(e)}


def get_item_lifecycle(self, found_id):
    """获取物品的生命周期状态"""
    status = self.find_db.get_claim_status(found_id)
    if not status:
        return {'success': False, 'message': '物品不存在'}
    return {'success': True, 'data': status}
```

### 5.2 修改 `services/match_service.py`

在 `claim` 方法中增加对 `found_item` 生命周期字段的更新：

```python
def claim(self, uid, found_id):
    """
    失主发起认领（已有流程：创建 claim_request）。
    
    新增：同时更新 found_item 的认领字段。
    """
    # 先创建 claim_request（保留现有逻辑）
    request_id = self.cross_db.create_claim_request(uid, found_id)
    
    # 新增：自动确认认领（简化流程）
    # 如果不需要发现者确认，可以直接调用：
    # self.find_db.claim_item(found_id, uid)
    
    # 如果需要保留发现者确认流程，则在 confirm_claim_request 中
    # 添加 claim_item 调用
    
    return request_id
```

---

## 6. Blueprint 路由修改指南

### 6.1 修改 `blueprints/match.py`（或 `blueprints/find.py`）

新增以下 API 路由：

```python
# ─── 认领物品（单步流程，无需发现者确认）─────────
@match_bp.route("/claim-direct/<int:found_id>", methods=["POST"])
@required_login_api
def claim_direct(found_id):
    """
    直接认领物品（简化流程）。
    POST /match/claim-direct/<found_id>
    
    请求体: {}
    响应: {"success": true, "message": "认领成功"}
    """
    uid = session.get("uid")
    try:
        result = find_service.claim_item(uid, found_id)
        if result['success']:
            return jsonify(result)
        else:
            return jsonify(result), 400
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


# ─── 取消认领（恢复计时）────────────────────
@match_bp.route("/cancel-claim/<int:found_id>", methods=["POST"])
@required_login_api
def cancel_claim(found_id):
    """
    取消认领，恢复原 30 天计时。
    POST /match/cancel-claim/<found_id>
    
    响应: {
        "success": true,
        "message": "已取消认领，恢复原计时",
        "paused_seconds": 3600
    }
    """
    uid = session.get("uid")
    try:
        result = find_service.cancel_claim(uid, found_id)
        if result['success']:
            return jsonify(result)
        else:
            return jsonify(result), 400
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


# ─── 获取物品生命周期状态 ──────────────────
@match_bp.route("/lifecycle/<int:found_id>")
def get_lifecycle(found_id):
    """
    获取物品的生命周期状态。
    GET /match/lifecycle/<found_id>
    
    响应: {
        "success": true,
        "data": {
            "status": "pending",
            "claimed_by_uid": null,
            "is_expired": false,
            "days_until_expire": 25,
            ...
        }
    }
    """
    result = find_service.get_item_lifecycle(found_id)
    if result['success']:
        return jsonify(result)
    else:
        return jsonify(result), 404
```

### 6.2 修改 `blueprints/lost.py` 中的 API

更新 `/lost/api/detail/<item_id>` 端点，在返回数据中增加生命周期字段：

```python
# 在 api_detail 函数的返回字典中增加：
item = {
    # ... 现有字段 ...
    'claimed_by_uid': row.get('claimed_by_uid'),
    'claimed_at': str(row.get('claimed_at')) if row.get('claimed_at') else None,
    'is_claimed': row.get('claimed_by_uid') is not None,
    'is_expired': status == 'expired',
    'days_until_expire': max(0, (found_time + timedelta(days=30, 
                             seconds=row.get('total_paused_seconds', 0)) - now).days),
}
```

---

## 7. 定时清理任务设计

### 7.1 方案选择

| 方案 | 优点 | 缺点 | 推荐场景 |
|------|------|------|----------|
| Flask-APScheduler | 与 Flask 集成，配置简单 | 多进程时需锁 | 单进程部署 |
| 系统 crontab + Python 脚本 | 可靠，独立于应用 | 需服务器权限 | 生产环境 |
| MySQL Event Scheduler | 纯数据库方案 | 需要数据库权限 | 简单场景 |

**推荐**: 系统 crontab（生产环境）或 Flask-APScheduler（开发环境）。

### 7.2 Flask-APScheduler 方案

安装依赖：
```bash
pip install Flask-APScheduler
```

在 `src/app.py` 的 `create_app()` 函数中添加：

```python
from flask_apscheduler import APScheduler

scheduler = APScheduler()

def create_app():
    app = Flask(__name__)
    # ... 现有配置 ...
    
    # 初始化调度器
    scheduler.init_app(app)
    scheduler.start()
    
    return app


# 定时任务：每 10 分钟执行一次过期检查
@scheduler.task('interval', id='expire_found_items', minutes=10, misfire_grace_time=60)
def job_expire_found_items():
    """检查并标记过期的 found_item"""
    with scheduler.app.app_context():
        from dal.Find_SQL import Find_SQL
        db = Find_SQL()
        try:
            expired, _ = db.expire_found_items(days=30)
            if expired > 0:
                scheduler.app.logger.info(f"过期处理: {expired} 条记录")
        except Exception as e:
            scheduler.app.logger.error(f"过期检查失败: {e}")


# 定时任务：每天凌晨 3 点执行物理删除
@scheduler.task('cron', id='clean_expired_items', hour=3, minute=0)
def job_clean_expired_items():
    """物理删除过期超过 7 天和认领超过 7 天的记录"""
    with scheduler.app.app_context():
        from dal.Find_SQL import Find_SQL
        db = Find_SQL()
        try:
            deleted_exp, deleted_clm = db.clean_expired_items(retention_days=7)
            if deleted_exp + deleted_clm > 0:
                scheduler.app.logger.info(
                    f"物理删除: {deleted_exp} 条过期 + {deleted_clm} 条已认领"
                )
        except Exception as e:
            scheduler.app.logger.error(f"物理删除失败: {e}")
```

### 7.3 手动触发脚本

保留并更新 `dal/expire_found_items.py`：

```python
"""
定时任务脚本：found_item 生命周期管理。

用法:
  # 过期检查（标记 expired）
  python -m dal.expire_found_items --action expire
  
  # 物理删除（清理过期和已认领记录）
  python -m dal.expire_found_items --action clean
  
  # 守护进程模式
  python -m dal.expire_found_items --daemon --interval 600
"""

import sys
import time
import argparse
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dal.Find_SQL import Find_SQL

find_db = Find_SQL()


def run_expire():
    """标记过期（30 天 + 暂停时长）"""
    try:
        expired_items, expired_requests = find_db.expire_found_items(days=30)
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] "
              f"expired items: {expired_items}, expired requests: {expired_requests}")
    except Exception as e:
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 过期检查失败: {e}")


def run_clean():
    """物理删除（过期后 7 天 / 认领后 7 天）"""
    try:
        deleted_exp, deleted_clm = find_db.clean_expired_items(retention_days=7)
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] "
              f"已删除: {deleted_exp} 条过期 + {deleted_clm} 条已认领")
    except Exception as e:
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 清理失败: {e}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="found_item 生命周期管理")
    parser.add_argument("--action", choices=["expire", "clean", "all"],
                        default="all", help="执行的操作 (默认: all)")
    parser.add_argument("--daemon", action="store_true", help="守护进程模式")
    parser.add_argument("--interval", type=int, default=600,
                        help="检查间隔（秒），默认 600")
    args = parser.parse_args()

    if args.daemon:
        print(f"生命周期管理守护进程启动，间隔 {args.interval}s")
        while True:
            if args.action in ("expire", "all"):
                run_expire()
            if args.action in ("clean", "all"):
                run_clean()
            time.sleep(args.interval)
    else:
        if args.action in ("expire", "all"):
            run_expire()
        if args.action in ("clean", "all"):
            run_clean()
```

---

## 8. 前端修改指南

### 8.1 修改 `static/js/modules/lost-found/lost-found.js`

在详情渲染函数 `renderDetail()` 中增加认领/取消认领按钮：

```javascript
// ─── 渲染详情（增加认领按钮）─────────────
function renderDetail() {
  var id = Router.params ? Router.params.id : null;
  var type = Router.params ? Router.params.type : 'found';
  var currentUid = (typeof CURRENT_UID !== 'undefined') ? CURRENT_UID : null;

  if (!id) {
    var detailContent = document.getElementById('detailContent');
    if (detailContent) {
      detailContent.innerHTML = '<div style="text-align:center;padding:40px;color:#999;">物品信息缺失</div>';
    }
    return;
  }

  var detailContent = document.getElementById('detailContent');
  if (detailContent) {
    detailContent.innerHTML = '<div style="text-align:center;padding:40px;color:#999;">加载中...</div>';
  }

  fetch('/lost/api/detail/' + id + '?type=' + encodeURIComponent(type))
    .then(function(resp) { return resp.json(); })
    .then(function(data) {
      if (data.code !== 0 || !data.data) {
        if (detailContent) {
          detailContent.innerHTML = '<div style="text-align:center;padding:40px;color:#999;">'
            + (data.message || '物品不存在或已被删除') + '</div>';
        }
        return;
      }

      var item = data.data;
      // ... 现有渲染逻辑 ...

      // ─── 根据状态渲染操作按钮 ──────────
      var actionHtml = '';
      
      if (item.status === 'pending' || item.status === 'searching') {
        // 待认领：显示"这是我的失物"按钮
        if (currentUid && currentUid !== item.finder_uid) {
          actionHtml = '<button class="btn-primary-full" style="margin-top:16px;background:#E8734A;" '
            + 'onclick="handleClaimItem(' + item.id + ')">'
            + '🔍 这是我的失物，我要认领</button>';
        }
      } else if (item.status === 'claimed') {
        // 已认领
        if (currentUid === item.claimed_by_uid) {
          // 当前用户是认领者 → 显示取消认领按钮
          actionHtml = '<div style="margin-top:16px;padding:12px;background:#FFF7ED;border-radius:12px;text-align:center;">'
            + '<p style="color:#EA580C;font-size:13px;margin-bottom:8px;">✅ 您已认领此物品</p>'
            + '<button class="btn-outline" onclick="handleCancelClaim(' + item.id + ')" '
            + 'style="border-color:#EA580C;color:#EA580C;">取消认领</button>'
            + '</div>';
        } else if (currentUid && currentUid !== item.finder_uid) {
          // 其他用户 → 显示"已被认领"
          actionHtml = '<div style="margin-top:16px;padding:12px;background:#F3F4F6;border-radius:12px;text-align:center;">'
            + '<p style="color:#6B7280;font-size:13px;">🔒 该物品已被其他用户认领</p>'
            + '</div>';
        } else {
          // 发现者自己 → 显示认领者信息
          actionHtml = '<div style="margin-top:16px;padding:12px;background:#ECFDF5;border-radius:12px;text-align:center;">'
            + '<p style="color:#059669;font-size:13px;">✅ 该物品已被 '
            + (item.claimed_by_name || '其他用户') + ' 认领</p>'
            + '</div>';
        }
      } else if (item.status === 'expired') {
        // 已过期
        actionHtml = '<div style="margin-top:16px;padding:12px;background:#F3F4F6;border-radius:12px;text-align:center;">'
          + '<p style="color:#6B7280;font-size:13px;">⏰ 该物品已过期</p>'
          + '</div>';
      }

      if (detailContent) {
        detailContent.innerHTML =
          '<div class="detail-hero">' +
            '<div class="detail-icon">' + icon + '</div>' +
            '<h2>' + title + '</h2>' +
            '<div style="margin-top:8px">' + statusTagHTML(item.status) + '</div>' +
          '</div>' +
          '<div class="detail-info">' +
            '<div class="detail-row"><span class="detail-label">发布者</span><span>👤 ' + (item.username || '匿名') + '</span></div>' +
            '<div class="detail-row"><span class="detail-label">地点</span><span>📍 ' + location + '</span></div>' +
            '<div class="detail-row"><span class="detail-label">时间</span><span>🕐 ' + time + '</span></div>' +
            (item.campus ? '<div class="detail-row"><span class="detail-label">校区</span><span>' + item.campus + '</span></div>' : '') +
            (item.days_until_expire ? '<div class="detail-row"><span class="detail-label">剩余认领期</span><span>' + item.days_until_expire + ' 天</span></div>' : '') +
          '</div>' +
          '<div class="detail-desc">' +
            '<h3>详情描述</h3>' +
            '<p>' + desc + '</p>' +
          '</div>' +
          actionHtml;
      }
    })
    .catch(function(err) {
      console.error('[lost-found] 加载详情失败:', err);
      if (detailContent) {
        detailContent.innerHTML = '<div style="text-align:center;padding:40px;color:#999;">加载失败，请重试</div>';
      }
    });
}


// ─── 认领物品 ────────────────────────────
function handleClaimItem(foundId) {
  if (!confirm('确认这是您的失物吗？认领后将暂停 30 天过期倒计时。')) return;

  fetch('/match/claim-direct/' + foundId, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
  })
    .then(function(resp) { return resp.json(); })
    .then(function(data) {
      if (data.success) {
        showToast('认领成功！');
        // 重新渲染详情
        renderDetail();
      } else {
        showToast(data.message || '认领失败');
      }
    })
    .catch(function(err) {
      console.error('认领失败:', err);
      showToast('网络错误，请重试');
    });
}


// ─── 取消认领 ────────────────────────────
function handleCancelClaim(foundId) {
  if (!confirm('确定要取消认领吗？将恢复原 30 天过期计时。')) return;

  fetch('/match/cancel-claim/' + foundId, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
  })
    .then(function(resp) { return resp.json(); })
    .then(function(data) {
      if (data.success) {
        showToast('已取消认领');
        renderDetail();
      } else {
        showToast(data.message || '取消失败');
      }
    })
    .catch(function(err) {
      console.error('取消认领失败:', err);
      showToast('网络错误，请重试');
    });
}
```

### 8.2 修改列表页卡片渲染

在 `renderCards()` 函数中为已认领的物品添加视觉标记：

```javascript
// 在 renderCards 函数的 card HTML 中增加：
var claimBadge = '';
if (item.status === 'claimed') {
  claimBadge = '<span class="claim-badge">已认领</span>';
} else if (item.is_expired) {
  claimBadge = '<span class="expire-badge">已过期</span>';
}

// 在卡片顶部加入 badge
return '<div class="feed-card" data-item-id="' + item.id + '" ...>'
  + claimBadge
  + '<div class="feed-card-img">' + imgHtml + '</div>'
  // ...
```

### 8.3 新增 CSS 样式

在 `static/css/modules/` 下创建或在现有 CSS 文件中添加：

```css
/* 认领徽章 */
.claim-badge {
  position: absolute;
  top: 8px;
  right: 8px;
  background: #ECFDF5;
  color: #059669;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 11px;
  font-weight: 600;
  z-index: 2;
}

/* 过期徽章 */
.expire-badge {
  position: absolute;
  top: 8px;
  right: 8px;
  background: #F3F4F6;
  color: #6B7280;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 11px;
  font-weight: 600;
  z-index: 2;
}
```

---

## 9. 配置管理

### 9.1 新增配置项

在 `.env` 文件或 `utils/config_loader.py` 中增加以下可配置项：

```bash
# found_item 生命周期配置
FOUND_ITEM_EXPIRE_DAYS=30         # 认领期天数（默认 30 天）
FOUND_ITEM_CLEAN_DAYS=7           # 过期/认领后保留天数（默认 7 天）
```

### 9.2 在 `utils/config_loader.py` 中注册

确保 `ConfigLoader` 可以读取这些配置：

```python
# 在 ConfigLoader 类中确保支持：
# ConfigLoader.get_int('found_item_expire_days', 30)
# ConfigLoader.get_int('found_item_clean_days', 7)
```

---

## 10. 测试验证方案

### 10.1 正常 30 天过期测试

1. 发布一个招领启事，记录 `found_id` 和 `found_time`。
2. 手动修改数据库中的 `found_time` 为 31 天前：
   ```sql
   -- 模板（请根据实际 ID 调整）
   UPDATE found_item 
   SET found_time = DATE_SUB(NOW(), INTERVAL 31 DAY) 
   WHERE found_id = <测试ID>;
   ```
3. 运行过期脚本：
   ```bash
   python -m dal.expire_found_items --action expire
   ```
4. **预期结果**: 该物品的 `status` 变为 `expired`。

### 10.2 认领暂停计时测试

1. 发布物品 A，`found_time` 设置为 20 天前。
2. 用户 X 认领物品 A。
3. 保持认领状态 5 天。
4. 用户 X 取消认领。
5. 此时距离 `found_time` 已过 25 天，但认领期间暂停了 5 天，所以实际"消耗"了 20 天。
6. 物品应在 10 天后（而非 5 天后）过期。
7. **验证**: 运行过期脚本，物品不应被标记为 `expired`。
8. 10 天后再次运行过期脚本，物品应被标记为 `expired`。

### 10.3 认领后 7 天删除测试

1. 物品 B 被认领，手动修改 `claimed_at` 为 8 天前：
   ```sql
   UPDATE found_item 
   SET claimed_at = DATE_SUB(NOW(), INTERVAL 8 DAY) 
   WHERE found_id = <测试ID>;
   ```
2. 运行清理脚本：
   ```bash
   python -m dal.expire_found_items --action clean
   ```
3. **预期结果**: 物品 B 被物理删除。

### 10.4 并发认领测试

1. 准备两个不同用户 U1 和 U2（两个浏览器/会话）。
2. 同时点击"认领"按钮。
3. **预期结果**: 只有第一个完成的请求成功，第二个返回"该物品已被其他用户认领"。

### 10.5 取消认领恢复计时测试

1. 物品 C 的 `found_time` 为 28 天前，接近过期。
2. U1 认领物品 C（计时暂停）。
3. 等待 2 天。
4. U1 取消认领。
5. **预期结果**: 物品 C 还有 2 天过期（30 - 28 = 2，认领期间的 2 天已被暂停）。

### 10.6 前端 UI 测试

1. 登录用户 A，查看未被认领的物品详情 → 应显示"这是我的失物，我要认领"按钮。
2. 登录用户 A，查看已被用户 B 认领的物品详情 → 应显示"该物品已被其他用户认领"。
3. 登录用户 B，查看自己认领的物品详情 → 应显示"取消认领"按钮。
4. 不登录，查看物品详情 → 应显示登录提示或无操作按钮。

---

## 11. 回滚方案

### 11.1 数据库回滚

如果数据库修改出现问题，回滚步骤：

1. **删除新增字段**（如果尚未使用新字段生产数据）：
   ```sql
   -- ⚠️ 模板：删除新增的字段
   ALTER TABLE found_item DROP COLUMN claimed_by_uid;
   ALTER TABLE found_item DROP COLUMN claimed_at;
   ALTER TABLE found_item DROP COLUMN total_paused_seconds;
   ALTER TABLE found_item DROP COLUMN last_claim_start;
   -- 如果添加了 expired_at
   ALTER TABLE found_item DROP COLUMN expired_at;
   ```

2. **删除新增索引**：
   ```sql
   -- ⚠️ 模板：删除索引
   ALTER TABLE found_item DROP INDEX idx_claimed_by_uid;
   ALTER TABLE found_item DROP INDEX idx_status_claimed_at;
   ALTER TABLE found_item DROP INDEX idx_status_expired_at;
   ```

3. **从备份恢复数据**（如果数据已被修改）：
   ```bash
   mysql -u root -p ourproject < found_item_backup_YYYYMMDD.sql
   ```

### 11.2 代码回滚

如果代码修改出现问题：

1. **回滚 DAL 层**: 移除 `Find_SQL` 中新增的 `claim_item`、`cancel_claim`、`get_claim_status`、`clean_expired_items` 方法。
2. **回滚 Service 层**: 移除 `FindService` 中新增的方法。
3. **回滚 Blueprint**: 移除新增的 `/claim-direct`、`/cancel-claim`、`/lifecycle` 路由。
4. **回滚前端**: 恢复 `lost-found.js` 到修改前版本。
5. **回滚定时任务**: 移除 `Flask-APScheduler` 相关代码或停止 crontab。
6. **使用 Git 回滚**:
   ```bash
   git stash  # 或
   git checkout -- <修改的文件>
   ```

### 11.3 灰度发布建议

1. 先在测试环境部署数据库变更和代码变更。
2. 在测试环境通过所有测试用例（第 10 节）。
3. 生产环境先执行数据库变更（向后兼容，旧代码不受影响）。
4. 再部署新代码。
5. 监控日志，确认无异常后完成发布。

---

## 📎 附录

### A. 相关文件清单

| 文件路径 | 修改类型 | 说明 |
|----------|----------|------|
| `dal/SQL_config.py` | 参考 | 当前表结构定义 |
| `dal/Find_SQL.py` | **修改** | 新增生命周期管理方法 |
| `dal/Both_find_and_lost.py` | **修改** | 认领时更新 found_item 字段 |
| `dal/expire_found_items.py` | **修改** | 更新过期/清理逻辑 |
| `services/find_service.py` | **修改** | 新增认领/取消认领服务 |
| `services/match_service.py` | **修改** | 认领流程集成 |
| `blueprints/lost.py` | **修改** | API 返回生命周期数据 |
| `blueprints/match.py` | **修改** | 新增 API 路由 |
| `blueprints/find.py` | 参考 | 现有上传逻辑 |
| `src/app.py` | **修改** | 集成 Flask-APScheduler |
| `utils/config_loader.py` | **修改** | 新增配置项 |
| `static/js/modules/lost-found/lost-found.js` | **修改** | 前端认领 UI |
| `static/css/` | **修改** | 新增徽章样式 |
| `.env` | **修改** | 新增配置项 |

### B. 业务规则速查表

| 场景 | 状态 | 计时 | 删除 |
|------|------|------|------|
| 刚发布 | `pending` | 30 天倒计时开始 | — |
| 被认领 | `claimed` | **暂停** | 7 天后删除 |
| 取消认领 | `pending` | **恢复**（扣除暂停时间） | — |
| 30 天到期（无人认领） | `expired` | 结束 | 7 天后删除 |
| 认领后 7 天 | `claimed` | — | **物理删除** |
| 过期后 7 天 | `expired` | — | **物理删除** |

### C. 关键注意事项

1. **并发安全**: 所有认领/取消认领操作必须使用 `SELECT ... FOR UPDATE` 行锁。
2. **暂停时间计算**: 使用 `TIMESTAMPDIFF(SECOND, ...)` 确保精度。
3. **多进程部署**: 如果使用 Flask-APScheduler 且部署了多个 worker 进程，需配置任务锁（如 Redis 锁）。
4. **数据备份**: 物理删除前应考虑软删除或导出到备份表。
5. **用户体验**: 在认领期剩余不足 3 天时，可在 UI 上高亮提醒。
