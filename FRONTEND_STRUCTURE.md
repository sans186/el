# 前端代码文件结构图

## 📁 项目静态资源目录结构

```
jfoot/
├── static/
│   ├── css/                          # 样式文件目录
│   │   ├── auth/                     # 认证页面样式
│   │   │   ├── auth.css              # 登录、注册、找回密码等认证页面样式 (107行)
│   │   │   └── entry.css             # 入口页面样式 (151行)
│   │   ├── base/                     # 基础样式
│   │   │   └── base.css              # 字体、变量、重置、应用外壳、全局背景图片 (105行)
│   │   ├── components/               # 通用组件样式
│   │   │   └── components.css        # 返回按钮、标签、弹窗、Toast、空状态等 (135行)
│   │   ├── features/                 # 功能模块样式
│   │   │   └── features.css          # 相机、详情、市场、个人中心等 (345行)
│   │   ├── home/                     # 首页相关样式
│   │   │   └── home.css              # Hero区、快捷网格、信息流卡片 (168行)
│   │   ├── layout/                   # 布局组件样式
│   │   │   └── layout.css            # 顶部栏、主内容区、底部标签栏 (140行)
│   │   └── gaode_map.css             # 高德地图样式 (216行)
│   │
│   ├── images/                       # 图片资源目录
│   │   ├── default_avatar.jpg        # 默认头像
│   │   └── 南京大学校园风景图_4K/     # 背景图片集 (22张)
│   │
│   ├── js/                           # JavaScript 文件目录
│   │   ├── auth/                     # 认证相关脚本
│   │   │   ├── login.js              # 登录页面交互逻辑
│   │   │   ├── register.js           # 注册页面验证与提交
│   │   │   └── logout.js             # 登出功能
│   │   ├── home/                     # 首页功能脚本
│   │   │   └── home.js               # 失物招领、二手市场、个人中心等功能 (14.4KB)
│   │   ├── base.js                   # 基础功能模块 (11.9KB)
│   │   │                             # - Mock数据、工具函数、认证状态管理
│   │   │                             # - 路由系统、全局事件绑定
│   │   └── gaode_map.js              # 高德地图功能 (16.0KB)
│   │
│   └── users/                        # 用户上传文件目录
│
└── templates/                        # HTML 模板目录
    ├── layouts/                      # 布局模板
    │   └── base.html                 # 基础模板（所有页面继承）
    │                                 # 引用: base.css + layout.css + components.css + base.js
    │
    ├── auth/                         # 认证页面
    │   ├── login.html                # 登录页面
    │   │                             # 额外引用: auth.css + auth/login.js
    │   ├── register.html             # 注册页面
    │   │                             # 额外引用: auth.css + auth/register.js
    │   ├── find_pwd.html             # 找回密码页面
    │   │                             # 额外引用: auth.css
    │   └── change_pwd.html           # 修改密码页面
    │                                 # 额外引用: auth.css
    │
    ├── entry.html                    # 入口页面（未登录用户访问根路径显示）
    │                                 # 引用: base.css + auth/entry.css
    │
    ├── index.html                    # SPA 主入口页面（已登录用户访问根路径显示）
    │                                 # 引用: base.css + layout.css + home.css 
    │                                 #       + components.css + features.css
    │                                 #       + base.js + home/home.js + auth/logout.js
    │
    └── gaode_map.html                # 高德地图页面
                                      # 引用: gaode_map.css + gaode_map.js
```

## 📋 文件说明

### CSS 模块划分

| 模块 | 文件路径 | 行数 | 主要功能 |
|------|---------|------|---------|
| **基础样式** | `static/css/base/base.css` | 87 | 字体引入、CSS变量、全局重置、应用外壳 |
| **布局组件** | `static/css/layout/layout.css` | 129 | 顶部导航栏、主内容区、浮动按钮、底部标签栏 |
| **首页样式** | `static/css/home/home.css` | 163 | Hero区域、快捷操作网格、信息流卡片列表 |
| **认证样式** | `static/css/auth/auth.css` | 102 | 登录界面、注册界面、视图标题 |
| **通用组件** | `static/css/components/components.css` | 108 | 筛选标签、状态徽章、Toast提示、弹窗、空状态 |
| **功能模块** | `static/css/features/features.css` | 358 | 相机发布、详情页、二手市场网格、个人中心、响应式适配 |

### JS 模块划分

| 模块 | 文件路径 | 大小 | 主要功能 |
|------|---------|------|---------|
| **基础功能** | `static/js/base.js` | 11.7KB | Mock数据、工具函数、认证状态、路由系统、全局事件 |
| **登录功能** | `static/js/auth/login.js` | - | 登录表单处理 |
| **注册功能** | `static/js/auth/register.js` | - | 注册表单验证与提交 |
| **登出功能** | `static/js/auth/logout.js` | - | 用户登出逻辑 |
| **首页功能** | `static/js/home/home.js` | - | 失物招领、二手市场、相机发布、个人中心等所有首页功能 |

### HTML 模板层级

```
base.html (基础模板)
├── 头部: 引入 base.css + layout.css + components.css + base.js
├── 主体: {% block content %}{% endblock %}
└── 尾部: {% block extra_js %}{% endblock %}

认证页面 (继承 base.html)
├── login.html → 额外加载 auth.css + auth/login.js
├── register.html → 额外加载 auth.css + auth/register.js
├── find_pwd.html → 额外加载 auth.css
└── change_pwd.html → 额外加载 auth.css

SPA 主页面 (独立，不继承 base.html)
└── index.html → 加载全部 CSS + base.js + home/home.js + auth/logout.js
```

## 🎯 模块化优势

✅ **按需加载**：每个页面只加载所需的 CSS 和 JS  
✅ **职责清晰**：每个文件专注于单一功能模块  
✅ **易于维护**：修改时互不影响，降低耦合度  
✅ **保持兼容**：所有选择器与原有代码完全一致  
✅ **结构规范**：前端资源目录与模板目录保持一致  

## ⚠️ 注意事项

1. **删除的旧文件**：
   - ❌ `static/js/app.js` - 已拆分为 base.js + home/home.js + auth/*.js
   - ❌ `static/js/register.js` - 已迁移至 auth/register.js
   - ❌ `static/css/mobile_style.css` - 已拆分为 6 个模块
   - ❌ `static/css/register.css` - 已合并至 auth/auth.css

2. **保留的文件**：
   - ✅ `static/js/gaode_map.js` - 高德地图功能仍在使用
   - ✅ `static/css/gaode_map.css` - 高德地图样式仍在使用

3. **启动方式**：
   ```bash
   chmod +x run.sh
   ./run.sh
   ```
   访问地址：http://localhost:8080
