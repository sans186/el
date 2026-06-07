"""LLM 视觉模型客户端 —— 支持 OpenAI 兼容的多模态 API"""
import base64
import json
import os
import time
from io import BytesIO

import httpx
from dotenv import load_dotenv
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

# 图片预处理配置
MAX_IMAGE_DIMENSION = 2048   # 最大边长（超过等比缩小）
JPEG_QUALITY = 85             # JPEG 压缩质量


class _FakeMessage:
    """模拟 OpenAI SDK 的 message 对象"""
    def __init__(self, content):
        self.content = content


class _FakeChoice:
    """模拟 OpenAI SDK 的 choice 对象"""
    def __init__(self, content):
        self.message = _FakeMessage(content)


class _FakeResponse:
    """模拟 OpenAI SDK 的 ChatCompletion 响应对象"""
    def __init__(self, content):
        self.choices = [_FakeChoice(content)]


class LLMClient:
    """多模态 LLM 客户端 —— 使用 httpx 直连 GLM API，避免 OpenAI SDK 版本兼容问题"""

    def __init__(self, model=None, api_key=None, base_url=None):
        self.model = model or os.environ.get("GLM_MODEL", "glm-4v-flash")
        self.api_key = api_key or os.environ.get("GLM_API_KEY")
        self.base_url = base_url or os.environ.get("GLM_BASE_URL", "https://open.bigmodel.cn/api/paas/v4/")
        if not self.api_key:
            raise ValueError("GLM_API_KEY 未设置，请在 .env 文件中配置")

    @staticmethod
    def _preprocess_image(img_data, max_dimension=MAX_IMAGE_DIMENSION, quality=JPEG_QUALITY):
        """预处理图片：过大时等比缩小，转换为 JPEG 以减小体积"""
        try:
            img = Image.open(BytesIO(img_data))
            original_format = img.format
            w, h = img.size
            if w <= max_dimension and h <= max_dimension:
                # 尺寸合适，仅统一转为 JPEG
                if original_format and original_format.upper() in ('JPEG', 'JPG'):
                    return img_data, 'image/jpeg'
                buf = BytesIO()
                if img.mode in ('RGBA', 'P'):
                    img = img.convert('RGB')
                img.save(buf, format='JPEG', quality=quality)
                return buf.getvalue(), 'image/jpeg'

            # 等比缩小
            ratio = min(max_dimension / w, max_dimension / h)
            new_w, new_h = int(w * ratio), int(h * ratio)
            img = img.resize((new_w, new_h), Image.LANCZOS)
            if img.mode in ('RGBA', 'P'):
                img = img.convert('RGB')
            buf = BytesIO()
            img.save(buf, format='JPEG', quality=quality)
            return buf.getvalue(), 'image/jpeg'
        except (UnidentifiedImageError, OSError):
            return img_data, 'image/jpeg'

    def image_resp(self, image_path, prompt=None, temperature=0.2, max_tokens=1024,
                   timeout=60, system_prompt=None, max_retries=2, **kwargs):
        """发送图片到视觉模型进行识别分析（使用 httpx 直连，避免 OpenAI SDK v2 兼容问题）

        Args:
            image_path: 图片文件路径
            prompt: 自定义提示词，默认使用失物招领分析提示词
            temperature: 生成温度
            max_tokens: 最大输出 token 数（默认 1024，GLM-4V-Flash 上限为 1024）
            timeout: 请求超时秒数
            system_prompt: 系统级提示词
            max_retries: 最大重试次数
            **kwargs: 保留兼容，当前不使用（避免发送 GLM 不识别的参数）

        Returns:
            _FakeResponse: 模拟 OpenAI ChatCompletion 对象，可通过 .choices[0].message.content 获取文本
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

        # 图片预处理：缩小大图、统一JPEG格式
        img_data, mime = self._preprocess_image(img_data)

        img_base64 = base64.b64encode(img_data).decode("utf-8")
        image_url = f"data:{mime};base64,{img_base64}"

        user_prompt = prompt if prompt else DEFAULT_IMAGE_PROMPT

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({
            "role": "user",
            "content": [
                {"type": "text", "text": user_prompt},
                {"type": "image_url", "image_url": {"url": image_url}},
            ],
        })

        # 仅发送 GLM API 识别的参数（temperature, max_tokens），
        # 避免透传 **kwargs 中可能存在的 GLM 不认识的字段
        # GLM-4V-Flash 限制：max_tokens ≤ 1024
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        url = self.base_url.rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        # 调试日志（不打印 base64 图片内容）
        _dbg_payload = {
            "model": payload["model"],
            "messages": [
                {"role": m["role"], "content": [
                    {**c, "image_url": {"url": c["image_url"]["url"][:80] + "..."}}
                    if c.get("type") == "image_url" else c
                    for c in m["content"]
                ]} if isinstance(m.get("content"), list) else m
                for m in payload["messages"]
            ],
            "temperature": payload["temperature"],
            "max_tokens": payload["max_tokens"],
        }
        print(f"[llm_client] 请求 GLM API: {json.dumps(_dbg_payload, ensure_ascii=False)[:800]}")

        last_error = None
        for attempt in range(max_retries + 1):
            try:
                resp = httpx.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=httpx.Timeout(timeout),
                )

                # 检查 HTTP 状态码
                if resp.status_code >= 400:
                    try:
                        err_detail = resp.json()
                    except Exception:
                        err_detail = resp.text[:500]
                    error_msg = f"Error code: {resp.status_code} - {err_detail}"
                    raise RuntimeError(error_msg)

                try:
                    data = resp.json()
                except Exception:
                    raise RuntimeError(f"GLM 返回非 JSON 响应 (HTTP {resp.status_code}): {resp.text[:500]}")

                content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                if not content:
                    raise RuntimeError(f"GLM 返回空内容，完整响应: {json.dumps(data, ensure_ascii=False)[:500]}")

                return _FakeResponse(content)

            except (httpx.RequestError, httpx.HTTPStatusError) as e:
                # 网络层错误（超时、连接失败等）：可重试
                last_error = e
                if attempt < max_retries:
                    wait = (attempt + 1) * 1.5
                    print(f"[llm_client] 网络请求失败，{wait:.1f}s 后重试 ({attempt + 1}/{max_retries}): {e}")
                    time.sleep(wait)
            except RuntimeError as e:
                # 业务层错误（非 2xx、空响应、非 JSON）：不重试，直接抛出
                raise

        # 所有重试耗尽
        raise RuntimeError(f"GLM API 请求失败（已重试 {max_retries} 次）: {last_error}")


# 全局视觉模型单例
_vision_client = None


def get_vision_client():
    """获取视觉模型客户端单例，延迟初始化"""
    global _vision_client
    if _vision_client is None:
        _vision_client = LLMClient()
        print(f"[llm_client] 视觉模型已连接: {_vision_client.model}")
    return _vision_client
