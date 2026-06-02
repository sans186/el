# 线下点管理者功能 — 实现计划

## 概述

**目标**：实现线下失物招领点的管理者页面及相关功能，让管理处教师/工作人员能够管理送往其站点的失物，包括登记接收、管理库存、确认认领等操作。

**当前状态**：
- 线下站点数据存在于 `data/offline_stations.json`（静态 JSON，8 个站点）
- 数据库中没有 `stations` 表、没有角色系统、`found_item` 表没有 `station_id` 字段
- 现有的 `/find/navigate` 页面只展示附近站点，没有后续的站点端管理
- README 中提到计划做"管理处后台"但尚未实现

**角色定位**：
- **普通用户**：发布失物、报告拾物、浏览商品（已实现）
- **站点管理者**（新增）：管理某个线下招领点的失物，登记、确认、移交
- **系统管理员**（后续迭代）：平台运营，管理站点和用户

---

## 一、数据库变更

### 1.1 新建 `roles` 表 — 角色定义

```sql
CREATE TABLE IF NOT EXISTS roles (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(50) NOT NULL UNIQUE COMMENT '角色名称: user, station_manager, admin',
    description VARCHAR(255) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 初始数据
INSERT INTO roles (name, description) VALUES
    ('user', '普通用户'),
    ('station_manager', '线下点管理者'),
    ('admin', '系统管理员');
```

### 1.2 新建 `user_roles` 表 — 用户-角色关联（多对多）

