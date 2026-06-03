# 开发者管理后台 — 实现计划

## 概述

**目标**：实现系统管理员（开发者）后台管理页面，可以查看系统统计、管理用户角色、管理站点和管理者、处理用户反馈，以及配置系统中的各种参数（信用积分规则、推荐算法权重、匹配阈值等）。

**当前状态**：
- `roles` 表已定义 `admin` 角色，但无任何代码使用
- 登录时没有设置 `session["is_admin"]` 标记
- 无管理后台蓝图、路由、模板
- 大量参数硬编码在各文件中：推荐算法权重（`recommend.py`）、匹配阈值（`Both_find_and_lost.py`）、信用分规则、过期天数等
- 反馈系统的 `is_staff` 从未被设为 `True`，反馈状态从未变更
- 站点管理系统（`station_bp`）提供了一个可复制的实现模式

---

## 一、核心设计

### 1.1 权限模型

```
admin（系统管理员）
├── 可以管理所有站点
├── 可以管理所有用户角色
├── 可以配置系统参数
├── 可以处理所有反馈（is_staff=True）
├── 可以查看系统统计
└── 不管理具体站点的物品（那是 station_manager 的职责）
```

admin 与 station_manager 的**区别**：
- `station_manager`：管理某个线下点的日常物品接收/发放
- `admin`：系统级配置、用户角色分配、站点创建、反馈处理、数据查看

### 1.2 入口

| 位置 | 可见条件 |
|---|---|
| 首页 topbar 图标 | `session.is_admin == True` |
| 个人主页功能菜单 | `session.is_admin == True` |
| 直接访问 `/admin` | `session.is_admin == True` |

### 1.3 导航结构

```
/admin                          → 仪表盘（系统概览统计）
/admin/users                    → 用户管理（列表、角色分配）
/admin/stations                 → 站点管理（创建、编辑、分配管理者）
/admin/feedbacks                → 反馈管理（列表、处理、回复）
/admin/config                   → 系统参数配置
```

---

## 二、数据库变更

### 2.1 新建 `system_config` 表 — 系统参数配置

```sql
CREATE TABLE IF NOT EXISTS system_config (
    id INT AUTO_INCREMENT PRIMARY KEY,
    config_key VARCHAR(100) NOT NULL UNIQUE COMMENT '配置键',
    config_value TEXT NOT NULL COMMENT '配置值',
    config_type VARCHAR(20) NOT NULL DEFAULT 'string' COMMENT '值类型: string, int, float, bool, json',
    description VARCHAR(255) DEFAULT NULL COMMENT '说明',
    category VARCHAR(50) NOT NULL DEFAULT 'general' COMMENT '分类: general, credit, recommend, match, upload, ai',
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

### 2.2 初始配置数据

```sql
-- 信用积分
INSERT INTO system_config (config_key, config_value, config_type, description, category) VALUES
('credit_initial', '100', 'int', '新用户初始信用分', 'credit'),
('credit_handover_bonus', '30', 'int', '成功交接奖励积分', 'credit');

-- 过期设置
INSERT INTO system_config (config_key, config_value, config_type, description, category) VALUES
('found_item_expire_days', '7', 'int', '拾物默认过期天数', 'general');

-- 推荐算法
INSERT INTO system_config (config_key, config_value, config_type, description, category) VALUES
('recommend_home_top_n', '4', 'int', '首页推荐数量', 'recommend'),
('recommend_home_min_similarity', '0.7', 'float', '首页推荐最低相似度', 'recommend'),
('recommend_campus_weight', '0.4', 'float', '校区权重', 'recommend'),
('recommend_want_weight', '0.15', 'float', '想要数权重', 'recommend'),
('recommend_time_decay', '0.08', 'float', '时间衰减因子', 'recommend'),
('recommend_cold_start', 'recency', 'string', '冷启动策略', 'recommend'),
('recommend_hybrid_personal_ratio', '0.7', 'float', '个性化推荐占比', 'recommend'),
('recommend_hybrid_hot_ratio', '0.3', 'float', '热门推荐占比', 'recommend');

