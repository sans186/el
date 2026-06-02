# 用户个人主页互相查看功能 — 实现流程

## 概述

**目标**：允许用户互相查看个人主页，自己看自己的主页和别人看自己的主页展示不同内容。

**核心原则**：
- 自己看自己：可编辑资料，看到完整功能菜单（发布、交易、设置、退出等）
- 别人看你：只读模式，看到公开信息 + "发消息"按钮

---

## 一、数据库变更

### 1.1 无需新增表

现有 `user` 表已包含需要的所有字段。`account` 表（存储 phone_number、password）不会暴露给其他用户。

### 1.2 可选：添加 `avatar` 字段（如果后续要做头像上传）

暂时使用默认的 SVG 头像占位即可，后续可扩展。

---

## 二、后端变更

### 2.1 修改 `SQL/User_SQL.py` — 新增公开用户查询方法

```python
# 文件：SQL/User_SQL.py

def find_user_public(self, uid):
    """
    获取用户公开资料（不包含敏感信息）
    返回：uid, username, campus, credit_score,
          goods_on_sale_count, goods_sold_count,
          handover_success_count
    """
    conn = None
    try:
        conn = self.connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT uid, username, age, gender, campus, "
                "credit_score, goods_on_sale_count, goods_sold_count, "
                "handover_success_count "
                "FROM user WHERE uid = %s", (uid,))
            return cur.fetchone()
    except Exception as e:
        print(f"查询用户公开资料失败: {e}")
        raise
    finally:
        if conn:
            conn.close()
```

**设计说明**：
- 自己看自己：仍用 `find_user(uid)` 返回完整字段
- 别人看别人：用 `find_user_public(uid)` 只返回公开字段
- `age` / `gender` 也返回给模板，但由模板根据 `is_self` 决定是否展示（别人看时隐藏年龄，只展示性别和校区）

### 2.2 修改 `blueprints/user.py` — 新增路由 + 重构

#### 2.2.1 新增 `/user/<int:uid>` — 查看任意用户主页

```python
@user_bp.route("/<int:uid>")
def user_profile(uid):
    """查看用户个人主页（自己或他人）"""
    # 未登录只能看公开主页（不重定向）
    viewer_uid = session.get('uid') if session.get('login') else None
    is_self = (viewer_uid == uid)

    user_sql = User_SQL()
    if is_self:
        raw_user = user_sql.find_user(uid)
        user_keys = ['uid', 'username', 'age', 'gender', 'campus',
                     'lost_posted_count', 'found_reported_count',
                     'handover_success_count', 'goods_on_sale_count',
                     'goods_sold_count', 'credit_score']
    else:
        raw_user = user_sql.find_user_public(uid)
        user_keys = ['uid', 'username', 'age', 'gender', 'campus',
                     'credit_score', 'goods_on_sale_count',
                     'goods_sold_count', 'handover_success_count']

    if raw_user is None:
        return render_template('user/not_found.html'), 404

    user_dict = dict(zip(user_keys, raw_user))

    return render_template('user/profile.html',
                           active_tab='user' if is_self else 'home',
                           default_route='personal',
                           profile_user=user_dict,
                           is_self=is_self,
                           viewer_uid=viewer_uid)
```

**关键逻辑**：
- `is_self` = 当前登录用户 uid 是否等于 URL 中的 uid
- 自己 → 用 `find_user()`，别人 → 用 `find_user_public()`
- 模板变量由 `user` 改为 `profile_user`，新增 `is_self`、`viewer_uid`
- 如果用户不存在，返回 404 页面

#### 2.2.2 修改 `/user/page` — 兼容重定向

```python
@user_bp.route("/page")
def user_page():
    """个人中心页面（兼容旧路由，重定向到 /user/<uid>）"""
    if not session.get('login'):
        return redirect(url_for('index'))
    uid = session.get('uid')
    if not uid:
        return redirect(url_for('index'))
    return redirect(url_for('user.user_profile', uid=uid))
```

**说明**：旧的 `/user/page` 链接在 base.html 底部 tab bar、settings.html、feedback/list.html 中使用，改为重定向后这些链接都能正常工作，且逐步过渡到新 URL。

