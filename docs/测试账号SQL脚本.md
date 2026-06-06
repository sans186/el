# 测试账号 SQL 脚本

> **重要提示**：此文件仅作为 SQL 脚本的参考文档，请勿直接修改数据库。执行前请确保已在 `direct` 模式下连接数据库，并做好备份。

## 执行说明

1. 确保 MySQL 服务已启动，且已选择 `ourproject` 数据库
2. `roles` 表需已包含 `station_manager` 和 `admin` 两条角色记录（如未初始化，先执行下方"角色初始化"部分）
3. 以下 SQL 需在**同一个数据库连接会话**中执行，因为使用了 `@uid` 变量传递 `LAST_INSERT_ID()`
4. 脚本使用 `INSERT IGNORE` 保证幂等性，重复执行不会产生重复数据

---

## 一、角色初始化（如 roles 表为空则先执行）

```sql
INSERT IGNORE INTO roles (name, description) VALUES
('user', '普通用户'),
('station_manager', '站点管理者'),
('admin', '系统管理员');
```

---

## 二、创建管理者账号（5个，station_manager 角色）

```sql
-- ============================================================
-- 管理者01
-- ============================================================
INSERT IGNORE INTO account (email, password) VALUES (
    'manager01@campus-trust.com',
    '$2b$12$dmZ8RGLM5twrzN3JW6p39.btsyzUViZbZ.QPahJPWu0pfxa7h6rVa'
);
SET @uid = (SELECT uid FROM account WHERE email = 'manager01@campus-trust.com');
INSERT IGNORE INTO user (uid, username, age, gender, campus) VALUES (@uid, '管理者01', 0, '未设置', 0);
INSERT IGNORE INTO user_roles (uid, role_id) SELECT @uid, id FROM roles WHERE name = 'station_manager';

-- ============================================================
-- 管理者02
-- ============================================================
INSERT IGNORE INTO account (email, password) VALUES (
    'manager02@campus-trust.com',
    '$2b$12$BySGfQKX2yglK.NmPb0V5eOsrc14Xj7ZRYQCcA7PGRW8zCvzI2x2.'
);
SET @uid = (SELECT uid FROM account WHERE email = 'manager02@campus-trust.com');
INSERT IGNORE INTO user (uid, username, age, gender, campus) VALUES (@uid, '管理者02', 0, '未设置', 0);
INSERT IGNORE INTO user_roles (uid, role_id) SELECT @uid, id FROM roles WHERE name = 'station_manager';

-- ============================================================
-- 管理者03
-- ============================================================
INSERT IGNORE INTO account (email, password) VALUES (
    'manager03@campus-trust.com',
    '$2b$12$nUZhhU1etw5DmMacrK9QSuw317dh.CHOu0671gIFYPOS.VGRWRpAa'
);
SET @uid = (SELECT uid FROM account WHERE email = 'manager03@campus-trust.com');
INSERT IGNORE INTO user (uid, username, age, gender, campus) VALUES (@uid, '管理者03', 0, '未设置', 0);
INSERT IGNORE INTO user_roles (uid, role_id) SELECT @uid, id FROM roles WHERE name = 'station_manager';

-- ============================================================
-- 管理者04
-- ============================================================
INSERT IGNORE INTO account (email, password) VALUES (
    'manager04@campus-trust.com',
    '$2b$12$5b/jYahkTtsEYFHmU1xUb.LHITbqsj3P/sKwUcv8htjG6rrm4vdQi'
);
SET @uid = (SELECT uid FROM account WHERE email = 'manager04@campus-trust.com');
INSERT IGNORE INTO user (uid, username, age, gender, campus) VALUES (@uid, '管理者04', 0, '未设置', 0);
INSERT IGNORE INTO user_roles (uid, role_id) SELECT @uid, id FROM roles WHERE name = 'station_manager';

-- ============================================================
-- 管理者05
-- ============================================================
INSERT IGNORE INTO account (email, password) VALUES (
    'manager05@campus-trust.com',
    '$2b$12$bxF/UID7TZ6yplxW3ZA06OrlrTgIfz/hWTDsI.l6GpdmJiFfJnS1e'
);
SET @uid = (SELECT uid FROM account WHERE email = 'manager05@campus-trust.com');
INSERT IGNORE INTO user (uid, username, age, gender, campus) VALUES (@uid, '管理者05', 0, '未设置', 0);
INSERT IGNORE INTO user_roles (uid, role_id) SELECT @uid, id FROM roles WHERE name = 'station_manager';
```

---

## 三、创建开发者账号（5个，admin 角色）

