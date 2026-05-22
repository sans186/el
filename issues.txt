我需要你帮我完善一个校园失物招领平台的 SQL 层（Python + MySQL），基于给定的项目结构和现有代码。请仔细阅读以下所有内容，再给出修改方案和完整代码。

## 一、项目当前结构（文件树）
C:.
│  .env
│  .gitignore
│  issues.txt
│  LICENSE
│  README.md
│  requirement.txt
│
├─.idea
│  │  .gitignore
│  │  jfoot.iml
│  │  misc.xml
│  │  modules.xml
│  │  vcs.xml
│  │  workspace.xml
│  │
│  └─inspectionProfiles
│          profiles_settings.xml
│
├─blueprints
│  │  auth.py
│  │  goods.py
│  │  lost.py
│  │  user.py
│  │  __init__.py
│  │
│  └─__pycache__
│          auth.cpython-313.pyc
│          goods.cpython-313.pyc
│          user.cpython-313.pyc
│          __init__.cpython-313.pyc
│
├─SQL
│  │  Account_SQL.py
│  │  Both_find_and_lost.py
│  │  Find_SQL.py
│  │  Goods_SQL.py
│  │  Lost_SQL.py
│  │  main.py
│  │  SQL_config.py
│  │  User_SQL.py
│  │  __init__.py
│  │
│  └─__pycache__
│          main.cpython-313.pyc
│          SQL_config.cpython-313.pyc
│          __init__.cpython-313.pyc
│
├─src
│  │  app.py
│  │  __init__.py
│  │
│  ├─tools
│  │  │  user_tool.py
│  │  │  __init__.py
│  │  │
│  │  └─__pycache__
│  │          user_tool.cpython-313.pyc
│  │          __init__.cpython-313.pyc
│  │
│  └─__pycache__
│          __init__.cpython-313.pyc
│
├─static
│  ├─css
│  ├─images
│  │      default_avatar.jpg
│  │
│  ├─js
│  │      main.js
│  │
│  ├─users
│  │  └─1
│  │      │  avatar.jpg
│  │      │
│  │      └─upload
│  │          ├─find
│  │          ├─goods
│  │          └─lost
│  └─videos
└─templates

## 二、现有 SQL 相关文件内容（摘要与重点）
### 1. `SQL_config.py`：数据库连接配置及 DDL
- `CONNECTION_INFO` 用环境变量获取密码，数据库名 `ourproject`
- `TABLES` 字典定义了五张表：
  - `account` (uid, phone_number, password, answer, created_at, updated_at)
  - `user` (uid, username, age, gender, campus, lost_posted_count, found_reported_count, handover_success_count, goods_on_sale_count, goods_sold_count, credit_score)
  - `goods` (goods_id, seller_uid, title, description, price, status, create_time)
  - `found_item` (found_id, finder_uid, found_time, found_location, description, status, create_time)
  - `lost_item` (lost_id, owner_uid, last_seen_time, last_seen_location, description, status, create_time)
- **已知问题**：
  - `user` 表中 `gender` 默认值用了中文引号，语法错误。
  - `found_item` 表的 `status` 字段在 DDL 中定义为 `INT NOT NULL DEFAULT 'pending'`，类型与默认值不匹配；代码中按字符串 `'pending'`、`'claimed'` 使用。
  - `goods` 表 `status` 定义为 `INT NOT NULL DEFAULT 'on_sale'`，但代码中 `update_goods_status` 也使用字符串，且 `add_goods` 未指定 status 字段。
  - 请扫描所有 DDL 和代码，确保类型一致、语法正确。

### 2. `main.py`：基类 MySQL 及部分业务方法
- 使用连接池 `pymysqlpool`，提供了 `connect()`、`create_table()`、`delete_table()`、`_increment_user_stat()`，以及 `add_goods()`、`update_goods_status()` 等商品方法。
- `_increment_user_stat` 只能递增+1。
- 全局对象 `mysql_db = MySQL()` 供蓝图调用。

### 3. 各业务 SQL 类
- `Account_SQL`：创建账户、查找账户、修改密码，创建时自动初始化 user 记录和文件目录。
- `User_SQL`：查找用户资料、更新基本字段（username等）。
- `Lost_SQL`：`report_lost_item` 发布寻物启事并插入图片，同时增加 `lost_posted_count`；`delete_lost_item` 删除启事、删除图片、减少 `lost_posted_count`。
- `Find_SQL`：`report_found_item` 捡到失物上报，增加 `found_reported_count`。
- `Both_find_and_lost`：`claim_found_item` 将 `found_item` 标记为 claimed，并增加 finder 的 `handover_success_count`。
- `Goods_SQL`：空类。

### 4. `src/tools/user_tool.py`（你需要查看完整文件）
- 已知提供了 `User_tool(uid)`，方法包括 `new_user()`、`insert_lost_image(lost_id, images)`、`delete_lost_images(lost_id)` 等。在 `Lost_SQL` 中使用。
- 在 `main.py` 的 `add_goods` 等方法中未使用图片，但 `found_item` 目前无图片支持。

## 三、本次迭代需要实现的功能与规则

### 1. 聚焦“发现原地”模式
- 捡到物品的用户可以拍照上传，发布 `found_item`（类似 `lost_item` 的上传）。
- 失主发布寻物启事 `lost_item`。
- 失主看到可能属于自己的 `found_item` 后，发起认领，经过**双方确认**后完成闭环（防止恶意认领）。
- 暂不实现“安全移交到管理处”模式，但数据结构和接口尽量预留扩展性。