#### 2.2.3 保持 `/user/update_profile` 不变

`update_profile` 接口无需改动，它本身就有权限校验（检查 `session['uid']`）。

### 2.3 新增 API — `/api/user/<uid>/goods`（可选，建议做）

在 `blueprints/user.py` 或 `blueprints/home.py` 中新增：

```python
@user_bp.route("/<int:uid>/goods")
def user_goods(uid):
    """获取某用户正在出售的商品列表（公开）"""
    goods_db = Goods_SQL()
    raw_goods = goods_db.get_user_public_goods(uid)  # 需要在 Goods_SQL 中新增
    # 返回 JSON 供前端 AJAX 加载
    return jsonify({"code": 0, "data": raw_goods})
```

### 2.4 在 `SQL/Goods_SQL.py` 中新增方法

```python
def get_user_public_goods(self, uid):
    """获取某用户正在出售的商品（公开）"""
    conn = None
    try:
        conn = self.connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT g.goods_id, g.title, g.price, g.description, "
                "g.created_at, u.username, u.campus "
                "FROM goods g JOIN user u ON g.seller_uid = u.uid "
                "WHERE g.seller_uid = %s AND g.status = 'on_sale' "
                "ORDER BY g.created_at DESC",
                (uid,))
            return cur.fetchall()
    except Exception as e:
        print(f"查询用户商品失败: {e}")
        raise
    finally:
        if conn:
            conn.close()
```

---

## 三、模板变更

### 3.1 修改 `templates/user/profile.html` — 核心改动

#### 3.1.1 模板变量变更

- `{{ user }}` → `{{ profile_user }}`
- 新增 `{{ is_self }}`（布尔值）
- 新增 `{{ viewer_uid }}`（当前登录用户的 uid，别人看时有用）

#### 3.1.2 展示模式（`#profile-display`）— 区分自己/别人

**头部 Hero Card — 通用展示（自己和别人都一样）：**
- 头像占位（默认 SVG）
- 用户名：`{{ profile_user.username or '未设置用户名' }}`
- 性别和校区：`{{ profile_user.gender }} · {{ profile_user.campus }}`（别人看不到年龄）
- 信用积分：`{{ profile_user.credit_score or 0 }}`

**头部 Hero Card — 仅自己可见：**
- 编辑按钮（齿轮图标，`#btn-edit-profile`）：`{% if is_self %}...{% endif %}`
- 年龄显示：`{% if is_self and profile_user.age %}{{ profile_user.age }}岁{% endif %}`

**头部 Hero Card — 仅别人可见（即不在自己主页时）：**
- "发消息"按钮：点击后跳转到聊天页面 `{% if not is_self %}...{% endif %}`

```
{% if not is_self and viewer_uid %}
<button id="btn-send-message" onclick="startChatWithUser({{ profile_user.uid }})"
        style="...">
  <svg>消息图标</svg>
  发消息
</button>
{% endif %}
```

#### 3.1.3 编辑模式（`#profile-edit`）— 仅自己

整个编辑表单 `#profile-edit` 仍然包裹在 `{% if is_self %}` 中（目前它只在自己主页显示，别人看时完全不渲染）。

#### 3.1.4 功能菜单（`.profile-menu-list`）— 仅自己

```
{% if is_self %}
<!-- 发布物品、我的发布、信用积分、我的交易、发布商品、退出登录 -->
{% else %}
<!-- 可选：显示对方正在出售的商品列表 -->
<div class="user-goods-section">
  <h3>TA 在售的商品</h3>
  <div id="userGoodsList" class="goods-grid">
    <!-- JS 动态加载 -->
  </div>
</div>
{% endif %}
```

#### 3.1.5 统计信息 — 区分展示

自己看：展示完整统计（失物发布数、拾物报告数、交接成功数、在售商品数、已售商品数）
别人看：只展示公开统计（在售商品数、已售商品数、交接成功数、信用积分）

可以在 hero card 下方加一个统计条：

