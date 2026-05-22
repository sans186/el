# 页面导航关联说明

## 📄 已创建的页面

### 1. 核心认证页面
- ✅ `templates/index.html` - 首页
- ✅ `templates/login.html` - 登录页面
- ✅ `templates/register.html` - 注册页面
- ✅ `templates/find_pwd.html` - 找回密码页面
- ✅ `templates/change_pwd.html` - 重置密码页面

### 2. JavaScript 文件（位于 static/js/）
- ✅ `login.js` - 登录页面脚本
- ✅ `register.js` - 注册页面脚本
- ✅ `find_pwd.js` - 找回密码页面脚本
- ✅ `change_pwd.js` - 重置密码页面脚本

## 🔗 页面关联关系

### 首页 (index.html)
**访问路径**: `http://localhost:5000/`

**导航链接**:
- 未登录状态：
  - 登录按钮 → `/auth/login`
  - 注册按钮 → `/auth/register`
- 已登录状态：
  - 发布失物招领（待实现）
  - 发布二手交易（待实现）
  - 退出登录 → `/auth/logout`

**功能卡片**:
- 失物招领 → 浏览失物（待实现）
- 二手交易 → 浏览商品（待实现）
- 信用积分 → 查看积分（待实现）

### 登录页面 (login.html)
**访问路径**: `http://localhost:5000/auth/login`

**导航链接**:
- 忘记密码？ → `/auth/find_pwd`
- 立即注册 → `/auth/register`
- 登录成功后 → 重定向到首页 `/`

### 注册页面 (register.html)
**访问路径**: `http://localhost:5000/auth/register`

**导航链接**:
- 立即登录 → `/auth/login`
- 注册成功后 → 重定向到登录页面 `/auth/login`

### 找回密码页面 (find_pwd.html)
**访问路径**: `http://localhost:5000/auth/find_pwd`

**导航链接**:
- 返回登录 → `/auth/login`
- 验证成功后 → 重定向到重置密码页面 `/auth/change_pwd`

### 重置密码页面 (change_pwd.html)
**访问路径**: `http://localhost:5000/auth/change_pwd`

**导航链接**:
- 返回登录 → `/auth/login`
- 修改成功后 → 重定向到登录页面 `/auth/login`

## 🎯 全局导航（base.html）

所有页面都继承 `base.html`，包含统一的导航栏：

### 顶部导航栏
- Logo → 首页 `/`
- 首页 → `/`
- 失物招领 → （待实现）
- 二手交易 → （待实现）

### 用户菜单
**未登录状态**:
- 登录 → `/auth/login`
- 注册 → `/auth/register`

**已登录状态**:
- 个人中心 → （待实现）
- 退出登录 → `/auth/logout`

### Toast 消息提示
- 自动显示后端 flash 消息
- 支持 success、error、warning、info 四种类型
- 3秒后自动消失

## 🚀 启动应用

```bash
cd /Users/fengdeqin/Desktop/EL/jfoot
python src/app.py
```

访问 `http://localhost:5000` 即可看到首页。

## 📋 后续待实现功能

1. **失物招领模块** (`lost_and_found.py`)
   - 发布失物信息
   - 浏览失物列表
   - 搜索和筛选

2. **二手交易模块** (`goods.py`)
   - 发布商品信息
   - 浏览商品列表
   - 收藏和评论

3. **用户中心模块** (`user.py`)
   - 个人信息管理
   - 我的发布
   - 信用积分查看

4. **其他功能**
   - 私信沟通
   - 评价系统
   - 数据统计展示