```sql
CREATE TABLE IF NOT EXISTS user_roles (
    id INT AUTO_INCREMENT PRIMARY KEY,
    uid INT NOT NULL,
    role_id INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (uid) REFERENCES user(uid) ON DELETE CASCADE,
    FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE CASCADE,
    UNIQUE KEY uk_uid_role (uid, role_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

### 1.3 新建 `stations` 表 — 将线下站点从 JSON 迁移到数据库

```sql
CREATE TABLE IF NOT EXISTS stations (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL COMMENT '站点名称',
    campus INT NOT NULL DEFAULT 0 COMMENT '所属校区: 0=未设置,1=鼓楼,2=仙林,3=苏州,4=浦口',
    address VARCHAR(500) NOT NULL COMMENT '详细地址',
    longitude DOUBLE NOT NULL COMMENT '经度',
    latitude DOUBLE NOT NULL COMMENT '纬度',
    phone VARCHAR(50) DEFAULT NULL COMMENT '联系电话',
    description TEXT COMMENT '站点描述/备注',
    is_active BOOLEAN NOT NULL DEFAULT TRUE COMMENT '是否启用',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

### 1.4 新建 `station_managers` 表 — 站点-管理者关联

```sql
CREATE TABLE IF NOT EXISTS station_managers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    station_id INT NOT NULL,
    uid INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (station_id) REFERENCES stations(id) ON DELETE CASCADE,
    FOREIGN KEY (uid) REFERENCES user(uid) ON DELETE CASCADE,
    UNIQUE KEY uk_station_uid (station_id, uid)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

### 1.5 修改 `found_item` 表 — 新增站点关联字段

```sql
-- 新增：站点ID（物品被送往哪个站点）
ALTER TABLE found_item ADD COLUMN station_id INT DEFAULT NULL
    COMMENT '关联的线下站点ID，NULL表示未送往站点';
ALTER TABLE found_item ADD COLUMN handover_action VARCHAR(50) NOT NULL DEFAULT 'keep_in_place'
    COMMENT '发现者选择的操作: keep_in_place(留在原地), take_to_station(送去站点)';

-- 新增：站点端状态追踪
ALTER TABLE found_item ADD COLUMN station_status VARCHAR(50) DEFAULT NULL
    COMMENT '站点端状态: pending_review(待审核), available(可领取), claimed(已领取), expired(已过期)';
ALTER TABLE found_item ADD COLUMN station_received_at TIMESTAMP NULL
    COMMENT '站点确认接收时间';
ALTER TABLE found_item ADD COLUMN station_confirmed_by INT DEFAULT NULL
    COMMENT '确认接收的管理者uid';

-- 索引
ALTER TABLE found_item ADD INDEX idx_station_id (station_id);
ALTER TABLE found_item ADD INDEX idx_station_status (station_status);
```

### 1.6 新建 `station_item_log` 表 — 站点物品操作日志

```sql
CREATE TABLE IF NOT EXISTS station_item_log (
    id INT AUTO_INCREMENT PRIMARY KEY,
    found_id INT NOT NULL,
    station_id INT NOT NULL,
    operator_uid INT NOT NULL COMMENT '操作者uid（管理者）',
    action VARCHAR(50) NOT NULL COMMENT '操作: received(接收), confirmed(确认), released(发放), rejected(退回), remarked(备注)',
    detail TEXT COMMENT '操作备注',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (found_id) REFERENCES found_item(found_id) ON DELETE CASCADE,
    FOREIGN KEY (station_id) REFERENCES stations(id) ON DELETE CASCADE,
    FOREIGN KEY (operator_uid) REFERENCES user(uid) ON DELETE CASCADE,
    INDEX idx_found_id (found_id),
    INDEX idx_station_id (station_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

### 1.7 数据迁移脚本

```python
# scripts/migrate_stations.py
# 将 data/offline_stations.json 中的数据导入 stations 表
# 同时为指定用户赋予 station_manager 角色（手动配置）
```

---

## 二、SQL 层新增

### 2.1 `SQL/Station_SQL.py` — 新建（站点相关所有数据库操作）

```python
class Station_SQL(MySQL):
    """线下站点与管理者业务"""

    # ---- 站点 CRUD ----
    def get_all_stations(self, active_only=True)
    def get_station_by_id(self, station_id)
    def get_stations_by_campus(self, campus)
    def create_station(self, name, campus, address, lng, lat, phone, description)
    def update_station(self, station_id, **kwargs)
    def toggle_station_active(self, station_id, is_active)

    # ---- 管理者 ----
    def get_station_managers(self, station_id)
    def get_managed_stations(self, uid)           # 获取某用户管理的所有站点
    def add_manager(self, station_id, uid)
    def remove_manager(self, station_id, uid)
    def is_station_manager(self, uid, station_id)  # 权限校验

    # ---- 用户角色 ----
    def get_user_roles(self, uid)
    def has_role(self, uid, role_name)
    def assign_role(self, uid, role_name)
    def revoke_role(self, uid, role_name)

    # ---- 站点物品 ----
    def get_station_items(self, station_id, status=None, limit=20, offset=0)
    def get_station_items_count(self, station_id, status=None)
    def get_items_pending_review(self, station_id)
    def receive_item(self, found_id, station_id, operator_uid)    # 确认接收
    def confirm_pickup(self, found_id, station_id, operator_uid)  # 确认领取
    def reject_item(self, found_id, station_id, operator_uid, reason)
    def update_item_remark(self, found_id, remark)

    # ---- 日志 ----
    def get_item_logs(self, found_id)
    def get_station_logs(self, station_id, limit=50, offset=0)

    # ---- 统计 ----
    def get_station_stats(self, station_id)
    # 返回: total_received, total_claimed, pending_review, available
```

### 2.2 `SQL/Find_SQL.py` — 修改（适配站点关联）

在现有的 `report_found_item()` 方法中新增参数：
```python
def report_found_item(self, finder_uid, found_time, location, description, images,
                      station_id=None, handover_action='keep_in_place'):
    # station_id 和 handover_action 为新增可选参数
    # 如果 handover_action == 'take_to_station'，同时设置 station_status = 'pending_review'
```

### 2.3 `SQL/SQL_config.py` — 修改

在 `TABLES` 字典中新增 4 个表的 DDL，在 `UPGRADE_STATEMENTS` 中新增所有 ALTER TABLE 和新表创建语句。

---

## 三、后端路由

### 3.1 新建 `blueprints/station.py` — 站点管理蓝图

```python
station_bp = Blueprint("station", __name__, url_prefix='/station')
```

#### 3.1.1 管理者页面路由（HTML 渲染）

| 路由 | 方法 | 说明 |
|---|---|---|
| `/station` | GET | 管理者入口：如果只管理一个站点直接跳转，多个则显示选择页 |
| `/station/<int:station_id>` | GET | 站点管理主页（仪表盘） |
| `/station/<int:station_id>/items` | GET | 站点物品列表页 |
| `/station/<int:station_id>/items/<int:found_id>` | GET | 站点端物品详情页 |
| `/station/<int:station_id>/register` | GET | 站点端直接登记物品页面（路人直接送到站点） |

#### 3.1.2 站点管理 API（JSON）

| 路由 | 方法 | 说明 |
|---|---|---|
| `/api/station/<int:station_id>/dashboard` | GET | 仪表盘数据（各状态物品数、近期操作日志等） |
| `/api/station/<int:station_id>/items` | GET | 分页获取站点物品列表 `?status=&page=&limit=` |
| `/api/station/<int:station_id>/items/<int:found_id>` | GET | 物品详情（含日志） |
| `/api/station/<int:station_id>/items/<int:found_id>/receive` | POST | 确认接收物品（`pending_review` → `available`） |
| `/api/station/<int:station_id>/items/<int:found_id>/release` | POST | 确认发放/领取（`available` → `claimed`） |
| `/api/station/<int:station_id>/items/<int:found_id>/reject` | POST | 退回物品（`pending_review` → 拒绝，记录原因） |
| `/api/station/<int:station_id>/items/<int:found_id>/remark` | POST | 添加备注 |
| `/api/station/<int:station_id>/register` | POST | 站点端直接登记新物品（路人把东西送到站点，管理者帮忙登记） |
| `/api/station/<int:station_id>/stats` | GET | 站点统计数据 |
| `/api/station/<int:station_id>/logs` | GET | 操作日志分页列表 |

### 3.2 权限校验装饰器

```python
# blueprints/station.py

def required_station_manager(func):
    """校验当前用户是否为任何站点的管理者"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get('login') or not session.get('uid'):
            return redirect(url_for('auth.login'))
        uid = session.get('uid')
        station_sql = Station_SQL()
        if not station_sql.has_role(uid, 'station_manager'):
            flash("您没有站点管理权限", "error")
            return redirect(url_for('index'))
        return func(*args, **kwargs)
    return wrapper

def required_station_access(func):
    """校验当前用户是否有权管理指定站点"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get('login') or not session.get('uid'):
            return redirect(url_for('auth.login'))
        uid = session.get('uid')
        station_id = kwargs.get('station_id')
        station_sql = Station_SQL()
        if not station_sql.is_station_manager(uid, station_id):
            return jsonify({"code": -1, "message": "无权访问此站点"}), 403
        return func(*args, **kwargs)
    return wrapper
```

### 3.3 修改 `blueprints/find.py` — 关联站点

在 `/find/upload` POST 中，当 `action == 'take_to_station'` 时：
```python
# 获取最近的站点 ID（如果用户选择了某个站点）
station_id = request.form.get('station_id')  # 新增参数
# 传递给 Find_SQL.report_found_item()
```

### 3.4 在 `src/app.py` 中注册新蓝图

```python
from blueprints.station import station_bp
app.register_blueprint(station_bp, url_prefix='/station')
```

---

## 四、模板与前段

### 4.1 `templates/station/dashboard.html` — 管理者仪表盘

**页面布局**（延续现有设计风格）：
```
┌────────────────────────────────┐
│  ← 返回    站点名称    ⚙ 设置  │  顶栏
├────────────────────────────────┤
│  ┌──────┐ ┌──────┐ ┌──────┐   │
│  │ 待审核│ │ 可领取│ │ 已领取│   │  统计卡片
│  │  3   │ │  12  │ │  45  │   │
│  └──────┘ └──────┘ └──────┘   │
├────────────────────────────────┤
│  快捷操作                       │
│  [+ 登记物品]  [查看全部物品]    │  操作按钮
├────────────────────────────────┤
│  待处理（待审核物品）            │
│  ┌─────────────────────────┐  │
│  │ 📱 iPhone 13 · 张三送来   │  │  物品卡片列表
│  │ 仙林教学楼 · 2小时前      │  │  (点击展开详情/操作)
│  │ [确认接收] [退回]         │  │
│  └─────────────────────────┘  │
│  ┌─────────────────────────┐  │
│  │ 🎧 AirPods · 李四送来    │  │
│  │ ...                      │  │
│  └─────────────────────────┘  │
├────────────────────────────────┤
│  最近操作记录                   │
│  - 14:30 王五 领取了 MacBook   │
│  - 12:00 管理员 确认接收 耳机  │
│  ...                           │
└────────────────────────────────┘
```

**涉及技术**：
- 使用 Jinja2 模板继承 `layouts/base.html`（但隐藏底部 tab bar，显示管理者顶栏）
- 初始数据通过模板渲染，后续操作通过 AJAX API
- CSS 延续现有风格（卡片+圆角+阴影）

### 4.2 `templates/station/items.html` — 物品列表页

功能：
- 按状态筛选（tab 切换：全部/待审核/可领取/已领取）
- 搜索（按物品描述关键词）
- 分页加载
- 点击进入详情

### 4.3 `templates/station/item_detail.html` — 物品详情页

功能：
- 物品完整信息（描述、发现时间/地点、图片）
- 发现者信息（可点击查看用户主页）
- 操作历史日志
- 管理者操作按钮（根据当前状态显示不同操作）：
  - `pending_review`: [确认接收] [退回（填写原因）]
  - `available`: [确认领取] [添加备注]
  - `claimed`: 只读 + 日志

### 4.4 `templates/station/register.html` — 站点端登记页面

功能：
- 管理者帮路人登记物品（路人直接把东西交到站点，不走线上流程）
- 表单：物品名称、描述、图片（拍照或上传）、发现地点、发现时间
- 提交后直接标记为 `available`（跳过 `pending_review`，因为管理者当面确认了）

### 4.5 `templates/station/select.html` — 站点选择页

当一个管理者管理多个站点时，显示选择页面，列出其管理的所有站点卡片。

### 4.6 修改 `templates/layouts/base.html` — 管理者入口

在现有的底部 tab 栏或用户菜单中，为站点管理者增加一个入口：
```html
{% if session.get('is_station_manager') %}
<!-- 在用户头像旁边或"我的"页面顶部显示"站点管理"入口 -->
<a href="/station" class="manager-entry">
    <svg>管理图标</svg>
    <span>站点管理</span>
</a>
{% endif %}
```

### 4.7 前端 JS — `static/js/station/` 目录

| 文件 | 功能 |
|---|---|
| `station/dashboard.js` | 仪表盘交互：统计数字加载、待处理列表刷新 |
| `station/items.js` | 物品列表：筛选、搜索、分页、批量操作 |
| `station/item-detail.js` | 物品详情页操作：确认接收、确认领取、退回、备注 |
| `station/register.js` | 站点端登记表单：拍照、提交 |

---

## 五、管理者入口与导航

### 5.1 Session 增强

在用户登录后，检查用户是否具有 `station_manager` 角色，将结果存入 session：

```python
# blueprints/auth.py login 函数中新增
station_sql = Station_SQL()
session['is_station_manager'] = station_sql.has_role(uid, 'station_manager')
if session['is_station_manager']:
    session['managed_stations'] = station_sql.get_managed_stations(uid)
```

### 5.2 入口位置

| 位置 | 说明 |
|---|---|
| 个人主页 `/user/<uid>` | 在功能菜单中新增"站点管理"入口（仅管理者可见） |
| 首页顶栏 | 在 `topbar-actions` 中新增管理图标按钮（仅管理者可见） |
| 底部 tab（可选） | 不考虑，管理者功能独立页面 |

### 5.3 管理者视图的页面布局

管理者页面**不使用**普通用户的底部 tab bar 和 FAB 按钮，而是使用独立的顶栏导航，包含：
- 返回按钮 + 当前站点名称
- 通知图标（待审核数量 badge）
- 设置入口

---

## 六、工作流程

### 6.1 发现者 → 站点（现有流程，增强）

```
用户发现失物 → 选择"送去附近招领点"
    → 导航到站点 → 到达后，站点管理者确认接收
    → 物品状态: pending_review → (管理者确认) → available
```

### 6.2 失主 → 站点（认领流程）

```
失主看到匹配 → 发起认领请求 → 发现者确认匹配
    → 失主前往站点领取 → 站点管理者确认身份 → 确认发放
    → 物品状态: available → claimed
    → 同步更新 found_item.status = 'claimed'
    → 记录 handover_success_count
```

### 6.3 路人直接送到站点（新流程）

```
路人把捡到的物品直接送到站点 → 管理者在站点端登记
    → 物品状态直接为 available（跳过审核，因为实物已在站点）
    → 系统记录登记人和站点信息
```

### 6.4 物品状态流转图

```
路人线上报告(keep_in_place)    路人线上报告(take_to_station)    路人直接送到站点
        │                              │                              │
        ▼                              ▼                              ▼
   [pending]                     [pending_review]              [available]
        │                              │                              │
        │                     ┌───────┼───────┐                      │
        │                     │       │       │                      │
        │                     ▼       ▼       ▼                      │
        │               [available] [rejected] [备注]                │
        │                     │                                      │
        └─────────────────────┤                                      │
                              ▼                                      ▼
                          [claimed]                            [claimed]
```

---

## 七、实现步骤

### 第 1 步：数据库（~30 min）
- [ ] `SQL/SQL_config.py` — 在 `TABLES` 中新增 `roles`、`user_roles`、`stations`、`station_managers`、`station_item_log` 表的 DDL
- [ ] `SQL/SQL_config.py` — 在 `UPGRADE_STATEMENTS` 中新增所有 ALTER TABLE 和新表创建语句
- [ ] `SQL/SQL_config.py` — `found_item` 表新增 `station_id`、`handover_action`、`station_status`、`station_received_at`、`station_confirmed_by` 列
- [ ] 编写 `scripts/migrate_stations.py` 迁移脚本（JSON → DB，插入默认角色）

### 第 2 步：SQL 层（~45 min）
- [ ] `SQL/Station_SQL.py` — **新建**，实现所有站点管理相关数据库方法
- [ ] `SQL/Find_SQL.py` — 修改 `report_found_item()` 支持 `station_id` 和 `handover_action` 参数
- [ ] `SQL/User_SQL.py` — 可选：新增 `get_user_by_uid_basic()` 用于管理者查看用户基础信息

### 第 3 步：后端路由（~45 min）
- [ ] `blueprints/station.py` — **新建**，实现所有站点管理页面和 API 路由
- [ ] `blueprints/auth.py` — 修改 `login()` 函数，登录时设置 `session['is_station_manager']`
- [ ] `blueprints/find.py` — 修改 `/find/upload`，传递 `station_id`
- [ ] `src/app.py` — 注册 `station_bp` 蓝图

### 第 4 步：模板与前段（~60 min）
- [ ] `templates/station/dashboard.html` — **新建**，管理者仪表盘
- [ ] `templates/station/items.html` — **新建**，物品列表页
- [ ] `templates/station/item_detail.html` — **新建**，物品详情+操作页
- [ ] `templates/station/register.html` — **新建**，站点端登记页
- [ ] `templates/station/select.html` — **新建**，多站点选择页
- [ ] `templates/layouts/base.html` — 增加管理者入口（条件渲染）
- [ ] `templates/user/profile.html` — 功能菜单中增加"站点管理"入口（仅管理者可见）
- [ ] `static/js/station/` — **新建目录**，编写管理者端 JS 模块

### 第 5 步：权限与安全（~20 min）
- [ ] 所有管理者 API 校验 `is_station_manager` 和 `is_station_manager(uid, station_id)`
- [ ] 管理者只能操作自己站点的物品
- [ ] 敏感操作（确认领取、退回）记录操作日志

### 第 6 步：测试验证（~30 min）
- [ ] 普通用户看不到管理者入口
- [ ] 管理者登录后能看到站点管理入口
- [ ] 管理者能查看自己站点的仪表盘和物品列表
- [ ] 确认接收物品：`pending_review` → `available`
- [ ] 确认领取物品：`available` → `claimed`
- [ ] 退回物品（填原因）
- [ ] 站点端直接登记物品
- [ ] 操作日志正确记录
- [ ] 权限校验：管理者不能操作其他站点的物品

---

## 八、涉及文件清单

| 文件 | 操作 | 说明 |
|---|---|---|
| **SQL 层** | | |
| `SQL/SQL_config.py` | 修改 | 新增表 DDL + 升级语句 + ALTER TABLE |
| `SQL/Station_SQL.py` | **新建** | 站点管理所有数据库方法 |
| `SQL/Find_SQL.py` | 修改 | `report_found_item()` 新增参数 |
| `SQL/User_SQL.py` | 修改 | 可选：新增基础用户查询方法 |
| **后端路由** | | |
| `blueprints/station.py` | **新建** | 站点管理蓝图（页面+API） |
| `blueprints/auth.py` | 修改 | 登录时设置管理者标记 |
| `blueprints/find.py` | 修改 | 上传时传递 station_id |
| `src/app.py` | 修改 | 注册新蓝图 |
| **模板** | | |
| `templates/station/dashboard.html` | **新建** | 仪表盘 |
| `templates/station/items.html` | **新建** | 物品列表 |
| `templates/station/item_detail.html` | **新建** | 物品详情+操作 |
| `templates/station/register.html` | **新建** | 站点端登记 |
| `templates/station/select.html` | **新建** | 多站点选择 |
| `templates/layouts/base.html` | 修改 | 增加管理者入口 |
| `templates/user/profile.html` | 修改 | 菜单增加"站点管理" |
| **前端 JS** | | |
| `static/js/station/dashboard.js` | **新建** | 仪表盘交互 |
| `static/js/station/items.js` | **新建** | 物品列表交互 |
| `static/js/station/item-detail.js` | **新建** | 物品详情操作 |
| `static/js/station/register.js` | **新建** | 登记表单交互 |
| **脚本** | | |
| `scripts/migrate_stations.py` | **新建** | JSON 数据迁移到 DB |
| **静态资源** | | |
| `static/css/station/` | **新建** | 管理者页面专属样式（可选） |

---

## 九、设计注意事项

### 9.1 延续现有风格
- 使用与现有页面一致的配色方案（主色 `#E8734A`，卡片白色背景 + 圆角 + 阴影）
- 采用同样的移动端优先设计（max-width: 600px，底部安全距离）
- 使用相同的 SVG 图标风格

### 9.2 权限安全
- 每次操作都验证 `session['uid']` 和 `is_station_manager`
- 每个站点相关的操作都要检查 `is_station_manager(uid, station_id)`
- API 返回 403 时要给前端合理的错误提示

### 9.3 不影响现有功能
- `found_item` 的新字段全部可 NULL，不影响现有数据
- `handover_action` 默认为 `'keep_in_place'`，兼容现有记录
- 管理者功能是独立蓝图，不与现有路由冲突
- 普通用户看到的所有页面保持不变

### 9.4 后续扩展
- 系统管理员后台（站点管理、管理者分配）
- 站点间物品调拨
- 数据统计图表（每周/每月接收量、领取率等）
- 扫码确认领取（二维码）
- 管理者移动端 PWA