```html
<div class="profile-stats-bar">
  <div class="stat-item">
    <span class="stat-num">{{ profile_user.goods_on_sale_count or 0 }}</span>
    <span class="stat-label">在售</span>
  </div>
  <div class="stat-item">
    <span class="stat-num">{{ profile_user.goods_sold_count or 0 }}</span>
    <span class="stat-label">已售</span>
  </div>
  <div class="stat-item">
    <span class="stat-num">{{ profile_user.handover_success_count or 0 }}</span>
    <span class="stat-label">交接成功</span>
  </div>
  {% if is_self %}
  <div class="stat-item">
    <span class="stat-num">{{ profile_user.lost_posted_count or 0 }}</span>
    <span class="stat-label">失物发布</span>
  </div>
  <div class="stat-item">
    <span class="stat-num">{{ profile_user.found_reported_count or 0 }}</span>
    <span class="stat-label">拾物报告</span>
  </div>
  {% endif %}
</div>
```

### 3.2 新增 `templates/user/not_found.html` — 404 页面

```html
{% extends "layouts/base.html" %}
{% block title %}用户不存在 — 404 Has Found{% endblock %}
{% block content %}
<div style="text-align:center;padding:60px 20px">
  <svg width="80" height="80" viewBox="0 0 24 24" fill="none" stroke="#ccc" stroke-width="1.5">
    <circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/>
    <line x1="12" y1="16" x2="12.01" y2="16"/>
  </svg>
  <h2 style="margin-top:20px;color:#666">用户不存在</h2>
  <p style="color:#999;margin-top:8px">该用户可能已注销或 ID 无效</p>
  <a href="{{ url_for('index') }}" style="color:#E8734A;margin-top:16px;display:inline-block">返回首页</a>
</div>
{% endblock %}
```

### 3.3 修改 `templates/layouts/base.html` — 底部 Tab Bar 链接

将 "我的" tab 的链接从 `/user/page` 改为动态的 `/user/{{ session.uid }}`：

```html
<!-- 原来： -->
<a href="{{ url_for('user.user_page') }}" ...>

<!-- 改为： -->
<a href="{{ url_for('user.user_profile', uid=session.get('uid', 0)) }}" ...>
```

如果 `session.uid` 不存在，则跳回首页（由后端处理重定向）。

### 3.4 修改其他模板中的 `/user/page` 引用

| 文件 | 当前 | 改为 |
|---|---|---|
| `templates/user/settings.html` | `url_for('user.user_page')` | `url_for('user.user_profile', uid=session.get('uid', 0))` |
| `templates/feedback/list.html` | `url_for('user.user_page')` | `url_for('user.user_profile', uid=session.get('uid', 0))` |

### 3.5 在关键位置添加用户主页链接

需要在以下位置添加可点击的用户名/头像，跳转到用户主页：

| 位置 | 文件 | 改动 |
|---|---|---|
| 失物详情页 | `templates/lost/detail.html` | 失主用户名变成可点击链接 → `/user/{{ item.owner_uid }}` |
| 商品详情 | `templates/goods/` 或前端 JS | 卖家用户名/头像可点击 → `/user/{{ seller_uid }}` |
| 聊天页面 | `templates/chat/room.html` | 对方用户名可点击 → `/user/{{ other_uid }}` |
| 匹配结果页 | `templates/match/result.html` | 用户名可点击 → `/user/{{ uid }}` |

**统一的用户链接辅助函数**（可选）：

在模板中可以使用 `url_for('user.user_profile', uid=target_uid)` 生成链接。如果想更简洁，可以在 Flask 中注册一个全局模板函数。

---

## 四、前端 JS 变更

### 4.1 `templates/user/profile.html` 中的 JS

需要适配以下逻辑：

#### 4.1.1 条件初始化

```javascript
document.addEventListener('DOMContentLoaded', function() {
  var isSelf = {{ 'true' if is_self else 'false' }};

  if (isSelf) {
    // 现有的编辑功能绑定（btn-edit-profile, btn-close-edit, edit-form submit）
    initSelfProfile();
  } else {
    // 加载对方在售商品
    loadUserGoods({{ profile_user.uid }});
  }
});
```

#### 4.1.2 "发消息"功能