-- 匹配引擎
INSERT INTO system_config (config_key, config_value, config_type, description, category) VALUES
('match_similarity_threshold', '0.12', 'float', '匹配相似度阈值', 'match'),
('match_max_results', '10', 'int', '最大匹配结果数', 'match'),
('match_use_ai', 'false', 'bool', '是否启用AI匹配', 'match');

-- 上传限制
INSERT INTO system_config (config_key, config_value, config_type, description, category) VALUES
('upload_max_goods_images', '3', 'int', '商品最多上传图片数', 'upload'),
('upload_max_file_size_mb', '20', 'int', '最大上传文件大小(MB)', 'upload');
```

### 2.3 升级语句（UPGRADE_STATEMENTS）

```sql
-- v6: 管理后台 — 系统配置表
"CREATE TABLE IF NOT EXISTS system_config (...)",
-- 插入默认配置（使用 INSERT IGNORE 保证幂等）
"INSERT IGNORE INTO system_config (config_key, config_value, config_type, description, category) VALUES ...",
```

---

## 三、SQL 层

### 3.1 `SQL/Admin_SQL.py` — 新建

```python
class Admin_SQL(MySQL):
    """系统管理员业务"""

    # ---- 系统配置 ----
    def get_all_configs(self, category=None)            # 获取所有/按分类获取配置
    def get_config(self, key)                           # 获取单个配置值
    def get_configs_by_category(self)                   # 按分类分组返回
    def set_config(self, key, value)                    # 更新配置
    def batch_set_configs(self, configs: dict)          # 批量更新

    # ---- 用户管理 ----
    def get_all_users(self, page, limit, search=None)   # 分页用户列表（含角色信息）
    def get_user_count(self, search=None)               # 用户总数
    def get_user_detail(self, uid)                      # 用户详情（含角色、管理站点）

    # ---- 站点管理（复用+扩展 Station_SQL） ----
    # get_all_stations(active_only=False) 已在 Station_SQL 中

    # ---- 反馈管理 ----
    def get_all_feedbacks(self, status=None, page=1, limit=20)
    def get_feedback_count(self, status=None)
    def update_feedback_status(self, feedback_id, status)
    def add_staff_reply(self, feedback_id, uid, content)  # is_staff=True

    # ---- 系统统计 ----
    def get_system_stats(self)
    # 返回: total_users, total_goods, total_found, total_lost,
    #       total_handovers, pending_feedbacks, total_stations
```

### 3.2 修改现有代码读取配置

创建一个配置读取工具，供其他模块使用：

```python
# src/tools/config_loader.py（新建）

class ConfigLoader:
    """系统配置读取器，优先从DB读取，失败时回退到默认值"""
    _cache = {}
    _cache_time = 0

    @classmethod
    def get(cls, key, default=None):
        """读取单个配置值，自动转换类型"""
        # 1. 检查缓存（60秒过期）
        # 2. 从 system_config 表读取
        # 3. 失败则返回 default
        # 4. 根据 config_type 转换: int/float/bool/json/string

    @classmethod
    def get_int(cls, key, default=0): ...
    @classmethod
    def get_float(cls, key, default=0.0): ...
    @classmethod
    def get_bool(cls, key, default=False): ...

    @classmethod
    def invalidate_cache(cls):
        """管理员更新配置后调用，清除缓存"""
```

然后逐步将关键硬编码值改为走 `ConfigLoader`，保持默认值不变，保证向后兼容：

```python
# 示例：src/tools/recommend.py
from src.tools.config_loader import ConfigLoader

