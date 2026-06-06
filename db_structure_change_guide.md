# 数据库结构修改指导文档

## 概述

为实现 AI 匹配页面的红点通知功能，需要在 `user` 表中新增一个字段来记录用户最后一次查看匹配页面的时间。

## 变更内容

### 新增字段

| 表名 | 字段名 | 类型 | 默认值 | 说明 |
|------|--------|------|--------|------|
| `user` | `last_match_view_time` | `DATETIME` | `NULL` | 用户最后一次打开 AI 匹配页面的时间 |

### 执行 SQL

```sql
-- 添加字段
ALTER TABLE `user`
  ADD COLUMN `last_match_view_time` DATETIME DEFAULT NULL
  COMMENT '用户最后一次查看AI匹配页面的时间';

-- 验证
DESCRIBE `user`;
SELECT uid, last_match_view_time FROM `user` LIMIT 5;
```

### 为什么只需要这一个字段

本项目没有独立的 `match_result` 表（匹配结果通过 `try_match_lost_found()` 实时计算）。
"新匹配"的定义基于：

- **已匹配卡片**：`found_item.create_time > user.last_match_view_time` → 该 found_item 对用户来说是"新的"
- **未匹配卡片**：`lost_item.create_time > user.last_match_view_time` → 该 lost_item 是"新发布的"
- **铃铛红点**：存在任何上述条件满足时点亮

### 注意事项

1. **备份**：执行 ALTER 前请备份数据库。
2. **兼容性**：`DEFAULT NULL` 确保现有行不受影响。`last_match_view_time IS NULL` 时，所有匹配都视为"新匹配"。
3. **API 网关模式**：如果项目运行在 `DATABASE_MODE=api` 下，此 ALTER 需要通过 API 网关对应的管理后台执行，或联系 DBA 直接在共享数据库中执行。
4. **主键名**：本表主键为 `uid`。如果主键名不同，请调整 SQL。

### 回滚

```sql
ALTER TABLE `user` DROP COLUMN `last_match_view_time`;
```
