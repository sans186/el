# Blueprints 模块——路由层完整参考

失物招领 + 二手交易平台的路由层，基于 Flask Blueprint 组织，覆盖页面路由和 API 端点。

---

## 目录

1. [架构总览](#1-架构总览)
2. [注册与 URL 前缀](#2-注册与-url-前缀)
3. [登录鉴权模式](#3-登录鉴权模式)
4. [auth — 账户认证](#4-auth--账户认证)
5. [lost — 寻物启事](#5-lost--寻物启事)
6. [find — 捡到失物上报](#6-find--捡到失物上报)
7. [match — 匹配与认领](#7-match--匹配与认领)
8. [home — 首页 API](#8-home--首页-api)
9. [chat — 聊天](#9-chat--聊天)
10. [feedback — 用户反馈](#10-feedback--用户反馈)
11. [user — 个人中心](#11-user--个人中心)
12. [goods — 二手市场](#12-goods--二手市场)
13. [Session 约定](#13-session-约定)
14. [前后端接口规范](#14-前后端接口规范)
15. [已发现的问题](#15-已发现的问题)

---

## 1. 架构总览

```
blueprints/
├── __init__.py          # 空文件
├── auth.py              # 账户认证：登录/注册/找回密码/修改密码
├── user.py              # 个人中心页面（纯页面渲染，无 DB 操作）
├── lost.py              # 寻物启事：发布/详情/删除 + 自动匹配
├── find.py              # 捡到失物：上报/导航/删除 + AI 分析 + 自动匹配
├── goods.py             # 二手市场页面（占位）
├── home.py              # 首页 API：仪表盘/失物库/发布/匹配决策/反馈 API
├── match.py             # 匹配结果展示 + 认领/通知 API
├── chat.py              # 聊天：发起会话/房间/发送消息/消息列表
├── feedback.py          # 用户反馈页面路由（创建/列表/详情/回复）
└── readme.md            # 本文档
```

**分层关系**：

```
Flask Request
  → Blueprint 路由函数（参数校验、登录检查）
    → SQL 业务类（数据库操作）
      → MySQL 基类（连接池 / API 网关）
    → Tools 工具类（AI 分析、文件管理、地图）
  → render_template / jsonify 响应
```

---

## 2. 注册与 URL 前缀

所有蓝图在 `src/app.py:register_blueprint()` 中注册：

| Blueprint | 变量名 | URL 前缀 | 模块 |
|-----------|--------|----------|------|
| auth | `auth_bp` | `/auth` | `blueprints.auth` |
| user | `user_bp` | `/user` | `blueprints.user` |
| lost | `lost_bp` | `/lost` | `blueprints.lost` |
| find | `find_bp` | `/find` | `blueprints.find` |
| goods | `goods_bp` | `/goods` | `blueprints.goods` |
| home | `home_bp` | `/api/home` | `blueprints.home` |
| gaode | `gaode_bp` | `/gaode` | `GaoDe_Map.views` |
| feedback | `feedback_bp` | `/feedback` | `blueprints.feedback` |
| chat | `chat_bp` | `/chat` | `blueprints.chat` |
| match | `match_bp` | `/match` | `blueprints.match` |

**注意**：`home_bp` 以 `/api/home` 为前缀，是纯 API 端点（返回 JSON）；其余蓝图主要为页面路由（返回 HTML），部分也包含 API 端点。

---

## 3. 登录鉴权模式

项目中存在三种鉴权装饰器，分散定义在各模块中（未抽取公共模块）：

### 3.1 页面路由版（重定向）

```python
def required_login(func):
    def wrapper(*args, **kwargs):
        if session.get("login") and session.get("uid"):
            return func(*args, **kwargs)
        else:
            return redirect(url_for("auth.login"))
    return wrapper
```

**使用方**：`auth.py`(隐式), `lost.py`, `find.py`, `chat.py`(部分), `feedback.py`, `match.py`(result)

### 3.2 API 版（返回 401 JSON）

```python
def required_login(func):
    def wrapper(*args, **kwargs):
        if session.get("login") and session.get("uid"):
            return func(*args, **kwargs)
        else:
            return jsonify({"error": "未登录"}), 401
    return wrapper
```

**使用方**：`home.py`

### 3.3 match.py 双版本

`match.py` 同时定义了两个版本：`required_login`（重定向）用于页面路由，`required_login_api`（JSON）用于 API 路由。

> **问题**：三个文件各自定义同名装饰器，逻辑重复。建议抽取到 `blueprints/__init__.py` 或独立的 `utils.py`。

---

## 4. auth — 账户认证

**文件**：`auth.py`  
**蓝图**：`auth_bp`，前缀 `/auth`  
**依赖**：`SQL.Account_SQL`  
**Session 操作**：`phone_number`, `uid`, `login`, `reset_phone`

### 4.1 路由表

| 路由 | 方法 | 函数 | 说明 |
|------|------|------|------|
| `/auth/login` | GET, POST | `login()` | 登录页 & 登录操作 |
| `/auth/register` | GET, POST | `register()` | 注册页 & 注册操作 |
| `/auth/logout` | GET | `logout()` | 退出登录 |
| `/auth/find_pwd` | GET, POST | `find_pwd()` | 找回密码（验证密保） |
| `/auth/change_pwd` | GET, POST | `change_pwd()` | 修改密码 |

### 4.2 接口规范

#### POST /auth/login

```
Content-Type: application/x-www-form-urlencoded

参数:
  phone_number  string  必填  手机号（1[3-9]xxxxxxxxx）
  password      string  必填  明文密码

成功: 302 → / (首页)，session 写入 uid/phone_number/login
失败: 200 渲染 login.html，flash 错误消息
  手机号格式错误 → "手机号格式错误"
  用户不存在     → "用户不存在"
  密码错误       → "密码错误"

校验规则:
  - 手机号: ^1[3-9]\d{9}$
  - 密码在 DB 中为 bcrypt 加密存储
```

#### POST /auth/register

```
参数:
  phone_number   string  必填
  password       string  必填  6-20位字母或数字
  password_again string  必填  必须与 password 一致
  answer         string  必填  密保答案（非空）

成功: 302 → /auth/login
失败: 200 渲染 register.html，flash 错误消息
  手机号格式错误           → "手机号格式错误"
  密码格式错误             → "密码格式错误（6-20位字母或数字）"
  两次密码不一致           → "两次密码不一致"
  密保答案为空             → "密保答案不能为空"
  用户已存在               → "用户已存在"

密码以 bcrypt hash 存储，密保答案同样 bcrypt 加密。
注册成功后自动创建 user 记录（username="用户名", campus=0）和文件目录。
```

#### POST /auth/find_pwd

```
参数:
  phone_number  string  必填
  answer        string  必填  密保答案（明文，与 bcrypt 校验）

成功: 302 → /auth/change_pwd，session 写入 reset_phone
失败: 200 渲染 find_pwd.html，flash 错误消息
  用户不存在 → "用户不存在"
  答案错误   → "答案错误"
```

#### POST /auth/change_pwd

```
前置条件: session 中存在 reset_phone（否则 302 → /auth/find_pwd）

参数:
  password       string  必填  6-20位字母或数字
  password_again string  必填

成功: 302 → /auth/login，session 清除 reset_phone
失败: 200 渲染 change_pwd.html，flash 错误消息
```

### 4.3 辅助类 Tools

`auth.py` 内部定义了静态工具类 `Tools`：

| 方法 | 说明 |
|------|------|
| `get_hash_password(pwd)` | bcrypt 加密密码 |
| `get_hash_answer(ans)` | bcrypt 加密密保答案 |
| `check_phone_number(phone)` | 正则校验手机号 `^1[3-9]\d{9}$` |
| `check_password(pwd)` | 正则校验密码 `^[a-zA-Z0-9]{6,20}$` |
| `verify_password(stored, input)` | bcrypt 验证明文 vs 密文 |

---

## 5. lost — 寻物启事

**文件**：`lost.py`  
**蓝图**：`lost_bp`，前缀 `/lost`  
**依赖**：`SQL.Lost_SQL`, `SQL.Both_find_and_lost`  
**模板**：`lost.html`, `lost_upload.html`, `lost/detail.html`

### 5.1 路由表

| 路由 | 方法 | 鉴权 | 函数 | 说明 |
|------|------|------|------|------|
| `/lost/page` | GET | 无 | `lost_page()` | 失物招领首页 |
| `/lost/upload` | GET,POST | 需要 | `upload()` | 发布寻物启事 |
| `/lost/<item_id>` | GET | 无 | `detail(item_id)` | 寻物启事详情 |
| `/lost/delete/<report_id>` | GET | 无 | `delete_report()` | 删除寻物启事 |

### 5.2 接口规范

#### GET /lost/page

```
返回: 渲染 lost.html
模板参数: active_tab='lost', default_route='lost'
```

#### POST /lost/upload

```
Content-Type: multipart/form-data

参数:
  last_seen_time     string  必填  格式 YYYY-MM-DDTHH:MM
  last_seen_location string  必填  最后见到地点
  description        string  必填  物品描述
  images             file[]  可选  物品图片（多张）

后端行为:
  1. Lost_SQL.report_lost_item() → 写库 + 保存图片 + 更新用户统计
  2. Both_find_and_lost.try_match_lost_found() → 自动匹配 found_item 库
  3. 匹配结果写入 session['match_results']

成功: 302 → /match/result
失败: 200 渲染 lost_upload.html，flash 错误消息
  缺少必填字段 → "请完整填写所有字段"
  时间格式错误 → "时间格式不正确"
  DB异常       → "发布失败: {e}"
```

#### GET /lost/<int:item_id>

```
返回: 渲染 lost/detail.html
模板参数:
  item      - lost_item 记录（Row 对象）
  is_owner  - bool，当前用户是否为发布者
  active_tab, default_route

异常: item 不存在 → flash "物品不存在或已被删除" → 302 /lost/page
```

#### GET /lost/delete/<int:report_id>

```
行为: Lost_SQL.delete_lost_item(report_id)
      清理图片文件、更新用户统计

成功: flash "寻物启事已删除" → 302 /
失败: flash "删除失败: {e}" → 302 /
```

**注意**：`delete_report` 无鉴权装饰器，任何用户可通过 URL 删除任意寻物启事。依赖 DB 层无权限校验。

---

## 6. find — 捡到失物上报

**文件**：`find.py`  
**蓝图**：`find_bp`，前缀 `/find`  
**依赖**：`SQL.Find_SQL`, `SQL.Both_find_and_lost`, `src.tools.ai_tool`, `src.tools.user_tool`, `GaoDe_Map.views`  
**模板**：`find_upload.html`, `navigate.html`

### 6.1 路由表

| 路由 | 方法 | 鉴权 | 函数 | 说明 |
|------|------|------|------|------|
| `/find/upload` | GET,POST | 需要 | `report_found_item()` | 上报捡到失物 |
| `/find/navigate` | GET | 需要 | `navigate()` | 导航到附近招领点 |
| `/find/delete/<report_id>` | GET | 需要 | `delete_report()` | 删除上报记录 |

### 6.2 接口规范

#### POST /find/upload

```
Content-Type: multipart/form-data

参数:
  found_time  string  可选  发现时间（默认当前时间）
  location    string  可选  发现地点（默认"未知"）
  description string  可选  物品描述（默认 AI 分析结果或"无"）
  images      file[]  必填  物品图片（至少1张）
  action      string  可选  处理方式: 'keep_in_place'(默认) / 'take_to_station'
  lat         string  条件  纬度（action=take_to_station 时必填）
  lng         string  条件  经度（action=take_to_station 时必填）

后端行为:
  1. User_tool.get_next_find_id() → 预分配 found_id
  2. User_tool.insert_find_images() → 保存图片到 static/users/{uid}/upload/find/{find_id}/
  3. AITool.analyze_images() → AI 生成文字描述（当用户未填写时）
  4. Find_SQL.report_found_item() → 写库 + 更新用户统计
  5. Both_find_and_lost.try_match_found_lost() → 自动匹配 lost_item 库
  6. 匹配结果写入 session['match_results']

成功:
  action=keep_in_station  → flash "发布成功" → 302 /match/result
  action=take_to_station  → 302 /find/navigate（需 lat/lng）
失败: flash "发布失败: {e}" → 200 find_upload.html

图片要求: 至少1张非空文件
```

#### GET /find/navigate

```
前置条件: session 中有 nav_item_id, nav_lat, nav_lng

行为: 调用 GaoDe_Map.views.get_nearby_stations() 获取附近招领点

返回: 渲染 navigate.html
模板参数: item_id, user_lat, user_lng, stations
异常: 缺少导航信息 → flash "导航信息缺失" → 302 /
```

#### GET /find/delete/<int:report_id>

```
行为: Find_SQL.delete_found_item(report_id)
      清理图片、取消关联认领请求、更新用户统计

成功: flash "寻物启事已删除" → 302 /
失败: flash "删除失败: {e}" → 302 /
```

---

## 7. match — 匹配与认领

**文件**：`match.py`  
**蓝图**：`match_bp`，前缀 `/match`  
**依赖**：`SQL.Both_find_and_lost`  
**模板**：`match_result.html`

### 7.1 路由表

| 路由 | 方法 | 鉴权 | 函数 | 说明 |
|------|------|------|------|------|
| `/match/result` | GET | 需要 | `result()` | 匹配结果展示页 |
| `/match/claim/<found_id>` | POST | API | `claim()` | 失主发起认领请求 |
| `/match/notify/<lost_id>` | POST | API | `notify()` | 发现者通知失主（预留） |

### 7.2 接口规范

#### GET /match/result

```
前置条件: session 中有 match_results（由 lost.upload / find.report_found_item 写入）

行为: 从 session 取出并清除 match_results

返回: 渲染 match_result.html
模板参数:
  source_type  - "found" 或 "lost"
  source_id    - 刚发布的物品 ID
  matches      - 匹配结果数组 [{score, description, match_reason, ...}, ...]
  match_count  - 匹配数量
  active_tab, default_route

无匹配结果: flash "暂无匹配结果" → 302 /
```

#### POST /match/claim/<int:found_id>

```
鉴权: required_login_api（未登录返回 401 JSON）

路径参数:
  found_id  int  要认领的 found_item ID

行为: cross_db.create_claim_request(uid, found_id)

成功 (200):
{
    "success": true,
    "request_id": 1,
    "message": "认领请求已发送，等待发现者确认"
}

失败:
  400: {"success": false, "message": "该物品当前状态为 'claimed'，无法发起认领"}
  400: {"success": false, "message": "您已对该物品发起过认领请求"}
  500: {"success": false, "message": "操作失败: ..."}
```

#### POST /match/notify/<int:lost_id>

```
鉴权: required_login_api

（预留接口，未实现）
返回: {"success": true, "message": "通知功能开发中，我们将尽快上线"}
```

---

## 8. home — 首页 API

**文件**：`home.py`  
**蓝图**：`home_bp`，前缀 `/api/home`  
**依赖**：`src.tools.home_tool`, `src.tools.ai_tool`, `src.tools.user_tool`, `SQL.Find_SQL`, `SQL.Feedback_SQL`, `SQL.Both_find_and_lost`  
**返回格式**：所有路由返回 JSON

### 8.1 路由表

| 路由 | 方法 | 鉴权 | 函数 | 说明 |
|------|------|------|------|------|
| `/api/home/dashboard` | GET | API | `dashboard()` | 首页仪表盘 |
| `/api/home/found-library` | GET | 无 | `found_library()` | 失物库列表 |
| `/api/home/lost-library` | GET | 无 | `lost_library()` | 寻物库列表 |
| `/api/home/item/<type>/<id>` | GET | 无 | `item_detail()` | 物品详情 |
| `/api/home/analyze-image` | POST | 无 | `analyze_image()` | AI 图片分析 |
| `/api/home/publish-found` | POST | API | `publish_found()` | 发布失物（API版） |
| `/api/home/match-decision` | POST | API | `match_decision()` | 匹配确认/拒绝 |
| `/api/home/pending-matches` | GET | 无 | `pending_matches()` | 获取待处理匹配 |
| `/api/home/feedback` | POST | API | `submit_feedback()` | 提交反馈 |
| `/api/home/feedback` | GET | API | `list_feedbacks()` | 反馈列表 |
| `/api/home/feedback/<id>` | GET | API | `feedback_detail()` | 反馈详情 |

### 8.2 接口规范

#### GET /api/home/dashboard

```
鉴权: 需要登录

返回 (200):
{
    "stats": {
        "found_count": 3,                    // 我发现的失物数
        "lost_count": 2,                     // 我遗失的物品数
        "pending_claims_on_my_found": 1,     // 别人认领我发现的（待处理）
        "confirmed_handovers": 1,            // 已确认移交数
        "my_pending_claims": 0               // 我发起的待处理认领
    },
    "my_found_items": [
        {
            "found_id": 5,
            "found_time": "2026-05-25 10:00:00",
            "found_location": "仙林校区",
            "description": "黑色钱包",
            "status": "pending",
            "create_time": "2026-05-25 10:05:00",
            "claim_count": 2
        }
    ],
    "my_lost_items": [
        {
            "lost_id": 3,
            "last_seen_time": "2026-05-24 14:00:00",
            "last_seen_location": "鼓楼校区",
            "description": "蓝色书包",
            "status": "searching",
            "create_time": "2026-05-24 15:00:00"
        }
    ],
    "connections": {
        "found_claimed": [
            {
                "request_id": 1,
                "found_id": 5,
                "lost_id": 3,
                "status": "pending",
                "created_at": "2026-05-25 12:00:00",
                "claimant_uid": 10,
                "claimant_name": "张三",
                "found_desc": "黑色钱包",
                "type": "someone_claimed_my_found"
            }
        ],
        "lost_claiming": [
            {
                "request_id": 2,
                "found_id": 8,
                "lost_id": 3,
                "status": "confirmed",
                "created_at": "2026-05-25 13:00:00",
                "finder_uid": 12,
                "finder_name": "李四",
                "found_desc": "蓝色双肩包",
                "found_location": "仙林校区",
                "type": "i_claimed_someones_found"
            }
        ]
    }
}

未登录 (401): {"error": "未登录"}
```

#### GET /api/home/found-library

```
Query 参数:
  status  string  可选  默认 "pending"
  campus  int     可选  筛选校区（1=鼓楼 2=仙林 3=苏州 4=浦口）
  limit   int     可选  默认 20
  offset  int     可选  默认 0

返回 (200):
{
    "items": [
        {
            "found_id": 5,
            "finder_uid": 8,
            "finder_name": "王五",
            "found_time": "2026-05-25 10:00:00",
            "found_location": "仙林校区",
            "description": "黑色钱包",
            "status": "pending",
            "campus": 2,
            "create_time": "2026-05-25 10:05:00"
        }
    ],
    "count": 1
}

注意: 登录用户会自动排除自己发布的物品
```

#### GET /api/home/lost-library

```
Query 参数: 同 found-library（status 默认 "searching"）

返回结构同 found-library（字段名不同: lost_id, owner_uid, owner_name,
last_seen_time, last_seen_location）

登录用户自动排除自己的物品。
```

#### GET /api/home/item/<item_type>/<int:item_id>

```
路径参数:
  item_type  string  "found" 或 "lost"
  item_id    int     物品 ID

found 类型返回 (200):
{
    "found_id": 5,
    "finder_uid": 8,
    "finder_name": "王五",
    "found_time": "2026-05-25 10:00:00",
    "found_location": "仙林校区",
    "description": "黑色钱包",
    "status": "pending",
    "create_time": "2026-05-25 10:05:00",
    "claims": [
        {
            "request_id": 1,
            "owner_uid": 10,
            "lost_id": 3,
            "status": "pending",
            "created_at": "2026-05-25 12:00:00",
            "owner_name": "张三"
        }
    ]
}

lost 类型返回 (200):
{
    "lost_id": 3,
    "owner_uid": 10,
    "owner_name": "张三",
    "last_seen_time": "2026-05-24 14:00:00",
    "last_seen_location": "鼓楼校区",
    "description": "蓝色书包",
    "status": "searching",
    "campus": 1,
    "create_time": "2026-05-24 15:00:00",
    "potential_matches": [
        {
            "found_id": 5,
            "finder_uid": 8,
            "finder_name": "王五",
            "found_time": "2026-05-25 10:00:00",
            "found_location": "仙林校区",
            "description": "黑色钱包"
        }
    ],
    "claims": [
        {
            "request_id": 1,
            "found_id": 5,
            "status": "pending",
            "created_at": "2026-05-25 12:00:00"
        }
    ]
}

404: {"error": "found item 999 不存在"}
400: {"error": "item_type 必须为 found 或 lost"}
```

#### POST /api/home/analyze-image

```
Content-Type: multipart/form-data

参数:
  images  file[]  必填  1-3张图片（每张有非空文件名）

返回 (200):
{
    "success": true,
    "result": {
        "category": "钱包",
        "colors": ["黑色", "棕色"],
        "brand_or_text": "COACH",
        "material": "皮革",
        "size_estimate": "12x8cm",
        "unique_details": "右下角有轻微磨损",
        "condition": "轻度使用",
        "summary": "黑色COACH皮质钱包，右下角轻微磨损"
    }
}

错误:
  400: {"success": false, "detail": "请上传至少一张图片"}
  400: {"success": false, "detail": "最多上传3张图片"}
  500: {"success": false, "detail": "AI 分析失败，请重试"}

注意: 无需登录即可调用；图片保存到临时目录，分析后自动清理。
```

#### POST /api/home/publish-found

```
鉴权: 需要登录
Content-Type: multipart/form-data

图片参数:
  images  file[]  必填  1-3张

结构化描述参数（均为可选，未填写时使用默认值）:
  category       string  类别
  colors         string  颜色
  brand_or_text  string  品牌/标识（null 值被过滤）
  material       string  材质（null 值被过滤）
  size_estimate  string  尺寸（null 值被过滤）
  unique_details string  特征（null 值被过滤）
  condition      string  成色
  note           string  备注

  found_time     string  可选  默认当前时间
  location       string  可选  默认"未知"

描述拼接规则:
  有值字段用 "；" 连接，格式: "【类别】钱包；【颜色】黑色；..."
  全部为空时 → "无描述"

后端行为:
  1. 预分配 found_id（与文件目录ID一致）
  2. 保存图片到 static/users/{uid}/upload/find/{find_id}/
  3. Find_SQL.report_found_item()
  4. Both_find_and_lost.try_match_found_lost() → 自动匹配

返回 (200):
{
    "success": true,
    "found_id": 5,
    "message": "发布成功",
    "matches": [
        {
            "lost_id": 3,
            "owner_uid": 10,
            "owner_name": "张三",
            "last_seen_time": "2026-05-24 14:00:00",
            "last_seen_location": "鼓楼校区",
            "description": "蓝色书包",
            "campus": 1,
            "score": 0.35,
            "match_reason": "较相似（颜色相似）"
        }
    ],
    "match_count": 1
}

失败:
  400: {"success": false, "message": "请上传至少一张图片"}
  500: {"success": false, "message": "发布失败: ..."}
```

#### POST /api/home/match-decision

```
鉴权: 需要登录
Content-Type: application/json

请求体:
{
    "action": "confirm",       // "confirm" 确认匹配 | "reject" 不是同一物品
    "source_type": "found",    // "found" 发现者发布 | "lost" 失主发布
    "source_id": 5,            // 刚发布的物品 ID
    "match_id": 3              // 匹配到的物品 ID
}

行为:
  action=reject → 仅记录日志，物品已入库，无 DB 操作
  action=confirm:
    source_type=found → 查找 match_id(lost_id) 的 owner_uid,
                        创建 claim_request(owner_uid, source_id(found_id), match_id)
    source_type=lost  → 创建 claim_request(uid, match_id(found_id), source_id(lost_id))

confirm 返回 (200):
{
    "success": true,
    "claim_request_id": 1,
    "message": "匹配确认成功，已发起认领请求，等待对方确认"
}

reject 返回 (200):
{
    "success": true,
    "message": "已确认不匹配，物品已正常入库"
}

错误:
  400: {"success": false, "message": "参数不完整"}
  400: {"success": false, "message": "action 必须为 confirm 或 reject"}
  404: {"success": false, "message": "失物记录 999 不存在"}
  500: {"success": false, "message": "操作失败: ..."}
```

#### GET /api/home/pending-matches

```
说明: 传统表单流程专用。失主/发现者通过传统表单发布物品后，
      匹配结果暂存 session，前端调用此接口获取并清除。

返回 (200):
  有匹配: {"success": true, "source_type": "found", "source_id": 5,
            "matches": [...], "match_count": 2}
  无匹配: {"success": true, "matches": [], "match_count": 0}
```

#### POST /api/home/feedback

（详见 [10. feedback](#10-feedback--用户反馈)）

#### GET /api/home/feedback 和 GET /api/home/feedback/<id>

（详见 [10. feedback](#10-feedback--用户反馈)）

---

## 9. chat — 聊天

**文件**：`chat.py`  
**蓝图**：`chat_bp`，前缀 `/chat`  
**依赖**：`SQL.Chat_SQL`  
**模板**：`chat/room.html`

### 9.1 路由表

| 路由 | 方法 | 鉴权 | 函数 | 说明 |
|------|------|------|------|------|
| `/chat/start/<item_id>` | GET | 需要 | `start_conversation()` | 发起聊天 |
| `/chat/<conv_id>` | GET | 需要 | `room()` | 聊天页面 |
| `/chat/<conv_id>/send` | POST | 需要 | `send_message()` | 发送消息 |
| `/chat/<conv_id>/messages` | GET | 需要 | `get_messages()` | 获取消息列表 |

### 9.2 接口规范

#### GET /chat/start/<int:item_id>

```
行为:
  1. 查找 item_id 对应的 lost_item 所有者（优先）
  2. 若找不到，查找 found_item 所有者
  3. 校验不能与自己聊天
  4. 创建或获取已有会话

成功: 302 → /chat/{conversation_id}
失败:
  物品不存在         → flash → 302 /
  不能与自己聊天      → flash → 302 /lost/page
  创建会话失败        → flash → 302 /

注意: 依赖 Chat_SQL.get_found_item_owner()（当前有 bug，见问题 15.1）
```

#### GET /chat/<int:conversation_id>

```
返回: 渲染 chat/room.html
模板参数:
  conversation_id  - 会话 ID
  messages         - 消息列表 [{id, sender_uid, username, content, is_read, created_at}, ...]
  current_uid      - 当前用户 uid（用于判断消息左右位置）
  other_name       - 对方用户名（从消息中推断第一个非己发送者）
  active_tab       - "lost"
  default_route    - "lost"
```

#### POST /chat/<int:conversation_id>/send

```
支持两种 Content-Type:

1. application/json:
   请求体: {"content": "消息内容"}
   返回: {"success": true} 或 {"error": "..."} + HTTP 状态码

2. application/x-www-form-urlencoded:
   参数: content  string  必填
   成功: 302 → /chat/{conversation_id}
   失败: flash 错误 → 302 重定向

校验: content 为空 → 400（JSON）/ flash + 重定向（form）
```

#### GET /chat/<int:conversation_id>/messages

```
返回 (200): JSON 数组（供前端轮询/刷新）
[
    {
        "id": 1,
        "sender_uid": 5,
        "username": "张三",
        "content": "你好，我看到了你发布的黑色钱包",
        "created_at": "2026-05-25 14:30:00"
    }
]

注意: 无分页，返回全部消息
```

---

## 10. feedback — 用户反馈

反馈功能存在 **两套路由**：页面版（`feedback_bp`，`/feedback`）和 API 版（`home_bp`，`/api/home/feedback`）。

### 10.1 页面路由（feedback_bp, /feedback）

**文件**：`feedback.py`  
**蓝图**：`feedback_bp`，前缀 `/feedback`  
**模板**：`feedback/list.html`, `feedback/create.html`, `feedback/detail.html`

| 路由 | 方法 | 鉴权 | 函数 | 说明 |
|------|------|------|------|------|
| `/feedback/` | GET | 需要 | `list_feedbacks()` | 我的反馈列表 |
| `/feedback/create` | GET,POST | 需要 | `create_feedback()` | 提交新反馈 |
| `/feedback/<id>` | GET | 需要 | `detail()` | 反馈详情 |
| `/feedback/<id>/reply` | POST | 需要 | `add_reply()` | 追加回复 |

### 10.2 API 路由（home_bp, /api/home/feedback）

| 路由 | 方法 | 鉴权 | 说明 |
|------|------|------|------|
| `/api/home/feedback` | POST | API | 提交反馈（JSON） |
| `/api/home/feedback` | GET | API | 获取反馈列表（JSON） |
| `/api/home/feedback/<id>` | GET | API | 获取反馈详情（JSON） |

### 10.3 API 接口规范

#### POST /api/home/feedback

```
Content-Type: application/json

请求体:
{
    "title": "上传图片失败",
    "content": "点击上传按钮后没有任何反应",
    "type": "bug"              // 可选，默认 "other"
                                // 可选值: bug / suggestion / complaint / other
}

校验:
  title 非空    → 否则 400
  content 非空  → 否则 400
  type 合法     → 否则 400

返回 (200):
{"success": true, "feedback_id": 1, "message": "反馈提交成功"}
```

#### GET /api/home/feedback

```
Query 参数:
  limit   int  可选  默认 20
  offset  int  可选  默认 0

返回 (200):
{
    "success": true,
    "feedbacks": [
        {
            "feedback_id": 1,
            "title": "上传图片失败",
            "content": "点击上传按钮后没有任何反应",
            "type": "bug",
            "status": "pending",
            "created_at": "2026-05-25 10:30:00",
            "updated_at": "2026-05-25 10:30:00"
        }
    ],
    "count": 1
}
```

#### GET /api/home/feedback/<int:feedback_id>

```
返回 (200):
{
    "success": true,
    "feedback": {
        "feedback_id": 1,
        "uid": 5,
        "username": "张三",
        "title": "上传图片失败",
        "content": "点击上传按钮后没有任何反应",
        "type": "bug",
        "status": "pending",
        "created_at": "2026-05-25 10:30:00",
        "updated_at": "2026-05-25 10:30:00"
    }
}

404: {"success": false, "message": "反馈记录不存在"}
```

#### POST /feedback/<int:feedback_id>/reply（页面版）

```
Content-Type: application/x-www-form-urlencoded

参数:
  content  string  必填

成功: flash "回复已发送" → 302 /feedback/{feedback_id}
失败: flash "回复失败: {e}" → 302 /feedback/{feedback_id}
```

### 10.4 类型与状态枚举

| type 值 | 含义 |
|---------|------|
| `bug` | 问题反馈（报错、功能异常） |
| `suggestion` | 功能建议 |
| `complaint` | 投诉 |
| `other` | 其他（默认） |

| status 值 | 含义 |
|-----------|------|
| `pending` | 待处理（用户刚提交） |
| `processing` | 处理中 |
| `resolved` | 已解决 |

---

## 11. user — 个人中心

**文件**：`user.py`  
**蓝图**：`user_bp`，前缀 `/user`  
**模板**：`user.html`, `user/settings.html`

纯页面渲染，无 DB 操作，无鉴权。

| 路由 | 方法 | 说明 |
|------|------|------|
| `/user/page` | GET | 个人中心页面 |
| `/user/settings` | GET | 设置页面 |

---

## 12. goods — 二手市场

**文件**：`goods.py`  
**蓝图**：`goods_bp`，前缀 `/goods`  
**模板**：`goods.html`

| 路由 | 方法 | 说明 |
|------|------|------|
| `/goods/page` | GET | 二手市场页面（占位，无后端逻辑） |

`Goods_SQL` 类的方法（`add_goods`, `update_goods_status`）未被任何 blueprint 调用。

---

## 13. Session 约定

所有蓝图通过 Flask session 传递状态，约定如下：

| Key | 类型 | 写入方 | 读取方 | 说明 |
|-----|------|--------|--------|------|
| `uid` | int | auth.login | 所有鉴权装饰器 | 用户唯一标识 |
| `login` | bool | auth.login | 所有鉴权装饰器 | 登录状态标记 |
| `phone_number` | str | auth.login | — | 当前登录手机号 |
| `reset_phone` | str | auth.find_pwd | auth.change_pwd | 待重置密码的手机号 |
| `match_results` | dict | lost.upload, find.report_found_item | match.result, home.pending_matches | 匹配结果暂存 |
| `nav_item_id` | int | find.report_found_item | find.navigate | 待导航物品 ID |
| `nav_lat` | float | find.report_found_item | find.navigate | 用户纬度 |
| `nav_lng` | float | find.report_found_item | find.navigate | 用户经度 |

Session 清除：
- `auth.logout` → `session.clear()`（清除全部）
- `auth.change_pwd` → `session.pop("reset_phone", None)`（定向清除）
- `match.result` → `session.pop("match_results", None)`（取出即清除）
- `home.pending_matches` → `session.pop("match_results", None)`（取出即清除）

---

## 14. 前后端接口规范

### 14.1 通用规范

**响应格式**：

所有 API 路由（`/api/home/*`、`/match/claim/*`、`/match/notify/*`、`/chat/*/send` JSON 模式、`/chat/*/messages`）统一返回 JSON。

| 字段 | 类型 | 说明 |
|------|------|------|
| `success` | bool | 业务是否成功（API 路由必有） |
| `message` | string | 可读的提示消息 |
| `error` | string | 错误描述（401 等场景） |
| `detail` | string | 错误详情（AI 分析场景） |

**HTTP 状态码约定**：

| 状态码 | 场景 |
|--------|------|
| 200 | 成功 |
| 400 | 参数校验失败（缺少必填字段、格式错误、状态不允许） |
| 401 | 未登录 |
| 404 | 资源不存在 |
| 500 | 服务端异常 |

**页面路由**（传统表单流程）使用 flash + 重定向模式，不返回 JSON：

```python
flash("错误消息", "error")    # 红色提示
flash("成功消息", "success")  # 绿色提示
flash("提示信息", "info")     # 蓝色提示
flash("警告信息", "warning")  # 黄色提示
return redirect(url_for("..."))
```

### 14.2 表单提交规范

**multipart/form-data**（含文件上传）：

```
POST /find/upload
POST /lost/upload
POST /api/home/publish-found
POST /api/home/analyze-image
```

**application/x-www-form-urlencoded**（纯文本表单）：

```
POST /auth/login
POST /auth/register
POST /auth/find_pwd
POST /auth/change_pwd
POST /chat/<id>/send（传统模式）
POST /feedback/<id>/reply
```

**application/json**（AJAX 调用）：

```
POST /api/home/match-decision
POST /api/home/feedback
POST /chat/<id>/send（AJAX 模式）
POST /match/claim/<id>
POST /match/notify/<id>
```

### 14.3 数据结构规范

**时间格式**：
- 表单输入：`YYYY-MM-DDTHH:MM`（`datetime-local` input）
- API 输入：`YYYY-MM-DD HH:MM:SS` 或 `YYYY-MM-DDTHH:MM`
- API 输出：统一为字符串，格式取决于 DB 存储（通常 `YYYY-MM-DD HH:MM:SS`）

**物品描述**：
- 结构化格式：`【字段名】值；【字段名】值`
- 字段名集合：类别、颜色、品牌/标识、材质、尺寸、特征、成色、备注
- 自由文本：直接字符串

**校区编码**：

| 值 | 含义 |
|----|------|
| 0 | 未设置 |
| 1 | 鼓楼校区 |
| 2 | 仙林校区 |
| 3 | 苏州校区 |
| 4 | 浦口校区 |

### 14.4 前端页面路由汇总

| 页面 | URL | 模板 |
|------|-----|------|
| 登录 | `/auth/login` | `auth/login.html` |
| 注册 | `/auth/register` | `auth/register.html` |
| 找回密码 | `/auth/find_pwd` | `auth/find_pwd.html` |
| 修改密码 | `/auth/change_pwd` | `auth/change_pwd.html` |
| 首页 | `/` | `index.html` |
| 失物招领 | `/lost/page` | `lost.html` |
| 发布寻物 | `/lost/upload` | `lost_upload.html` |
| 寻物详情 | `/lost/<id>` | `lost/detail.html` |
| 上报失物 | `/find/upload` | `find_upload.html` |
| 附近招领点 | `/find/navigate` | `navigate.html` |
| 匹配结果 | `/match/result` | `match_result.html` |
| 聊天室 | `/chat/<id>` | `chat/room.html` |
| 反馈列表 | `/feedback/` | `feedback/list.html` |
| 提交反馈 | `/feedback/create` | `feedback/create.html` |
| 反馈详情 | `/feedback/<id>` | `feedback/detail.html` |
| 个人中心 | `/user/page` | `user.html` |
| 设置 | `/user/settings` | `user/settings.html` |
| 二手市场 | `/goods/page` | `goods.html` |

### 14.5 前端 API 调用汇总

| 用途 | 方法 | URL |
|------|------|-----|
| 首页仪表盘 | GET | `/api/home/dashboard` |
| 失物库 | GET | `/api/home/found-library?status=&campus=&limit=&offset=` |
| 寻物库 | GET | `/api/home/lost-library?status=&campus=&limit=&offset=` |
| 物品详情 | GET | `/api/home/item/{found\|lost}/{id}` |
| AI 图片分析 | POST | `/api/home/analyze-image` (multipart) |
| 发布失物(API) | POST | `/api/home/publish-found` (multipart) |
| 匹配决策 | POST | `/api/home/match-decision` (JSON) |
| 待处理匹配 | GET | `/api/home/pending-matches` |
| 提交反馈 | POST | `/api/home/feedback` (JSON) |
| 反馈列表 | GET | `/api/home/feedback?limit=&offset=` |
| 反馈详情 | GET | `/api/home/feedback/{id}` |
| 发起认领 | POST | `/match/claim/{found_id}` (JSON) |
| 发送消息 | POST | `/chat/{id}/send` (JSON 或 form) |
| 获取消息 | GET | `/chat/{id}/messages` |

### 14.6 发布失物双通道对比

| 特性 | 传统表单（find.upload / lost.upload） | API（home.publish_found） |
|------|--------------------------------------|--------------------------|
| URL | `/find/upload`, `/lost/upload` | `/api/home/publish-found` |
| Content-Type | multipart/form-data | multipart/form-data |
| 描述格式 | 自由文本 | 结构化字段拼接（【字段】值） |
| AI 分析 | find 路径自动调用 | 需前端先调 `/api/home/analyze-image` |
| 图片要求 | find 必填, lost 可选 | 必填 1-3张 |
| 匹配结果 | 写入 session → 重定向 `match_result.html` | 直接在响应 JSON 中返回 `matches` |
| 响应方式 | 302 重定向 + flash | 200 JSON |
| 导航支持 | 支持 `take_to_station` 模式 | 不支持 |
| lost 发布 | 支持（`/lost/upload`） | 无对应 API（只有 found 版本） |

---

## 15. 已发现的问题

### 15.1 chat.start_conversation 可能因 DB 列名 bug 失败 🔴

`chat.py:30` 调用 `chat_db.get_found_item_owner(item_id)`，但 `Chat_SQL.py:134` 中 SQL 列名写错：

```sql
SELECT uid FROM found_item WHERE find_id = %s  -- 错误：应为 found_id
```

导致通过 found_item 发起聊天的场景必然失败。详见 SQL 文档问题 6.1。

### 15.2 鉴权装饰器重复定义 🟡

`required_login` 在 `lost.py`, `find.py`, `chat.py`, `feedback.py`, `home.py`, `match.py` 中各自定义，逻辑略有不同（重定向 vs JSON）。建议抽取公共模块统一维护。

### 15.3 lost.delete_report 和 find.delete_report 鉴权缺失 🔴

`lost.py:91` 和 `find.py:111` 的删除路由没有登录检查装饰器。`lost.py` 的版本完全无鉴权；`find.py` 的版本有 `@required_login` 装饰器。但两者都未校验操作者是否为物品所有者——任何登录用户可删除他人发布的物品。

### 15.4 feedback 功能存在两套独立路由 🟡

- 页面版：`/feedback/*`（`feedback.py`）→ 渲染 HTML 模板
- API 版：`/api/home/feedback/*`（`home.py`）→ 返回 JSON

功能重叠，但各自独立实现。`home.py` 重新实例化了 `Feedback_SQL()`（未复用 `feedback.py` 中的实例），且 `home.py` 的反馈 API 不支持回复功能（`add_reply` 只在页面版中可用）。

### 15.5 home.py 中 match_decision 的 found 分支直接操作 DB 🟡

`home.py:352-364` 在处理 `source_type=found` 的确权操作时，绕过了业务类直接使用底层连接查询 `lost_item`：

```python
conn = cross_db.connect()
try:
    with conn.cursor() as cur:
        cur.execute("SELECT owner_uid FROM lost_item WHERE lost_id = %s", (lost_id,))
        ...
finally:
    conn.close()
```

这打破了"blueprint 只调用业务类"的分层约定，且该查询在 `Both_find_and_lost` 中没有对应方法。

### 15.6 Goods_SQL 业务类无调用方 🟢

`Goods_SQL` 的 `add_goods` 和 `update_goods_status` 方法未被任何 blueprint 路由调用。`goods.py` 仅渲染静态页面。

### 15.7 传统表单流程与 API 流程并行维护 🟡

失物发布存在两套独立实现：

| | 传统表单 | API |
|--|---------|-----|
| found 上报 | `find.py:report_found_item` | `home.py:publish_found` |
| lost 上报 | `lost.py:upload` | 无对应 API |
| 匹配结果 | session 传递 | 响应 JSON 直接返回 |

两套流程的逻辑大量重复（图片保存、DB 写入、自动匹配），维护成本高。

### 15.8 match.notify 为预留空接口 🟢

`/match/notify/<lost_id>` 路由始终返回"通知功能开发中"。如果短期内不实现，建议移除或返回 501 Not Implemented。

### 15.9 home.py 存在 debug print 语句 🟢

```python
print(f"[DEBUG publish_found] uid = {uid}, type = {type(uid)}")
print(f"[DEBUG] session keys: {list(session.keys())}")
```

生产环境不应输出 session 信息到日志。

### 15.10 API 路由缺少 CORS 头 🟡

如果前端与后端分离部署（不同域名/端口），所有 `/api/home/*` 路由需要配置 CORS 头。当前未设置。

### 15.11 图片上传无类型/大小校验 🟡

所有接受图片上传的路由（`find.py`, `lost.py`, `home.py`）只检查了文件是否为空和数量上限，未校验：
- 文件 MIME 类型（可能上传非图片文件）
- 文件大小（可能导致磁盘占满）
- 文件名安全性（`home.py:162` 使用了 `Path(img.filename).name` 防御路径遍历，但其他路由通过 `User_tool` 处理，需确认其内部也有安全处理）