RECOMMEND_CONFIG = {
    'home_top_n': ConfigLoader.get_int('recommend_home_top_n', 4),
    'home_min_similarity': ConfigLoader.get_float('recommend_home_min_similarity', 0.7),
    # ...
}
```

---

## 四、后端路由

### 4.1 新建 `blueprints/admin.py` — 管理后台蓝图

```python
admin_bp = Blueprint("admin", __name__, url_prefix='/admin')
```

#### 4.1.1 权限装饰器

```python
def required_admin(func):
    """校验当前用户是否为系统管理员"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get("login") or not session.get("uid"):
            return redirect(url_for("auth.login"))
        if not session.get("is_admin"):
            flash("您没有管理员权限", "error")
            return redirect(url_for("index"))
        return func(*args, **kwargs)
    return wrapper
```

#### 4.1.2 页面路由（HTML渲染）

| 路由 | 方法 | 说明 |
|---|---|---|
| `/admin` | GET | 仪表盘：系统统计概览 |
| `/admin/users` | GET | 用户管理页 |
| `/admin/users/<uid>` | GET | 用户详情（角色、站点、操作历史） |
| `/admin/stations` | GET | 站点管理页 |
| `/admin/feedbacks` | GET | 反馈管理页 |
| `/admin/feedbacks/<id>` | GET | 反馈详情+回复 |
| `/admin/config` | GET | 系统参数配置页 |

#### 4.1.3 API 路由（JSON）

| 路由 | 方法 | 说明 |
|---|---|---|
| `/admin/api/stats` | GET | 系统统计数据 |
| `/admin/api/users` | GET | 用户列表 `?search=&page=&limit=` |
| `/admin/api/users/<uid>` | GET | 用户详情 |
| `/admin/api/users/<uid>/roles` | POST | 分配/撤销角色 `{role, action: 'assign'/'revoke'}` |
| `/admin/api/stations` | GET | 站点列表（含管理者信息） |
| `/admin/api/stations` | POST | 创建站点 |
| `/admin/api/stations/<id>` | PUT | 更新站点 |
| `/admin/api/stations/<id>/managers` | POST | 添加/移除管理者 |
| `/admin/api/feedbacks` | GET | 反馈列表 `?status=&page=&limit=` |
| `/admin/api/feedbacks/<id>` | GET | 反馈详情 |
| `/admin/api/feedbacks/<id>/status` | POST | 更新反馈状态 `{status}` |
| `/admin/api/feedbacks/<id>/reply` | POST | 管理员回复 `{content}` (is_staff=True) |
| `/admin/api/config` | GET | 获取所有配置（按分类） |
| `/admin/api/config` | POST | 批量更新配置 `{configs: [{key, value}, ...]}` |

### 4.2 修改 `blueprints/auth.py`

登录时增加 admin 角色检查（在已有 station_manager 检查下方）：

```python
# 已有：
session["is_station_manager"] = station_sql.has_role(account.uid, "station_manager")
# 新增：
session["is_admin"] = station_sql.has_role(account.uid, "admin")
```

### 4.3 修改 `src/app.py`

注册 admin 蓝图：

```python
from blueprints.admin import admin_bp
app.register_blueprint(admin_bp, url_prefix='/admin')
```

---

## 五、模板与前段

### 5.1 `templates/admin/dashboard.html` — 管理员仪表盘

**页面布局**（延续现有设计风格 + 站点管理系统的独立顶栏模式）：

```
┌──────────────────────────────────┐
│  ← 返回    管理后台              │ 顶栏
├──────────────────────────────────┤
│  系统概览                         │
│  ┌──────┐ ┌──────┐ ┌──────┐     │
│  │ 用户 │ │ 商品 │ │ 拾物 │      │ 统计卡片
│  │ 156  │ │ 89   │ │ 234  │      │
│  └──────┘ └──────┘ └──────┘     │
│  ┌──────┐ ┌──────┐ ┌──────┐     │
│  │ 失物 │ │ 交接 │ │ 待处理│     │
│  │ 67   │ │ 45   │ │  3   │      │
│  └──────┘ └──────┘ └──────┘     │
├──────────────────────────────────┤
│  快捷入口                         │
│  [用户管理] [站点管理]            │
│  [反馈管理] [参数配置]            │
├──────────────────────────────────┤
│  待处理反馈（最新5条）             │
│  ┌───────────────────────────┐  │
│  │ 🐛 登录页面加载太慢        │  │
│  │ 张三 · 2天前 · pending     │  │
│  └───────────────────────────┘  │
├──────────────────────────────────┤
│  最近操作日志（站点汇总）          │
│  - 14:30  站点A 确认领取 MacBook  │
│  - 12:00  站点B 登记 黑色钱包     │
└──────────────────────────────────┘
```

### 5.2 `templates/admin/users.html` — 用户管理

功能：
- 搜索（按用户名/手机号）
- 用户列表表格（uid、用户名、校区、信用分、角色标签）
- 点击进入用户详情页
- 分页

### 5.3 `templates/admin/user_detail.html` — 用户详情

功能：
- 用户基本信息展示
- 当前角色列表（带撤销按钮）
- 分配角色下拉菜单（user / station_manager / admin）
- 如果角色是 station_manager，显示其管理的站点列表
- 用户操作历史摘要

### 5.4 `templates/admin/stations.html` — 站点管理

功能：
- 站点卡片列表（名称、地址、管理者头像列表、启用/禁用开关）
- 新建站点按钮 → 弹出表单（名称、校区、地址、经纬度、电话）
- 点击站点 → 展开管理者管理（添加/移除管理者）
- 启用/禁用开关

### 5.5 `templates/admin/feedbacks.html` — 反馈管理

功能：
- 按状态筛选 tab：全部 / pending / processing / resolved
- 反馈卡片列表（标题、类型、提交者、时间、状态标签）
- 点击进入详情

### 5.6 `templates/admin/feedback_detail.html` — 反馈处理

功能：
- 反馈完整内容
- 回复列表（区分用户回复和管理员回复，is_staff=True 高亮显示）
- 状态变更按钮：`pending → processing → resolved`
- 管理员回复表单（is_staff=True）

### 5.7 `templates/admin/config.html` — 系统参数配置

**核心页面**。按分类展示，每个参数配有表单控件：

```
┌──────────────────────────────────┐
│  系统参数配置                     │
├──────────────────────────────────┤
│  [信用积分] [推荐算法] [匹配引擎]  │ 分类Tab
│  [上传限制] [通用设置]            │
├──────────────────────────────────┤
│  信用积分设置                     │
│  ┌──────────────────────────┐   │
│  │ 初始信用分    [100  ]    │   │ 输入框
│  │ 交接奖励积分  [30   ]    │   │
│  └──────────────────────────┘   │
├──────────────────────────────────┤
│  推荐算法权重                     │
│  ┌──────────────────────────┐   │
│  │ 首页推荐数量  [4    ]    │   │
│  │ 最低相似度    [0.7  ]    │   │  带滑块
│  │ 校区权重      [0.4  ]    │   │
│  │ ...                      │   │
│  └──────────────────────────┘   │
├──────────────────────────────────┤
│  [保存全部修改]                   │ 提交按钮
└──────────────────────────────────┘
```

每个参数控件根据 `config_type` 动态渲染：
- `int` → `<input type="number">`
- `float` → `<input type="number" step="0.01">` 或范围滑块
- `bool` → 开关 toggle
- `string` → `<input type="text">` 或 `<select>`
- `json` → `<textarea>`（高级）

---

## 六、前端 JS

### 6.1 `static/js/admin/` 目录

| 文件 | 功能 |
|---|---|
| `admin/dashboard.js` | 仪表盘统计加载、定时刷新 |
| `admin/users.js` | 用户列表搜索、分页、角色操作 |
| `admin/stations.js` | 站点CRUD、管理者管理 |
| `admin/feedbacks.js` | 反馈列表筛选、状态变更、管理员回复 |
| `admin/config.js` | 参数编辑、分类Tab切换、批量保存 |

### 6.2 `static/css/admin/admin.css` — 管理后台样式

延续现有设计风格（主色 `#E8734A`，卡片白底+圆角+阴影），管理员主题色可考虑用蓝色系（`#2563EB`）区分于普通用户的橙色系。具体包括：
- 统计卡片网格
- 数据表格样式
- 开关 toggle 组件
- 配置表单布局
- 标签/徽章样式

---

## 七、实现步骤

### 第 1 步：数据库（~20 min）
- [ ] `SQL/SQL_config.py` — `TABLES` 新增 `system_config` 表 DDL
- [ ] `SQL/SQL_config.py` — `UPGRADE_STATEMENTS` 新增建表 + 初始数据 INSERT
- [ ] 更新表设计文档注释

### 第 2 步：SQL 层（~30 min）
- [ ] `SQL/Admin_SQL.py` — **新建**，实现所有管理后台数据库方法
- [ ] `src/tools/config_loader.py` — **新建**，配置读取工具（DB优先 + 缓存 + 默认值回退）

### 第 3 步：后端路由（~40 min）
- [ ] `blueprints/admin.py` — **新建**，7个页面路由 + 11个API路由
- [ ] `blueprints/auth.py` — 登录时设置 `session["is_admin"]`
- [ ] `src/app.py` — 注册 `admin_bp` 蓝图

### 第 4 步：模板与前段（~90 min）
- [ ] `templates/admin/dashboard.html` — **新建**，仪表盘
- [ ] `templates/admin/users.html` — **新建**，用户管理列表
- [ ] `templates/admin/user_detail.html` — **新建**，用户详情+角色管理
- [ ] `templates/admin/stations.html` — **新建**，站点管理
- [ ] `templates/admin/feedbacks.html` — **新建**，反馈管理列表
- [ ] `templates/admin/feedback_detail.html` — **新建**，反馈处理
- [ ] `templates/admin/config.html` — **新建**，系统参数配置（核心页面）
- [ ] `static/css/admin/admin.css` — **新建**，管理后台样式
- [ ] `static/js/admin/dashboard.js` — **新建**
- [ ] `static/js/admin/users.js` — **新建**
- [ ] `static/js/admin/stations.js` — **新建**
- [ ] `static/js/admin/feedbacks.js` — **新建**
- [ ] `static/js/admin/config.js` — **新建**

### 第 5 步：入口和导航（~15 min）
- [ ] `templates/layouts/base.html` — topbar 增加 admin 入口图标（`session.is_admin`）
- [ ] `templates/user/profile.html` — 功能菜单增加"管理后台"入口（仅 admin 可见）
- [ ] 管理后台页面覆盖 `{% block fab %}` 和 `{% block tabbar %}` 为空

### 第 6 步：逐步迁移硬编码参数（~30 min）
- [ ] `src/tools/recommend.py` — `RECOMMEND_CONFIG` 改为从 `ConfigLoader` 读取
- [ ] `SQL/Both_find_and_lost.py` — 匹配阈值从 `ConfigLoader` 读取
- [ ] `SQL/Find_SQL.py` — 过期天数从 `ConfigLoader` 读取
- [ ] `blueprints/goods.py` — 图片数量上限从 `ConfigLoader` 读取

### 第 7 步：测试验证（~30 min）
- [ ] 普通用户看不到 admin 入口
- [ ] 分配 admin 角色后，重新登录能看到管理后台入口
- [ ] 仪表盘统计数据正确
- [ ] 用户管理：搜索、查看详情、分配/撤销角色
- [ ] 站点管理：创建、编辑、分配管理者
- [ ] 反馈管理：查看列表、变更状态、管理员回复（is_staff=True）
- [ ] 参数配置：各分类 Tab 切换、修改参数值、保存后立即生效
- [ ] 配置读取：`ConfigLoader` 缓存机制正确、默认值回退正常

---

## 八、涉及文件清单

| 文件 | 操作 | 说明 |
|---|---|---|
| **数据库** | | |
| `SQL/SQL_config.py` | 修改 | 新增 `system_config` 表 DDL + 升级语句 + 初始数据 |
| **SQL 层** | | |
| `SQL/Admin_SQL.py` | **新建** | 管理后台所有数据库方法 |
| `src/tools/config_loader.py` | **新建** | 统一配置读取工具（DB优先、缓存、回退） |
| **后端路由** | | |
| `blueprints/admin.py` | **新建** | 管理后台蓝图（页面+API） |
| `blueprints/auth.py` | 修改 | 登录时设置 `session["is_admin"]` |
| `src/app.py` | 修改 | 注册 `admin_bp` 蓝图 |
| **模板** | | |
| `templates/admin/dashboard.html` | **新建** | 仪表盘 |
| `templates/admin/users.html` | **新建** | 用户管理列表 |
| `templates/admin/user_detail.html` | **新建** | 用户详情+角色管理 |
| `templates/admin/stations.html` | **新建** | 站点管理 |
| `templates/admin/feedbacks.html` | **新建** | 反馈管理列表 |
| `templates/admin/feedback_detail.html` | **新建** | 反馈处理详情 |
| `templates/admin/config.html` | **新建** | 系统参数配置 |
| `templates/layouts/base.html` | 修改 | topbar 增加 admin 入口图标 |
| `templates/user/profile.html` | 修改 | 菜单增加"管理后台"入口 |
| **前端** | | |
| `static/css/admin/admin.css` | **新建** | 管理后台专属样式 |
| `static/js/admin/dashboard.js` | **新建** | 仪表盘交互 |
| `static/js/admin/users.js` | **新建** | 用户管理交互 |
| `static/js/admin/stations.js` | **新建** | 站点管理交互 |
| `static/js/admin/feedbacks.js` | **新建** | 反馈管理交互 |
| `static/js/admin/config.js` | **新建** | 参数配置交互 |
| **参数迁移** | | |
| `src/tools/recommend.py` | 修改 | 推荐配置从 ConfigLoader 读取 |
| `SQL/Both_find_and_lost.py` | 修改 | 匹配阈值从 ConfigLoader 读取 |
| `SQL/Find_SQL.py` | 修改 | 过期天数从 ConfigLoader 读取 |
| `blueprints/goods.py` | 修改 | 上传限制从 ConfigLoader 读取 |

---

## 九、与现有系统的关系

### 9.1 复用现有模式

- **权限装饰器模式**：复制 `station.py` 的 `required_station_manager` / `required_station_access` 模式
- **页面布局**：独立顶栏（无 tabbar、无 FAB），与 station 页面一致
- **API 风格**：`{"code": 0, "data": ...}` / `{"code": -1, "message": "..."}` 与现有 API 一致
- **配置分类 Color**：admin 使用蓝色主题（`#2563EB`），区别于普通用户橙色（`#E8734A`）和站点管理者绿色

### 9.2 不影响现有功能

- 所有配置读取通过 `ConfigLoader`，默认值等于现有硬编码值
- 如果 `system_config` 表为空或读取失败，系统行为完全不变（回退到默认值）
- admin 蓝图独立，不与现有路由冲突
- 普通用户页面完全不变

### 9.3 启用方法

```sql
-- 将 uid=1 设为 admin
INSERT IGNORE INTO user_roles (uid, role_id) SELECT 1, id FROM roles WHERE name='admin';
```

重新登录后即可看到管理后台入口。

### 9.4 后续扩展

- 操作审计日志（记录管理员所有操作）
- 数据导出（CSV下载用户列表、统计数据等）
- 系统公告管理（管理员发布公告，首页展示）
- AI 模型参数调优界面
- 数据库连接池监控面板
- 物品分类标签管理（动态增删物品分类）
