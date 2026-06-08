# 数据库变更文档 — 独立卡片红点逻辑

## 变更说明

为支持 AI 匹配界面中**每个卡片独立控制红点**，需要新增 `user_card_read_status` 表来追踪用户对单个卡片的已读状态。

## 新建表

```sql
-- 创建单卡片已读状态表
CREATE TABLE IF NOT EXISTS user_card_read_status(
    id INT AUTO_INCREMENT PRIMARY KEY,
    uid INT NOT NULL COMMENT '用户ID',
    item_type VARCHAR(10) NOT NULL COMMENT '物品类型: lost 或 found',
    item_id INT NOT NULL COMMENT '物品ID (lost_id 或 found_id)',
    read_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '标记已读时间',
    UNIQUE KEY unique_user_card (uid, item_type, item_id),
    INDEX idx_uid (uid)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户单卡片已读状态（独立红点逻辑）';
```

## 表结构说明

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | INT AUTO_INCREMENT | 主键 |
| `uid` | INT NOT NULL | 用户 ID，关联 `user` 表 |
| `item_type` | VARCHAR(10) | `'lost'` 或 `'found'` |
| `item_id` | INT | 物品 ID（`lost_id` 或 `found_id`） |
| `read_at` | DATETIME | 标记已读的时间 |

唯一键 `(uid, item_type, item_id)` 确保同一用户对同一物品只记录一次已读状态。

## 业务逻辑

### 卡片红点判定
一个卡片显示红点（`is_new_match = true`）的条件：
1. 卡片创建时间晚于用户最后访问匹配页面的时间（`last_match_view_time`）
2. **且**该卡片不在 `user_card_read_status` 表中（即未被单独标记为已读）

### 红点消失
- **进入匹配页面**：调用 `POST /match/api/mark-as-read` → 更新 `last_match_view_time = NOW()` → 所有卡片红点消失（全局清除）
- **点击单个卡片**：调用 `POST /match/api/mark-card-read` → 在 `user_card_read_status` 中插入记录 → 仅该卡片红点消失

### 铃铛红点
`GET /match/api/has-new-matches` 优先检查 `user_card_read_status` 表中是否有未读卡片：
- 遍历 `match_result` 中的所有 `(lost_id, found_id)` 对
- 如果任一 ID 不在 `user_card_read_status` 中 → `has_new = true`
- 降级方案：如果表不存在，回退到原有的 `last_match_view_time` 逻辑

## 兼容性

- 所有 DAL 方法对 `user_card_read_status` 表不存在的情况有 `try/except` 降级处理
- 不需要迁移历史数据，新表为空时所有卡片均视为"未读"
- 保留 `last_match_view_time` 字段不变

## 执行方式

在 MySQL 客户端中执行上述 CREATE TABLE 语句即可。推荐在部署前手动执行：

```bash
mysql -u your_user -p your_database < migration_add_user_card_read_status.sql
```