```sql
-- ============================================================
-- 开发者01
-- ============================================================
INSERT IGNORE INTO account (email, password) VALUES (
    'dev01@campus-trust.com',
    '$2b$12$MYmH3ozFrojyqaDQpujSbeZI7wJGQoR9fi18fp2oZ35xS8S7uWLz.'
);
SET @uid = (SELECT uid FROM account WHERE email = 'dev01@campus-trust.com');
INSERT IGNORE INTO user (uid, username, age, gender, campus) VALUES (@uid, '开发者01', 0, '未设置', 0);
INSERT IGNORE INTO user_roles (uid, role_id) SELECT @uid, id FROM roles WHERE name = 'admin';

-- ============================================================
-- 开发者02
-- ============================================================
INSERT IGNORE INTO account (email, password) VALUES (
    'dev02@campus-trust.com',
    '$2b$12$a4wnJDrhMUhDPNuT.qPGxOnqHgL6DInJWzADELihfwAv1rKtwliem'
);
SET @uid = (SELECT uid FROM account WHERE email = 'dev02@campus-trust.com');
INSERT IGNORE INTO user (uid, username, age, gender, campus) VALUES (@uid, '开发者02', 0, '未设置', 0);
INSERT IGNORE INTO user_roles (uid, role_id) SELECT @uid, id FROM roles WHERE name = 'admin';

-- ============================================================
-- 开发者03
-- ============================================================
INSERT IGNORE INTO account (email, password) VALUES (
    'dev03@campus-trust.com',
    '$2b$12$rvsB1w0VuGsmQnH6CEw8FeE.YYywozeRTsBtdwv7gf4dUDPEsuvXu'
);
SET @uid = (SELECT uid FROM account WHERE email = 'dev03@campus-trust.com');
INSERT IGNORE INTO user (uid, username, age, gender, campus) VALUES (@uid, '开发者03', 0, '未设置', 0);
INSERT IGNORE INTO user_roles (uid, role_id) SELECT @uid, id FROM roles WHERE name = 'admin';

-- ============================================================
-- 开发者04
-- ============================================================
INSERT IGNORE INTO account (email, password) VALUES (
    'dev04@campus-trust.com',
    '$2b$12$W3s2nqxPE2ZZ71KVU1h4ceY45zexBEDqqZS3Ei30rPDuihf9E/XTC'
);
SET @uid = (SELECT uid FROM account WHERE email = 'dev04@campus-trust.com');
INSERT IGNORE INTO user (uid, username, age, gender, campus) VALUES (@uid, '开发者04', 0, '未设置', 0);
INSERT IGNORE INTO user_roles (uid, role_id) SELECT @uid, id FROM roles WHERE name = 'admin';

-- ============================================================
-- 开发者05
-- ============================================================
INSERT IGNORE INTO account (email, password) VALUES (
    'dev05@campus-trust.com',
    '$2b$12$.2mab3kStcxLv6oLjpVXyexMUo05Vr6T3ZT6nEZWFZmIIXwnu0vVW'
);
SET @uid = (SELECT uid FROM account WHERE email = 'dev05@campus-trust.com');
INSERT IGNORE INTO user (uid, username, age, gender, campus) VALUES (@uid, '开发者05', 0, '未设置', 0);
INSERT IGNORE INTO user_roles (uid, role_id) SELECT @uid, id FROM roles WHERE name = 'admin';
```

---

## 四、验证 SQL（执行后检查）

```sql
-- 查看新创建的账号
SELECT a.uid, a.email, u.username, GROUP_CONCAT(r.name) AS roles
FROM account a
JOIN user u ON a.uid = u.uid
LEFT JOIN user_roles ur ON a.uid = ur.uid
LEFT JOIN roles r ON ur.role_id = r.id
WHERE a.email LIKE '%@campus-trust.com'
GROUP BY a.uid, a.email, u.username
ORDER BY a.uid;
```

预期输出 10 行，其中 5 个 `station_manager`、5 个 `admin`。

---

## 五、清理 SQL（如需删除测试账号）

```sql
DELETE FROM account WHERE email LIKE '%@campus-trust.com';
-- user 和 user_roles 表会通过 ON DELETE CASCADE 自动级联删除
```

---

## 涉及的表结构说明

| 表名 | 作用 | 关键字段 |
|------|------|----------|
| `account` | 登录凭证 | uid(PK, AUTO_INCREMENT), email(UNIQUE), password(bcrypt) |
| `user` | 用户资料 | uid(PK, FK→account.uid), username, campus, credit_score |
| `roles` | 角色定义 | id(PK), name(UNIQUE): user/station_manager/admin |
| `user_roles` | 用户-角色关联 | uid(FK), role_id(FK), 联合唯一约束(uid, role_id) |

密码使用 bcrypt 加密（12 轮 salt），与 `blueprints/auth.py` 中的 `get_hash_password()` 方法一致。
