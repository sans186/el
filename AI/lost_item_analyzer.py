"""
失物识别分析器

实现失物图片的多模态 AI 分析，输出结构化 JSON 结果。
继承 BaseAIService，是 AI 模块对外提供的第一项具体服务。

未来扩展新能力（如人脸匹配、文本分析）时：
  1. 在本目录新增文件（如 face_matcher.py、text_analyzer.py）
  2. 继承 BaseAIService，实现 analyze() 方法
  3. 在 __init__.py 中导出
"""

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

from .base import BaseAIService
from .config import MAX_IMAGES_PER_ANALYSIS
from .exceptions import (
    AICallError,
    AIResponseParseError,
    ImageDirectoryNotFoundError,
    ImageError,
    NoImagesFoundError,
)
from .llm_client import LLMClient
from .utils import build_image_dir, load_images_from_dir

log = logging.getLogger(__name__)


class LostItemAnalyzer(BaseAIService):
    """
    失物图片识别分析器。

    读取用户失物目录下的图片，调用多模态视觉模型生成结构化描述。
    """

    def __init__(self, llm_client: Optional[LLMClient] = None):
        super().__init__(name="LostItemAnalyzer")
        self.llm = llm_client or LLMClient()

    async def analyze(
        self,
        uid: str | int,
        log_id: str | int,
        max_images: int = MAX_IMAGES_PER_ANALYSIS,
        custom_prompt: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        分析失物图片并返回结构化结果。

        执行流程：
          1. 构建图片目录路径
          2. 加载前 N 张图片（base64 编码）
          3. 调用多模态视觉模型
          4. 解析模型返回的 JSON
          5. 返回标准化结果

        Args:
            uid: 用户 ID
            log_id: 失物日志 ID
            max_images: 最多分析的图片数量
            custom_prompt: 自定义分析提示词，默认使用内置提示词

        Returns:
            Dict 包含:
                - success: bool
                - uid: 用户 ID（回显）
                - log_id: 日志 ID（回显）
                - image_count: 实际分析的图片数
                - result: 结构化分析结果（成功时，包含 category/colors/...）
                - error / detail: 失败信息（失败时）

        Raises:
            不抛出异常，所有错误均通过返回字典中的 success=False 表达。
        """
        result_base = {
            "uid": str(uid),
            "log_id": str(log_id),
            "image_count": 0,
        }

        # ---- Step 1: 加载图片 ----
        try:
            dir_path = build_image_dir(uid, log_id)
            log.info("开始分析失物: uid=%s, log_id=%s, 目录=%s", uid, log_id, dir_path)
            images = load_images_from_dir(dir_path, max_count=max_images)
        except ImageDirectoryNotFoundError as e:
            log.warning("图片目录不存在: %s", e)
            return {**result_base, "success": False, "error": "IMAGE_DIR_NOT_FOUND", "detail": str(e)}
        except NoImagesFoundError as e:
            log.warning("无有效图片: %s", e)
            return {**result_base, "success": False, "error": "NO_IMAGES_FOUND", "detail": str(e)}
        except ImageError as e:
            log.error("图片加载异常: %s", e)
            return {**result_base, "success": False, "error": "IMAGE_LOAD_ERROR", "detail": str(e)}

        result_base["image_count"] = len(images)

        # 抽取 (base64, mime) 对
        images_b64: List[Tuple[str, str]] = [(b64, mime) for _, b64, mime in images]

        # ---- Step 2: 调用视觉模型 ----
        try:
            raw_response = await self.llm.image_analysis(
                images_b64=images_b64,
                prompt=custom_prompt,
            )
        except AICallError as e:
            log.error("LLM 调用失败: %s", e)
            return {**result_base, "success": False, "error": "AI_CALL_ERROR", "detail": str(e)}

        # ---- Step 3: 解析 JSON 结果 ----
        try:
            parsed = self._parse_json_response(raw_response)
        except AIResponseParseError as e:
            log.warning("JSON 解析失败: %s\n原始响应:\n%s", e, raw_response[:500])
            return {
                **result_base,
                "success": False,
                "error": "PARSE_ERROR",
                "detail": str(e),
                "raw_response": raw_response,
            }

        # ---- Step 4: 标准化输出 ----
        result = {
            **result_base,
            "success": True,
            "result": {
                "category": parsed.get("category"),
                "colors": parsed.get("colors", []),
                "brand_or_text": parsed.get("brand_or_text"),
                "material": parsed.get("material"),
                "size_estimate": parsed.get("size_estimate"),
                "unique_details": parsed.get("unique_details"),
                "condition": parsed.get("condition"),
                "summary": parsed.get("summary"),
            },
        }
        log.info("失物分析完成: uid=%s, log_id=%s, category=%s", uid, log_id, result["result"]["category"])
        return result

    @staticmethod
    def _parse_json_response(text: str) -> Dict[str, Any]:
        """
        从模型原始输出中提取 JSON 对象。

        处理常见的格式问题：markdown 代码块包裹、前后多余文本等。

        Args:
            text: 模型原始输出

        Returns:
            解析后的字典

        Raises:
            AIResponseParseError: 无法提取有效 JSON
        """
        cleaned = text.strip()

        # 移除可能的 ```json ... ``` 包裹
        if cleaned.startswith("```"):
            # 找到第一个换行后和最后一个 ``` 之间的内容
            start = cleaned.find("\n")
            end = cleaned.rfind("```")
            if start != -1 and end != -1 and end > start:
                cleaned = cleaned[start:end].strip()
            else:
                # 单行 ```json{...}``` 格式
                cleaned = cleaned.strip("`")
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:].strip()

        # 尝试找到 JSON 对象的起止花括号
        brace_start = cleaned.find("{")
        brace_end = cleaned.rfind("}")
        if brace_start != -1 and brace_end != -1 and brace_end > brace_start:
            cleaned = cleaned[brace_start:brace_end + 1]

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as e:
            raise AIResponseParseError(f"无法解析模型输出为 JSON: {e}") from e
