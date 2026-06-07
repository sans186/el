# 数据库迁移：为 found_item 表增加认领状态字段

> **⚠️ 重要：必须先执行本文档中的数据库变更，否则认领状态筛选功能无法生效。**

## 适用版本
- 项目：jfoot（404 Has Found）
- 分支：`bear`
- 日期：2026-06-06

## 背景

现有 `found_item` 表通过 `status` 字段（`pending` / `claimed` / `expired`）跟踪物品的处理状态，但没有记录**谁**认领了物品以及**何时**认领。

为支持"认领状态"筛选（已认领 / 未认领）以及认领人信息展示，需要新增两个字段：
- `claimed_by_uid` — 认领该物品的用户 ID
- `claimed_at` — 认领时间

---

## 步骤 1：检查当前表结构

首先确认当前表结构（以 MySQL 为例）：

```sql
DESCRIBE found_item;
```

预期输出（关键列）：

| Field          | Type         | Null | Key | Default           | Extra             |
|----------------|-------------|------|-----|-------------------|--------------------|
| found_id       | int          | NO   | PRI | NULL              | auto_increment     |
| finder_uid     | int          | NO   | MUL | NULL              |                    |
| found_time     | datetime     | NO   |     | NULL              |                    |
| found_location | varchar(255) | NO   |     | NULL              |                    |
| description    | text         | NO   |     | NULL              |                    |
| status         | varchar(50)  | NO   |     | pending           |                    |
| create_time    | datetime     | NO   |     | CURRENT_TIMESTAMP | DEFAULT_GENERATED  |

确认 **没有** `claimed_by_uid` 和 `claimed_at` 字段后，继续下一步。

---

## 步骤 2：备份表（建议）

执行变更前，建议先备份当前数据：

```sql
CREATE TABLE found_item_backup_20260606 AS SELECT * FROM found_item;
```

验证备份：

```sql
SELECT COUNT(*) FROM found_item_backup_20260606;
```

---

## 步骤 3：添加字段

执行以下 DDL 语句：

```sql
-- 添加认领用户 ID 字段（NULL 表示未认领）
ALTER TABLE found_item
  ADD COLUMN claimed_by_uid INT DEFAULT NULL COMMENT '认领该物品的用户ID，NULL表示未被认领';

-- 添加认领时间字段（NULL 表示未认领）
ALTER TABLE found_item
  ADD COLUMN claimed_at DATETIME DEFAULT NULL COMMENT '认领时间';
```

> **注意**：
> - 使用 `DEFAULT NULL` 确保存量数据不受影响（现有物品均视为"未认领"）。
> - 两字段要么同时为 NULL（未认领），要么同时非 NULL（已认领）。应用层代码负责维护此一致性。

---

## 步骤 4（可选）：添加索引

如果后续需要频繁按"已认领/未认领"查询，可以添加索引：

```sql
ALTER TABLE found_item ADD INDEX idx_claimed_by_uid (claimed_by_uid);
```

> 索引仅在数据量较大时有必要，小型部署可跳过。

---

## 步骤 5：验证

执行后确认字段已添加：

```sql
DESCRIBE found_item;
```

预期新增两行：

| Field           | Type     | Null | Key | Default | Extra |
|-----------------|----------|------|-----|---------|-------|
| claimed_by_uid  | int      | YES  |     | NULL    |       |
| claimed_at      | datetime | YES  |     | NULL    |       |

验证存量数据不受影响：

```sql
SELECT found_id, status, claimed_by_uid, claimed_at FROM found_item LIMIT 5;
```

预期：`claimed_by_uid` 和 `claimed_at` 均为 NULL。

---

## 回滚方案

如需撤销此次变更，执行：

```sql
ALTER TABLE found_item DROP COLUMN claimed_by_uid;
ALTER TABLE found_item DROP COLUMN claimed_at;
```

如有索引：

```sql
ALTER TABLE found_item DROP INDEX idx_claimed_by_uid;
```

如需恢复备份数据（仅当步骤 3 后数据被误修改时）：

```sql
-- 警告：这会覆盖 found_item 中步骤 3 之后的所有变更
-- TRUNCATE TABLE found_item;
-- INSERT INTO found_item SELECT * FROM found_item_backup_20260606;
```

---

## 完成确认

- [ ] `DESCRIBE found_item` 确认 `claimed_by_uid` 和 `claimed_at` 已添加
- [ ] `SELECT ... FROM found_item LIMIT 1` 确认存量数据字段为 NULL
- [ ] 重启 Flask 应用后，新代码可以读写这两个字段

**迁移完成后，继续部署后续代码变更即可启用认领状态筛选功能。**
