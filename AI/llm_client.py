"""
OpenAI 兼容的 LLM 客户端

封装视觉模型调用，使用 OpenAI 兼容 API 格式（支持智谱 GLM、OpenAI、DeepSeek 等）。
整个模块通过此类与外部 LLM 服务交互，隔离 API 细节。

扩展方式：若要接入非 OpenAI 兼容的模型（如 AWS Bedrock、本地 vLLM），
只需在此新增一个实现了相同 image_analysis() 签名的适配器类即可。
"""

import asyncio
import logging
from typing import Any, Dict, List, Optional, Tuple

from openai import OpenAI

from .config import LLM_MODEL, LLM_API_KEY, LLM_BASE_URL, LLM_TIMEOUT, LLM_MAX_TOKENS
from .exceptions import AICallError, ConfigurationError

log = logging.getLogger(__name__)

# 图片分析的默认提示词模板
DEFAULT_IMAGE_PROMPT = """请严格按以下 JSON 格式分析这张失物照片，不要包含任何额外解释或 markdown 标记：

{
  "category": "物品类别（中文）",
  "colors": ["主色1", "主色2"],
  "brand_or_text": "可见的品牌、Logo或文字，若无则填 null",
  "material": "材质描述，若无则填 null",
  "size_estimate": "尺寸估计（如 15x10cm），若无则填 null",
  "unique_details": "特殊标识、划痕、贴纸、挂件等显著特征，若无则填 null",
  "condition": "全新 / 轻度使用 / 明显磨损 / 破损 / 无法判断",
  "summary": "一句话总结，包含类别、颜色和最独特细节"
}

如果某项信息无法从图片中识别，对应字段值填写 null。
确保输出是合法 JSON，不要用 ```json``` 包裹，直接输出 JSON 对象。"""


class LLMClient:
    """
    OpenAI 兼容的视觉模型客户端。

    image_analysis() 为异步方法，内部将同步的 OpenAI SDK 调用
    放入线程池执行，避免阻塞事件循环。

    使用示例:
        client = LLMClient()
        text = await client.image_analysis(images_b64)
    """

    def __init__(
        self,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: int = LLM_TIMEOUT,
    ):
        self.model = model or LLM_MODEL
        self.api_key = api_key or LLM_API_KEY
        self.base_url = base_url or LLM_BASE_URL
        self.timeout = timeout

        if not self.api_key:
            raise ConfigurationError(
                "未设置 LLM API Key，请在环境变量中设置 GLM_API_KEY 或 OPENAI_API_KEY"
            )

        self.client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        log.info("LLMClient 初始化完成: model=%s, base_url=%s", self.model, self.base_url)

    async def image_analysis(
        self,
        images_b64: List[Tuple[str, str]],
        prompt: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: int = LLM_MAX_TOKENS,
    ) -> str:
        """
        对图片进行视觉分析，返回模型原始文本响应。

        Args:
            images_b64: [(base64_str, mime_type), ...] 图片数据列表
            prompt: 分析提示词，默认使用失物招领专用提示词
            temperature: 生成随机性 (0-1)
            max_tokens: 最大输出 token 数

        Returns:
            str: 模型原始输出文本

        Raises:
            AICallError: API 调用失败
        """
        if not images_b64:
            raise AICallError("未提供任何图片数据")

        user_prompt = prompt if prompt else DEFAULT_IMAGE_PROMPT

        # 构造多模态消息内容
        content: List[Dict[str, Any]] = [
            {"type": "text", "text": user_prompt}
        ]
        for b64str, mime in images_b64:
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{b64str}"},
            })

        messages = [{"role": "user", "content": content}]

        log.info("调用视觉模型: model=%s, images=%d", self.model, len(images_b64))

        # 在线程池中执行同步的 OpenAI SDK 调用，避免阻塞事件循环
        try:
            response = await asyncio.to_thread(
                self._call_api,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except Exception as e:
            raise AICallError(f"LLM API 调用失败: {e}") from e

        if not response.choices:
            raise AICallError("LLM 返回空响应（无 choices）")

        text = response.choices[0].message.content or ""
        log.debug("模型返回 %d 字符", len(text))
        return text

    def _call_api(
        self,
        messages: List[Dict[str, Any]],
        temperature: float,
        max_tokens: int,
    ):
        """同步调用 OpenAI 兼容 API（在线程池中执行）。"""
        return self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=self.timeout,
        )
