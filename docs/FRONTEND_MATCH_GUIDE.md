# 失物自动匹配 — 前端开发指南

## 页面概览

**URL**: `/match/result`

**触发场景**: 用户发布 lost_item 或 found_item 后自动跳转，展示系统匹配到的可能关联物品。

**数据生命周期**: session 一次性读取（读后即删），刷新页面将丢失匹配数据并重定向至首页。

---

## 模板数据变量

| 变量 | 类型 | 说明 |
|---|---|---|
| `source_type` | `'lost'` \| `'found'` | `'lost'` = 当前用户是失主，`'found'` = 当前用户是发现者 |
| `source_id` | `int` | 当前用户刚发布的物品 ID |
| `matches` | `list[dict]` | 匹配结果列表，可能为空 |
| `match_count` | `int` | 匹配数量 |

### source_type == 'lost' 时，matches 每项结构：

```json
{
  "found_id": 12,
  "finder_uid": 3,
  "finder_name": "张三",
  "found_time": "2026-05-26 14:30:00",
  "found_location": "图书馆二楼",
  "description": "【类别】钱包；【颜色】黑色；【品牌】Coach",
  "campus": "仙林校区",
  "score": 0.45,
  "match_reason": "较相似（类别相同(钱包)、颜色相似）"
}
```

### source_type == 'found' 时，matches 每项结构：

```json
{
  "lost_id": 7,
  "owner_uid": 5,
  "owner_name": "李四",
  "last_seen_time": "2026-05-25 10:00:00",
  "last_seen_location": "教学楼A",
  "description": "【类别】钱包；【颜色】黑色",
  "campus": "仙林校区",
  "score": 0.52,
  "match_reason": "高度相似（类别相同(钱包)、颜色相同(黑色)）"
}
```

---

## 卡片设计建议（Tinder 风格滑动）

当前模板已实现基础卡片纵向排列 + 点击按钮交互。若需 Tinder 风格左右滑动：

1. 使用 `touchstart / touchmove / touchend` 事件监听手指滑动方向。
2. 左滑 = 跳过（skipMatch），右滑 = 认领/通知。
3. 滑动过程中卡片跟随手指位移 + 旋转，超过阈值（如屏幕宽度 30%）触发动作。
4. 推荐使用 `transform: translateX() rotate()` 实现平滑动画。
5. 卡片堆叠效果：后方卡片使用 `scale(0.95)` + `translateY(-8px)` 模拟纵深。

---

## API 接口

### 1. 发起认领（失主专用）

```
POST /match/claim/<found_id>
Headers: Content-Type: application/json
Body: (empty)
```

**成功响应**:
```json
{ "success": true, "request_id": 1, "message": "认领请求已发送，等待发现者确认" }
```

**失败响应**:
```json
{ "success": false, "message": "您已对该物品发起过认领请求（状态: pending）" }
```

**调用方**: 失主视角，每张 found_item 卡片上的「立即认领」按钮。

### 2. 通知失主（发现者专用，预留）

```
POST /match/notify/<lost_id>
Headers: Content-Type: application/json
Body: (empty)
```

**响应**:
```json
{ "success": true, "message": "通知功能开发中，我们将尽快上线" }
```

**调用方**: 发现者视角，每张 lost_item 卡片上的「通知失主」按钮。

---

## 分数颜色规范

| 分数区间 | 标签样式类 | 颜色 | 含义 |
|---|---|---|---|
| ≥ 50% | `.score-badge.high` | 绿色 `#10B981` | 高度匹配 |
| 20% ~ 49% | `.score-badge.mid` | 琥珀色 `#F59E0B` | 较匹配 |
| < 20% | `.score-badge.low` | 灰色 `#B8A09A` | 低匹配 |

---

## 按钮状态

| 状态 | 表现 |
|---|---|
| 默认 | 正常颜色，可点击 |
| 加载中 | 按钮内显示 spinner + "处理中..."，禁用点击 |
| 成功 | 按钮变为绿色 + "已发起认领" / "已通知"，禁用 |
| 禁用 | 灰色，cursor: not-allowed |

点击任一按钮后同卡片其余按钮全部禁用，卡片半透明。

---

## 空状态

当 `matches` 为空时显示：
- 图标
- "暂未找到匹配物品"
- "我们将持续为你关注"
- "返回首页" 按钮（跳转 `/home`）

---

## 安全说明

- `/match/claim/<found_id>` 需要登录（session），接口会验证 found_item 状态和重复请求。
- 仅失主（owner）能发起认领；`create_claim_request` 的 `owner_uid` 参数来自 `session['uid']`，后端无额外失主身份鉴权——这是因为任意登录用户理论上都可以声称自己是失主，实际由发现者（finder）审查认领请求后确认。
- 如需严格限制"仅失主本人物品关联"，可在 `create_claim_request` 调用时传入 `lost_id` 并在服务端验证 `lost_item.owner_uid == session['uid']`。
