# src/tools 工具模块

本模块提供项目中通用的文件操作、用户管理、AI 识别等工具类，遵循**职责单一**原则，
按功能划分为不同的子类，所有方法均为静态方法或实例方法，可在蓝图中直接调用。

---

## 目录结构

```
src/tools/
├── __init__.py       # 统一导出
├── File_tool.py      # 文件操作基类 + Find/Lost 子类
├── user_tool.py      # 用户文件管理
├── ai_tool.py        # AI 图片识别
└── readme.md         # 本文档
```

---

## 1. FileTool —— 基础文件操作（静态方法）

**所有方法均为 `@staticmethod`，可直接通过类名调用。**

| 方法 | 说明 |
|------|------|
| `FileTool.read_json(path, key=None)` | 读取 JSON 文件，指定 key 则返回对应值 |
| `FileTool.write_json(path, key, value)` | 写入键值对到 JSON（文件不存在则自动创建）|
| `FileTool.init_json(path, defaults={})` | 初始化 JSON 文件（仅空文件/不存在时写入默认值）|
| `FileTool.read_txt(path)` | 读取文本文件全部内容 |
| `FileTool.write_txt(path, text, append=False)` | 写入文本，`append=True` 追加 |
| `FileTool.save_images(image_dir, images)` | 保存 Flask `FileStorage` 图片列表到指定目录，返回路径列表 |
| `FileTool.remove_dir(dir_path)` | 安全删除目录 |
| `FileTool.get_user_config_path(uid)` | 获取 `static/users/{uid}/upload/config.json` 路径 |

### 调用示例

```python
from src.tools.File_tool import FileTool

# JSON 读写
FileTool.init_json("config.json", {"counter": 0})
FileTool.write_json("config.json", "counter", 5)
count = FileTool.read_json("config.json", "counter")  # 5

# 图片保存
paths = FileTool.save_images("/path/to/dir", image_list)
```

---

## 2. FindFileTool —— 寻物（find）文件操作子类

继承 `FileTool`，专责管理 `static/users/{uid}/upload/find/{id}/` 目录。

| 方法 | 说明 |
|------|------|
| `FindFileTool.get_next_id(uid)` | 读取 `config.json` 中 `find_number`，+1 后写回并返回新 ID |
| `FindFileTool.get_image_dir(uid, find_id)` | 返回图片目录 `Path` 对象 |
| `FindFileTool.save_images(uid, find_id, images)` | 保存图片到 `upload/find/{find_id}/`，返回路径列表 |
| `FindFileTool.delete_images(uid, find_id)` | 删除整个 `find/{find_id}/` 目录 |

### 调用示例

```python
from src.tools.File_tool import FindFileTool

new_id = FindFileTool.get_next_id(uid=1)
# config.json: {"find_number": 1, "lost_number": 0} → 返回 1，更新 find_number=1

saved = FindFileTool.save_images(uid=1, find_id=new_id, images=files)
# 图片保存至 static/users/1/upload/find/1/xxx.jpg

FindFileTool.delete_images(uid=1, find_id=new_id)
# 删除 static/users/1/upload/find/1/ 整个目录
```

---

## 3. LostFileTool —— 寻物启事（lost）文件操作子类

继承 `FileTool`，专责管理 `static/users/{uid}/upload/lost/{id}/` 目录。

方法签名与 `FindFileTool` 一致，操作的是 `lost_number` 和 `upload/lost/` 目录。

| 方法 | 说明 |
|------|------|
| `LostFileTool.get_next_id(uid)` | 读取 `config.json` 中 `lost_number`，+1 后返回 |
| `LostFileTool.get_image_dir(uid, lost_id)` | 返回图片目录 `Path` 对象 |
| `LostFileTool.save_images(uid, lost_id, images)` | 保存图片到 `upload/lost/{lost_id}/` |
| `LostFileTool.delete_images(uid, lost_id)` | 删除整个 `lost/{lost_id}/` 目录 |

---

## 4. User_tool —— 用户文件管理