```javascript
async function startChatWithUser(targetUid) {
  // 方案 A：通过一个通用的"发起对话"接口
  // POST /chat/start-with-user  body: { target_uid }
  // 后端创建 conversation 并返回 conv_id，前端跳转

  // 方案 B：直接跳转到该用户的某个商品，从商品页发起聊天
  // 简单但不够直接

  // 推荐方案 A
  try {
    var resp = await fetch('/chat/start-with-user', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ target_uid: targetUid })
    });
    var data = await resp.json();
    if (data.success) {
      window.location.href = '/chat/' + data.conv_id;
    } else {
      showToast(data.message || '发起聊天失败');
    }
  } catch (e) {
    showToast('网络错误');
  }
}
```

#### 4.1.3 加载对方在售商品

```javascript
async function loadUserGoods(uid) {
  try {
    var resp = await fetch('/api/user/' + uid + '/goods');
    var data = await resp.json();
    if (data.code === 0 && data.data.length > 0) {
      renderGoodsList(data.data);
    } else {
      document.getElementById('userGoodsList').innerHTML =
        '<p style="color:#999;text-align:center;padding:20px">暂无在售商品</p>';
    }
  } catch (e) {
    console.error('加载用户商品失败', e);
  }
}
```

### 4.2 `static/js/base.js` — 更新路由

如果 `base.js` 中有对 `/user/page` 的硬编码引用，需要改为 `/user/` + uid。检查并更新路由映射。

---

## 五、聊天系统适配

### 5.1 新增 `POST /chat/start-with-user` 接口

在 `blueprints/chat.py` 中新增：

```python
@chat_bp.route("/start-with-user", methods=['POST'])
def start_conversation_with_user():
    """直接与某用户发起对话（不通过具体物品）"""
    if not session.get('login'):
        return jsonify({"success": False, "message": "请先登录"}), 401

    uid = session.get('uid')
    data = request.get_json()
    target_uid = data.get('target_uid')

    if not target_uid or uid == target_uid:
        return jsonify({"success": False, "message": "无效的目标用户"}), 400

    # 查找或创建这两个用户之间的 conversation
    chat_db = Chat_SQL()
    conv_id = chat_db.get_or_create_direct_conversation(uid, target_uid)

    return jsonify({"success": True, "conv_id": conv_id})
```

### 5.2 在 `SQL/Chat_SQL.py` 中新增方法

```python
def get_or_create_direct_conversation(self, uid1, uid2):
    """查找或创建两个用户之间的直接对话"""
    # 查询是否已有这两个用户之间的 conversation
    # 如果没有，创建一个（需要一个虚拟 item_id 或修改表结构支持无物品对话）
    # 根据现有表结构权衡实现方案
```

**注意**：当前 `conversations` 表依赖 `item_id`（失物/拾物物品）。要支持"直接对话"可能需要：
- 方案 A：在 `conversations` 表中允许 `item_id` 为 NULL（需要 ALTER TABLE）
- 方案 B：在 user profile 页的"发消息"按钮改为引导用户到对方某个商品下发消息（临时方案，但体验差）
- **推荐方案 A**：允许无物品对话，更灵活

```sql
-- SQL/config.py UPGRADE_STATEMENTS 中添加
ALTER TABLE conversations MODIFY COLUMN item_id INT NULL;
```

---

## 六、隐私 & 安全考量

### 6.1 不暴露的字段

以下字段**永远不**返回给其他用户（仅在 `find_user` 中返回，不在 `find_user_public` 中）：

| 字段 | 原因 |
|---|---|
| `phone_number` | 在 account 表，通过 uid 隔离，本就不暴露 |
| `password` | bcrypt hash，account 表 |
| `age` | 隐私，别人看时不在 hero card 上展示（模板中 `is_self` 判断） |
| `lost_posted_count` | 可以算半隐私（别人不需要知道） |
| `found_reported_count` | 同上 |

### 6.2 公开的字段

| 字段 | 原因 |
|---|---|
| `username` | 公开身份标识 |
| `campus` | 校区，方便同校交易 |
| `gender` | 可选展示 |
| `credit_score` | 信用积分，公开有助信任建立 |
| `goods_on_sale_count` | 公开 |
| `goods_sold_count` | 公开 |
| `handover_success_count` | 公开 |