### 2. 认领流程设计（需实现）
**为了防范恶意认领，采用“认领请求”机制：**
- 失主浏览 `found_item` 时，可以点击“我可能丢了这件”，发起一个认领请求。
- 需要一张新的 `claim_request` 表，记录请求信息（请求者 uid，对应 found_id，请求时间，状态等）。
- 发现者（finder）在自己的页面能看到针对自己发布的 `found_item` 的认领请求，可以通过一个确认操作（例如“确认是失主”）来同意认领。
- 一旦发现者确认，系统执行：
  - `found_item.status` 变为 `'claimed'`。
  - `finder.handover_success_count +1`，`finder.credit_score +N`（可配置，例如 +30，可在代码中体现）。
  - 失主如果有对应的 `lost_item`（可由失主主动关联或未来自动匹配），将其状态更新为 `'found'`（若自动匹配未实现，则留接口）。
  - 该认领请求标记为已确认。
- 如果一个 `found_item` 有多个认领请求，只有第一个被确认的有效，其余请求自动标记为“已拒绝”或“无效”。
- 发现者也可以拒绝某个认领请求（状态变为“已拒绝”）。
- 原地模式中，双方确认后，失主即可与发现者沟通线下取回（平台仅记录状态，不处理线下交接）。

### 3. 删除逻辑
- `lost_item` 的删除已经实现，但请确保 `_increment_user_stat` 目前只能加1，无法递减。需要增加一个通用的递减或增量方法（如传入 delta 值），并在删除时正确减少 `lost_posted_count`。
- `found_item` 也应支持发布者（发现者）自行删除（例如误报或物品已处理），删除时：
  - 减少 `finder.found_reported_count`。
  - 删除关联的图片（通过 `User_tool` 方法）。
  - 如果有未处理的认领请求，也应一并删除或标记为无效（避免悬挂引用）。
- 管理员删除暂不考虑，但方法可以设计得易于扩展。

### 4. 物品超时自动处理
- 要求：`found_item` 若超过 7 天仍处于 `'pending'` 状态，自动标记为 `'expired'`。
- 实现方式你来决定：可以在查询时动态判断，也可以写定时任务脚本。如果是定时任务，请给出 Python 脚本或 SQL 事件方案，并说明如何部署（例如配合 Supervisor 或 cron）。
- 过期后，任何待处理的认领请求都应标记为“已过期”。

### 5. 为自动匹配预留接口
- 在失主发布新的 `lost_item` 或发现者发布新的 `found_item` 后，需要调用一个函数尝试匹配。
- 现在暂不实现匹配算法，但你要在合适的类中（例如 `Both_find_and_lost`）创建一个方法 `try_match_lost_found(lost_id)` 或 `try_match_found_lost(found_id)`，内部留空或写伪代码，用详细注释说明：将来如何通过时间、地点、描述相似度来关联，以及匹配成功后会触发什么操作（如通知双方、自动建议认领等）。

### 6. 图片支持
- `found_item` 也要像 `lost_item` 一样支持图片上传和存储。
- 你需要检查 `User_tool` 类是否已有通用的图片处理方法，如果没有，需要扩展或新增方法（如 `insert_found_image`、`delete_found_images`），保证与 `lost_item` 一致。
- 存储路径应为 `static/users/{uid}/upload/find/{found_id}/...`，与现有结构中的 `static/users/1/upload/find/` 对应。

### 7. 统计字段维护
- 所有对 `user` 表中统计字段（`lost_posted_count`, `found_reported_count`, `handover_success_count` 等）的增减必须原子化，并在事务中与主要数据操作一起提交。
- 请在 `MySQL` 基类中添加一个通用的 `_change_user_stat(uid, field, delta)` 方法，支持正负值，然后用它替换现有的 `_increment_user_stat`，并更新所有引用。
- 确保所有操作（发布、删除、认领确认等）的计数器变化符合业务逻辑。

## 四、需要你输出的内容
1. **修改后的 SQL 文件**：
   - `SQL_config.py`：修正所有 DDL 语法错误、类型不一致；增加 `claim_request` 表；可能需要增加 `expired` 状态相关字段或修改约束。
   - `main.py`（MySQL 基类）：添加 `_change_user_stat`，调整现有方法（如删除可能需要的递减），添加过期检查方法（如果采用查询时处理）。
   - `Find_SQL.py`：增强 `report_found_item`，支持图片，增加删除方法。
   - `Lost_SQL.py`：修复 `delete_lost_item` 中的递减问题。
   - `Both_find_and_lost.py`：添加完整的认领请求相关方法（发起请求、确认请求、拒绝请求、获取请求列表），添加预留的自动匹配空方法。修改原有的 `claim_found_item`（如果保留，可改为由请求确认内部调用，而非直接认领）。
   - `User_SQL.py`：如果有需要补充的方法。
   - 如需新增文件（如定时任务脚本），也一并给出。
2. **对 `User_tool.py` 的修改建议或补充代码**（如果你无法直接获取文件内容，基于现有使用方式推导出需要的方法并给出实现，我会自行对齐）。
3. **简要说明**：描述主要改动点、状态流转图（lost_item 和 found_item 的合法状态转换）、认领请求的生命周期，以及过期处理的机制。
4. **注意事项**：你做的所有修改都必须与现有接口风格保持一致（类继承 MySQL，方法命名清晰），确保 `mysql_db` 实例可直接使用。

## 五、约束与要求
- 使用 Python 3，MySQL 8.0。
- 所有数据库操作需使用参数化查询，防止 SQL 注入。
- 事务要正确使用，失败时回滚。
- 代码中不要涉及 Flask 蓝图或前端细节，只专注于 SQL 层和工具类。
- 商品（goods）模块本次不需要修改，但不要破坏现有逻辑。
- 生成的代码应可直接粘贴替换，或明确指出新加文件。