实例类，封装用户维度的文件操作，内部委托给 `FileTool`/`FindFileTool`/`LostFileTool`。

| 方法 | 说明 |
|------|------|
| `User_tool(uid)` | 构造，传入用户 ID |
| `.new_user()` | 创建用户目录结构 + 默认头像 + 初始化 config.json |
| `.init_user_dir()` | 仅初始化目录结构（`upload/find/`, `upload/lost/`, `upload/goods/`, `config.json`）|
| `.init_avatar()` | 复制默认头像 |
| `.get_next_find_id()` | 获取下一个 find ID |
| `.insert_find_images(find_id, images)` | 保存 find 图片 |
| `.delete_find_images(find_id)` | 删除 find 图片 |
| `.get_next_lost_id()` | 获取下一个 lost ID |
| `.insert_lost_images(lost_id, images)` | 保存 lost 图片 |
| `.delete_lost_images(lost_id)` | 删除 lost 图片 |

### 调用示例

```python
from src.tools.user_tool import User_tool

ut = User_tool(uid=1)
ut.new_user()                              # 首次使用：创建目录
find_id = ut.get_next_find_id()            # 获取 ID
paths = ut.insert_find_images(find_id, images)  # 保存图片
ut.delete_find_images(find_id)             # 删除图片
```

---

## 5. AITool —— AI 图片识别

封装 `AI/src/LLM_CLASS.py` 的视觉模型，对图片进行智能分析。

| 方法 | 说明 |
|------|------|
| `AITool.analyze_image(image_path, llm=None)` | 分析单张图片，返回描述文本 |
| `AITool.analyze_images(image_paths, llm=None)` | 分析多张图片，拼接为综合描述（超 500 字截断）|

- `llm` 参数可选，默认使用 `AI/src/LLM_CLASS.py` 中的 `current_llm`（GLM-4.6V）

### 调用示例

```python
from src.tools.ai_tool import AITool

# 单张
desc = AITool.analyze_image("static/users/1/upload/find/1/photo.jpg")

# 多张 → 综合描述
desc = AITool.analyze_images([
    "static/users/1/upload/find/1/photo1.jpg",
    "static/users/1/upload/find/1/photo2.jpg",
])
```

---

## 6. 完整流程示例（find 寻物发布）

```python
from flask import session, request
from src.tools.user_tool import User_tool
from src.tools.ai_tool import AITool
from SQL.Find_SQL import Find_SQL

uid = session.get("uid")
user_tool = User_tool(uid)
images = request.files.getlist("images")

# 1. 获取目录 ID
find_id = user_tool.get_next_find_id()

# 2. 保存图片
saved = user_tool.insert_find_images(find_id, images)

# 3. AI 识别
ai_desc = AITool.analyze_images(saved)

# 4. 写入数据库（传入 find_id 使 DB ID 与目录 ID 一致）
db = Find_SQL()
db.report_found_item(uid, found_time, location, ai_desc, find_id)
```

---

## config.json 格式

位于 `static/users/{uid}/upload/config.json`：

```json
{
  "find_number": 0,
  "lost_number": 0
}
```

每次新发布时对应计数器 +1，ID 用于命名图片目录。

---

## 修改记录

- **2026-05-24**: 重构整个 `src/tools/` 模块
  - `File_tool.py`: 重写，补全所有静态方法，新增 `FileTool` 基类、`FindFileTool`、`LostFileTool` 子类（职责单一化）
  - `user_tool.py`: 优化，修复 `init_user_dir` 中 config.json 创建方式（从 `mkdir` 改为 JSON 文件初始化），修复方法签名，委托给 FileTool 子类
  - `ai_tool.py`: 新增，封装 AI 图片识别（单张/多张）
  - `blueprints/find.py`: 修复模块级 User_tool 实例化 bug，整合 ID 管理 + 图片保存 + AI 识别全流程
  - `SQL/Find_SQL.py`: `report_found_item` 新增可选 `found_id` 参数，支持外部指定记录 ID 以保持与文件目录 ID 一致
  - `__init__.py`: 添加统一导出