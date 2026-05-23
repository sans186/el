# AI 模块

失物招领系统的智能分析引擎，基于多模态视觉大模型实现失物图片的自动识别与结构化描述。

## 目录结构

```
AI/
  __init__.py              # 包入口，导出公开 API
  base.py                  # BaseAIService 抽象基类
  config.py                # 环境变量配置
  exceptions.py            # 自定义异常层级
  utils.py                 # 图片加载、路径拼接、base64 编码
  llm_client.py            # OpenAI 兼容视觉模型客户端
  lost_item_analyzer.py    # 失物识别分析器
```

## 快速开始

### 1. 配置环境变量

在项目根目录 `.env` 中设置：

```bash
# 模型名（默认 glm-4.6v）
LLM_MODEL=glm-4.6v

# API Key（按服务商选择，优先级：GLM_API_KEY > OPENAI_API_KEY > DEEPSEEK_API_KEY）
GLM_API_KEY=你的智谱API密钥

# API 端点（默认智谱开放平台）
LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4/

# 可选参数
MAX_IMAGE_SIZE_MB=20      # 单张图片最大 MB
MAX_IMAGES_PER_ANALYSIS=3  # 每次分析最多取几张图
LLM_TIMEOUT=60             # API 调用超时秒数
```

### 2. 安装依赖

```bash
pip install openai Pillow python-dotenv
```

### 3. 调用示例

```python
import asyncio
from AI import analyze_lost_item, analyze_lost_item_sync

# ---- 异步调用（FastAPI / 异步 Flask） ----
result = await analyze_lost_item(uid=1, log_id=42)

# ---- 同步调用（普通 Flask 视图函数） ----
result = analyze_lost_item_sync(uid=1, log_id=42)

# ---- 自定义提示词 ----
result = await analyze_lost_item(
    uid=1, log_id=42,
    custom_prompt="请识别图片中的物品并描述其特征，输出JSON格式。"
)
```

### 4. 图片目录约定

图片需存放在：`static/users/{uid}/upload/find/{log_id}/`

支持格式：jpg, jpeg, png, gif, webp, bmp。按文件名排序，默认取前 3 张。

## 返回值

### 成功

```json
{
    "success": true,
    "uid": "1",
    "log_id": "42",
    "image_count": 2,
    "result": {
        "category": "钱包",
        "colors": ["黑色", "棕色"],
        "brand_or_text": "COACH",
        "material": "皮革",
        "size_estimate": "12x8cm",
        "unique_details": "右下角有磨损，金属扣上有划痕",
        "condition": "轻度使用",
        "summary": "黑色 COACH 皮质钱包，右下角磨损，金属扣划痕"
    }
}
```

### 失败

| error 码 | 含义 |
|---|---|
| `IMAGE_DIR_NOT_FOUND` | 图片目录不存在 |
| `NO_IMAGES_FOUND` | 目录下无有效图片 |
| `IMAGE_LOAD_ERROR` | 图片读取/解码失败 |
| `AI_CALL_ERROR` | LLM API 调用失败 |
| `PARSE_ERROR` | 模型返回无法解析为 JSON |

失败时始终返回 `success: false`，不会抛出未捕获异常。

```json
{
    "success": false,
    "uid": "1",
    "log_id": "42",
    "image_count": 0,
    "error": "IMAGE_DIR_NOT_FOUND",
    "detail": "图片目录不存在: static/users/1/upload/find/42"
}
```

## FastAPI 集成

```python
from fastapi import APIRouter, HTTPException
from AI import analyze_lost_item

ai_router = APIRouter(prefix="/api/ai", tags=["AI"])

@ai_router.post("/lost-item/analyze")
async def analyze_lost_item_endpoint(uid: str, log_id: str):
    result = await analyze_lost_item(uid=uid, log_id=log_id)
    if not result["success"]:
        raise HTTPException(status_code=422, detail=result)
    return result
```

## 扩展新 AI 能力

1. 新建文件（如 `face_matcher.py`），继承 `BaseAIService`
2. 实现 `async def analyze(self, **kwargs) -> dict`
3. 在 `__init__.py` 中导入并加入 `__all__`

```python
from .base import BaseAIService

class FaceMatcher(BaseAIService):
    async def analyze(self, image_path: str, **kwargs) -> dict:
        ...
```

`LLMClient` 可在新服务中复用，直接注入即可：`self.llm = LLMClient()`。
