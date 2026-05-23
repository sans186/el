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