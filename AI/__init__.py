"""
AI 模块 —— 失物招领系统的智能分析引擎

模块化设计，按功能拆分文件：
  base.py            —— Abstract base class for AI services
  config.py          —— Configuration from environment variables
  exceptions.py      —— Custom exception hierarchy
  utils.py           —— Image loading, path building utilities
  llm_client.py      —— OpenAI-compatible LLM client (vision models)
  lost_item_analyzer.py —— Lost item image recognition service

使用示例：
    import asyncio
    from AI import analyze_lost_item

    result = asyncio.run(analyze_lost_item(uid=1, log_id=42))
    print(result)

扩展新 AI 能力：
  1. 继承 BaseAIService
  2. 实现 async def analyze(self, **kwargs) -> dict
  3. 在本文件注册导出

============================================================
FastAPI 路由集成示例
============================================================

    from fastapi import APIRouter, HTTPException
    from AI import analyze_lost_item, AIServiceError

    ai_router = APIRouter(prefix="/api/ai", tags=["AI"])

    @ai_router.post("/lost-item/analyze")
    async def analyze_lost_item_endpoint(uid: str, log_id: str):
        result = await analyze_lost_item(uid=uid, log_id=log_id)
        if not result["success"]:
            raise HTTPException(status_code=422, detail=result)
        return result

    # 注册到 FastAPI app:
    # app.include_router(ai_router)
"""

import asyncio
import logging
from typing import Any, Dict, Optional

from .base import BaseAIService
from .config import (
    LLM_MODEL,
    LLM_API_KEY,
    LLM_BASE_URL,
    LLM_TIMEOUT,
    LLM_MAX_TOKENS,
    MAX_IMAGE_SIZE_MB,
    MAX_IMAGES_PER_ANALYSIS,
    LOG_LEVEL,
)
from .exceptions import (
    AIServiceError,
    ConfigurationError,
    ImageError,
    ImageDirectoryNotFoundError,
    NoImagesFoundError,
    ImageLoadError,
    ImageTooLargeError,
    AICallError,
    AIResponseParseError,
)
from .llm_client import LLMClient
from .lost_item_analyzer import LostItemAnalyzer

log = logging.getLogger(__name__)

# ---- 便捷主调用函数 ----

async def analyze_lost_item(
    uid: str | int,
    log_id: str | int,
    max_images: int = MAX_IMAGES_PER_ANALYSIS,
    custom_prompt: Optional[str] = None,
) -> Dict[str, Any]:
    """
    分析失物照片，返回结构化识别结果。

    这是模块对外暴露的主入口函数，内部完成：
      拼路径 → 取前 N 张图 → 调用多模态视觉模型 → 返回标准化结果

    Args:
        uid: 用户 ID
        log_id: 失物日志 ID
        max_images: 最多分析的图片数（默认 3）
        custom_prompt: 自定义分析提示词，默认使用失物招领专用提示词

    Returns:
        {
            "success": True,
            "uid": "1",
            "log_id": "42",
            "image_count": 3,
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

        失败时:
        {
            "success": False,
            "error": "IMAGE_DIR_NOT_FOUND",
            "detail": "..."
        }
    """
    analyzer = LostItemAnalyzer()
    return await analyzer.analyze(
        uid=uid,
        log_id=log_id,
        max_images=max_images,
        custom_prompt=custom_prompt,
    )


def analyze_lost_item_sync(
    uid: str | int,
    log_id: str | int,
    max_images: int = MAX_IMAGES_PER_ANALYSIS,
    custom_prompt: Optional[str] = None,
) -> Dict[str, Any]:
    """
    analyze_lost_item 的同步版本。

    供不方便使用 async/await 的场景调用（如 Flask 普通视图函数）。

    用法:
        result = analyze_lost_item_sync(uid=1, log_id=42)
    """
    return asyncio.run(
        analyze_lost_item(
            uid=uid,
            log_id=log_id,
            max_images=max_images,
            custom_prompt=custom_prompt,
        )
    )


# ---- 导出列表（显式控制公开 API） ----

__all__ = [
    # 主入口
    "analyze_lost_item",
    "analyze_lost_item_sync",
    # 基础类
    "BaseAIService",
    "LLMClient",
    "LostItemAnalyzer",
    # 配置常量
    "LLM_MODEL",
    "LLM_API_KEY",
    "LLM_BASE_URL",
    # 自定义异常
    "AIServiceError",
    "ConfigurationError",
    "ImageError",
    "ImageDirectoryNotFoundError",
    "NoImagesFoundError",
    "ImageLoadError",
    "ImageTooLargeError",
    "AICallError",
    "AIResponseParseError",
]
