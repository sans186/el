# 数据库物品分类查询指导文档

## 说明

当前系统中物品分类嵌入在 `description` 字段中（格式：`【类别】数码`），没有独立的 `category` 列。
以下 SQL 从 `description` 中提取分类值。

## 查询语句（手动执行）

```sql
-- 方法 1：从 description 中提取【类别】后的值
SELECT DISTINCT
  TRIM(SUBSTRING_INDEX(SUBSTRING_INDEX(description, '【类别】', -1), '；', 1)) AS category
FROM found_item
WHERE description LIKE '%【类别】%'
UNION
SELECT DISTINCT
  TRIM(SUBSTRING_INDEX(SUBSTRING_INDEX(description, '【类别】', -1), '；', 1)) AS category
FROM lost_item
WHERE description LIKE '%【类别】%'
ORDER BY category;
```

```sql
-- 方法 2：如果方法 1 提取不准确，使用更通用的方式查看所有描述样例
SELECT found_id, description FROM found_item WHERE description LIKE '%【类别】%' LIMIT 20;
SELECT lost_id, description FROM lost_item WHERE description LIKE '%【类别】%' LIMIT 20;
```

```sql
-- 方法 3：分别查询两类表的去重分类
-- 招领表 (found_item)
SELECT DISTINCT
  TRIM(SUBSTRING_INDEX(SUBSTRING_INDEX(description, '【类别】', -1), '；', 1)) AS category,
  COUNT(*) AS cnt
FROM found_item
WHERE description LIKE '%【类别】%'
GROUP BY category
ORDER BY cnt DESC;

-- 寻物表 (lost_item)
SELECT DISTINCT
  TRIM(SUBSTRING_INDEX(SUBSTRING_INDEX(description, '【类别】', -1), '；', 1)) AS category,
  COUNT(*) AS cnt
FROM lost_item
WHERE description LIKE '%【类别】%'
GROUP BY category
ORDER BY cnt DESC;
```

## 固定分类列表（已统一到所有界面）

以下 7 个固定分类已硬编码到前端 HTML 和后端过滤逻辑中：

| 固定分类 | 映射的旧别名 |
|---------|-------------|
| 证件 | 身份证、学生证、校园卡、银行卡、公交卡 |
| 数码/电子 | 数码、电子、电子产品、手机、电脑、平板、耳机、充电宝 |
| 书籍/文具 | 书籍、文具、教材、本子 |
| 服饰/箱包 | 服饰、箱包、衣物 |
| 生活用品 | 水杯、雨伞、钥匙 |
| 运动器材 | 运动 |
| 其他 | 其他任何未匹配的值 |

## 执行后

数据库查询结果仅供参考。前端已统一使用上述固定分类列表，旧分类会自动映射到新固定分类。
