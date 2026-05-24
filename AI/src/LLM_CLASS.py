import os
import base64
from io import BytesIO

from dotenv import load_dotenv
from openai import OpenAI
from PIL import Image, UnidentifiedImageError

load_dotenv()

def call_log(f):
    def wrapper(*args, **kwargs):
        print(f"llm调用了 {f.__name__} 函数,参数: {kwargs}")
        return f(*args, **kwargs)
    return wrapper

class LLM:
    chat = [{"role": "system", "content": "你是一个AI助手，遵守命令，严禁捏造事实"}]
    tools = []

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

    def __init__(self, model, api_key, url):
        self.model = model
        self.api_key = api_key
        self.url = url
        self.client = OpenAI(api_key=api_key, base_url=url)
        self.available_functions = {}

    def func_call_resp(self, **kwargs):
        params = {
            "model": self.model,
            "messages": self.chat,
            "temperature": 0.5,
            "max_tokens": 300,
            "tools": self.tools,
            "tool_choice": "auto"
        }
        params.update(kwargs)
        return self.client.chat.completions.create(**params)

    def resp(self, **kwargs):
        params = {
            "model": self.model,
            "messages": self.chat,
            "temperature": 0.5,
            "max_tokens": 300
        }
        params.update(kwargs)
        return self.client.chat.completions.create(**params)

    def image_resp(self, image_path, prompt=None, **kwargs):
        """发送图片到视觉模型进行识别分析

        Args:
            image_path: 图片文件路径
            prompt: 自定义提示词，为 None 时使用默认的失物招领分析提示词
            **kwargs: 其他 API 参数（temperature, max_tokens, timeout 等）

        Returns:
            openai.types.chat.chat_completion.ChatCompletion
        """
        # 1. 校验文件存在性
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"图片文件不存在: {image_path}")

        # 2. 校验文件大小（限制 20MB，常见 API 的上限）
        file_size = os.path.getsize(image_path)
        MAX_SIZE = 20 * 1024 * 1024
        if file_size > MAX_SIZE:
            raise ValueError(
                f"图片文件过大 ({file_size / 1024 / 1024:.1f}MB)，"
                f"超过 {MAX_SIZE // 1024 // 1024}MB 限制"
            )

        # 3. 读取文件到内存，同时用于 base64 编码和格式检测（避免二次 I/O）
        with open(image_path, "rb") as img_file:
            img_data = img_file.read()

        img_base64 = base64.b64encode(img_data).decode("utf-8")

        # 4. 使用 BytesIO 从已读数据中获取图片格式（MIME 类型）
        mime = "image/jpeg"
        try:
            with Image.open(BytesIO(img_data)) as img:
                if img.format:
                    mime = f"image/{img.format.lower()}"
        except (UnidentifiedImageError, OSError):
            pass

        image_url = f"data:{mime};base64,{img_base64}"

        # 5. 确定最终提示词
        user_prompt = prompt if prompt else self.DEFAULT_IMAGE_PROMPT

        # 6. 构造 OpenAI 兼容的消息
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    {"type": "image_url", "image_url": {"url": image_url}},
                ],
            }
        ]

        # 7. 提取已知参数，剩余 kwargs 透传给 API
        timeout = kwargs.pop("timeout", 60)
        params = {
            "model": self.model,
            "messages": messages,
            "temperature": kwargs.pop("temperature", 0.2),
            "max_tokens": kwargs.pop("max_tokens", 1000),
            "timeout": timeout,
        }
        params.update(kwargs)  # 剩余参数（如 top_p 等）透传给 API
        return self.client.chat.completions.create(**params)
def get_glm():
    return LLM(
        model="glm-4.6v",
        api_key=os.environ.get("GLM_API_KEY"),
        url="https://open.bigmodel.cn/api/paas/v4/"
    )

current_llm=get_glm()