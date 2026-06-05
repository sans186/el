"""LLM 视觉模型客户端 —— 支持 OpenAI 兼容的多模态 API"""
import base64
import os
from io import BytesIO

from dotenv import load_dotenv
from openai import OpenAI
from PIL import Image, UnidentifiedImageError

load_dotenv()

# 失物招领分析的默认提示词
DEFAULT_IMAGE_PROMPT = """请严格按以下 JSON 格式输出这张失物照片的分析结果，不要包含任何额外解释或标记：
{
  "category": "物品类别（中文）",
  "colors": ["主色1", "主色2"],
  "brand_or_text": "可见的品牌、Logo或文字，若无则填 null",
  "material": "材质",
  "size_estimate": "尺寸估计",
  "unique_details": "特殊标识、划痕、贴纸等细节",
  "condition": "全新/轻度使用/明显磨损/破损",
  "summary": "一句话总结，包含类别、颜色和最独特细节"
}
如果某项信息无法从图片中识别，对应字段值填写 null。确保输出是合法的 JSON。"""


class LLMClient:
    """OpenAI 兼容的多模态 LLM 客户端"""

    def __init__(self, model=None, api_key=None, base_url=None):
        self.model = model or os.environ.get("GLM_MODEL", "glm-4v-flash")
        self.api_key = api_key or os.environ.get("GLM_API_KEY")
        self.base_url = base_url or os.environ.get("GLM_BASE_URL", "https://open.bigmodel.cn/api/paas/v4/")
        if not self.api_key:
            raise ValueError("GLM_API_KEY 未设置，请在 .env 文件中配置")
        self.client = OpenAI(api_key=self.api_key, base_url=self.base_url)

    def image_resp(self, image_path, prompt=None, temperature=0.2, max_tokens=1000, timeout=60, **kwargs):
        """发送图片到视觉模型进行识别分析

        Args:
            image_path: 图片文件路径
            prompt: 自定义提示词，默认使用失物招领分析提示词
            temperature: 生成温度
            max_tokens: 最大输出 token 数
            timeout: 请求超时秒数
            **kwargs: 透传给 OpenAI API 的额外参数

        Returns:
            openai.types.chat.chat_completion.ChatCompletion
        """
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"图片文件不存在: {image_path}")

        file_size = os.path.getsize(image_path)
        MAX_SIZE = 20 * 1024 * 1024
        if file_size > MAX_SIZE:
            raise ValueError(
                f"图片文件过大 ({file_size / 1024 / 1024:.1f}MB)，超过 {MAX_SIZE // 1024 // 1024}MB 限制"
            )

        with open(image_path, "rb") as img_file:
            img_data = img_file.read()

        img_base64 = base64.b64encode(img_data).decode("utf-8")

        mime = "image/jpeg"
        try:
            with Image.open(BytesIO(img_data)) as img:
                if img.format:
                    mime = f"image/{img.format.lower()}"
        except (UnidentifiedImageError, OSError):
            pass

        image_url = f"data:{mime};base64,{img_base64}"

        user_prompt = prompt if prompt else DEFAULT_IMAGE_PROMPT

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    {"type": "image_url", "image_url": {"url": image_url}},
                ],
            }
        ]

        return self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
            **kwargs,
        )


# 全局视觉模型单例
_vision_client = None


def get_vision_client():
    """获取视觉模型客户端单例，延迟初始化"""
    global _vision_client
    if _vision_client is None:
        _vision_client = LLMClient()
        print(f"[llm_client] 视觉模型已连接: {_vision_client.model}")
    return _vision_client