### 6.3 接口安全检查清单

- [ ] `POST /user/update_profile`：已有 `session['uid']` 校验，不会越权
- [ ] `GET /user/<uid>`：只读取公开/自身数据，不修改
- [ ] `GET /api/user/<uid>/goods`：只返回 `status='on_sale'` 的商品，不返回已删除/已下架

---

## 七、实现步骤（推荐顺序）

### 第 1 步：SQL 层（~15 min）
- [ ] `SQL/User_SQL.py` — 新增 `find_user_public(uid)` 方法
- [ ] `SQL/Goods_SQL.py` — 新增 `get_user_public_goods(uid)` 方法
- [ ] `SQL/Chat_SQL.py` — 新增 `get_or_create_direct_conversation(uid1, uid2)` 方法
- [ ] `SQL/SQL_config.py` — UPGRADE_STATEMENTS 中添加 `ALTER TABLE conversations MODIFY item_id INT NULL`

### 第 2 步：后端路由（~20 min）
- [ ] `blueprints/user.py` — 新增 `user_profile(uid)` 路由
- [ ] `blueprints/user.py` — 修改 `user_page()` 为重定向
- [ ] `blueprints/user.py` — 新增 `user_goods(uid)` API
- [ ] `blueprints/chat.py` — 新增 `start_conversation_with_user()` 接口

### 第 3 步：模板 & 前端（~30 min）
- [ ] `templates/user/profile.html` — 区分 is_self / 非 is_self 两种 UI
- [ ] `templates/user/not_found.html` — 新建 404 页面
- [ ] `templates/layouts/base.html` — 更新底部 tab 链接
- [ ] `templates/user/settings.html` — 更新返回按钮链接
- [ ] `templates/feedback/list.html` — 更新返回按钮链接

### 第 4 步：全站链接（~15 min）
- [ ] `templates/lost/detail.html` — 失主用户名加链接
- [ ] `templates/chat/room.html` — 对方用户名加链接
- [ ] 商品相关模板/JS — 卖家用户名加链接
- [ ] 匹配结果页 — 用户名加链接

### 第 5 步：测试验证（~20 min）
- [ ] 自己看自己主页：显示编辑按钮、完整菜单、年龄
- [ ] 别人看自己主页：不显示编辑按钮、不显示年龄、显示"发消息"按钮
- [ ] 未登录看主页：显示公开信息，但"发消息"按钮不显示或提示登录
- [ ] 点击"发消息"：正确跳转到聊天页面
- [ ] 对方在售商品列表正确加载
- [ ] 旧链接 `/user/page` 正确重定向
- [ ] 404 用户不存在页面正常显示

---

## 八、涉及文件清单

| 文件 | 操作 | 说明 |
|---|---|---|
| `SQL/User_SQL.py` | 修改 | 新增 `find_user_public()` |
| `SQL/Goods_SQL.py` | 修改 | 新增 `get_user_public_goods()` |
| `SQL/Chat_SQL.py` | 修改 | 新增 `get_or_create_direct_conversation()` |
| `SQL/SQL_config.py` | 修改 | UPGRADE_STATEMENTS 添加 ALTER TABLE |
| `blueprints/user.py` | 修改 | 新增路由、修改旧路由 |
| `blueprints/chat.py` | 修改 | 新增 `start-with-user` 接口 |
| `templates/user/profile.html` | **重写** | 区分自己/别人两种 UI |
| `templates/user/not_found.html` | **新建** | 用户不存在页面 |
| `templates/layouts/base.html` | 修改 | 底部 tab 链接 |
| `templates/user/settings.html` | 修改 | 返回按钮链接 |
| `templates/feedback/list.html` | 修改 | 返回按钮链接 |
| `templates/lost/detail.html` | 修改 | 失主名加链接 |
| `templates/chat/room.html` | 修改 | 对方名加链接 |
| `templates/goods/*` / 相关 JS | 修改 | 卖家名加链接 |
| `templates/match/result.html` | 修改 | 用户名加链接 |
