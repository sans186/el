# 寻物启事模块接口文档（前端）

## 基本信息

| 项目 | 说明 |
|------|------|
| 模块名称 | 寻物启事（lost） |
| 路由前缀 | `/lost` |
| 权限要求 | 需要登录（除特殊说明外） |

---

## 页面路由

### 1. 发布寻物启事页面

**URL**：`/lost/upload`

**请求方式**：`GET`

**说明**：显示发布寻物启事的表单页面

**返回**：渲染 `lost_upload.html` 页面

---

### 2. 提交寻物启事

**URL**：`/lost/upload`

**请求方式**：`POST`

**权限**：需要登录

**请求头**：`Content-Type: multipart/form-data`

**参数说明**：

| 参数名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| last_seen_time | string | 是 | 最后见到的时间，格式：`YYYY-MM-DDTHH:MM`（示例：`2026-05-23T14:30`） |
| last_seen_location | string | 是 | 最后见到的地方 |
| description | string | 是 | 物品描述 |
| images | file | 否 | 物品图片，支持多张上传 |

**响应方式**：页面重定向（非 JSON）

- **成功**：跳转回 `/lost/upload` 页面，显示绿色提示"寻物启事发布成功"
- **失败**：停留在 `/lost/upload` 页面，显示红色错误提示

**前端调用示例**（原生表单）：
```html
<form action="/lost/upload" method="POST" enctype="multipart/form-data">
    <input type="datetime-local" name="last_seen_time" required>
    <input type="text" name="last_seen_location" required>
    <textarea name="description" required></textarea>
    <input type="file" name="images" multiple accept="image/*">
    <button type="submit">发布寻物启事</button>
</form>
```

---

# 用户反馈模块接口文档（前端）

## 基本信息

| 项目 | 说明 |
|------|------|
| 模块名称 | 用户反馈（feedback） |
| 路由前缀 | `/api/home/feedback` |
| 权限要求 | 需要登录（全部接口） |
| Content-Type | `application/json` |

---

## 接口列表

### 1. 提交反馈

**URL**：`/api/home/feedback`

**请求方式**：`POST`

**权限**：需要登录

**请求头**：`Content-Type: application/json`

**请求体 JSON 参数**：

| 参数名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| title | string | 是 | 反馈标题 |
| content | string | 是 | 反馈内容详情 |
| type | string | 否 | 反馈类型，默认 `other`。可选值：`bug`（问题反馈）、`suggestion`（建议）、`complaint`（投诉）、`other`（其他） |

**请求体示例**：
```json
{
    "title": "上传图片失败",
    "content": "点击上传按钮后没有任何反应，浏览器控制台报 500 错误",
    "type": "bug"
}
```

**成功响应** (200)：
```json
{
    "success": true,
    "feedback_id": 1,
    "message": "反馈提交成功"
}
```

**错误响应** (400/401)：
```json
{
    "success": false,
    "message": "反馈标题不能为空"
}
```

**前端调用示例**：
```javascript
const res = await fetch('/api/home/feedback', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
        title: '上传图片失败',
        content: '点击上传按钮后没有任何反应',
        type: 'bug'
    })
});
const data = await res.json();
if (data.success) {
    console.log('反馈ID:', data.feedback_id);
}
```

---

### 2. 获取我的反馈列表

**URL**：`/api/home/feedback`

**请求方式**：`GET`

**权限**：需要登录

**Query 参数**：

| 参数名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| limit | int | 否 | 每页条数，默认 20 |
| offset | int | 否 | 偏移量，默认 0 |

**成功响应** (200)：
```json
{
    "success": true,
    "feedbacks": [
        {
            "feedback_id": 1,
            "title": "上传图片失败",
            "content": "点击上传按钮后没有任何反应，浏览器控制台报 500 错误",
            "type": "bug",
            "status": "pending",
            "created_at": "2026-05-25 10:30:00",
            "updated_at": "2026-05-25 10:30:00"
        }
    ],
    "count": 1
}
```

**前端调用示例**：
```javascript
// 获取第1页，每页10条
const res = await fetch('/api/home/feedback?limit=10&offset=0');
const data = await res.json();
// data.feedbacks 数组，data.count 总数
```

---

### 3. 获取单条反馈详情

**URL**：`/api/home/feedback/<feedback_id>`

**请求方式**：`GET`

**权限**：需要登录

**路径参数**：

| 参数名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| feedback_id | int | 是 | 反馈ID，放在 URL 路径中 |

**成功响应** (200)：
```json
{
    "success": true,
    "feedback": {
        "feedback_id": 1,
        "uid": 5,
        "username": "张三",
        "title": "上传图片失败",
        "content": "点击上传按钮后没有任何反应，浏览器控制台报 500 错误",
        "type": "bug",
        "status": "pending",
        "created_at": "2026-05-25 10:30:00",
        "updated_at": "2026-05-25 10:30:00"
    }
}
```

**错误响应** (404)：
```json
{
    "success": false,
    "message": "反馈记录不存在"
}
```

**前端调用示例**：
```javascript
const res = await fetch('/api/home/feedback/1');
const data = await res.json();
if (data.success) {
    console.log('反馈状态:', data.feedback.status);
    // pending = 待处理, processing = 处理中, resolved = 已解决
}
```

---

## 字段说明

### 反馈类型（type）

| 值 | 含义 |
|------|------|
| bug | 问题反馈（报错、功能异常等） |
| suggestion | 功能建议 |
| complaint | 投诉 |
| other | 其他 |

### 处理状态（status）

| 值 | 含义 |
|------|------|
| pending | 待处理（用户刚提交） |
| processing | 处理中（客服已查看） |
| resolved | 已解决（客服已处理完毕） |