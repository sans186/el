"""
AI 模块自定义异常

所有异常继承自 AIServiceError，便于上层统一捕获。
设计为可扩展：新增子类异常只需继承 AIServiceError 即可。
"""


class AIServiceError(Exception):
    """AI 服务基础异常，所有自定义异常均继承此类。"""


class ConfigurationError(AIServiceError):
    """AI 配置无效（如缺少 API Key、模型名错误等）。"""


# ---- 图片相关异常 ----

class ImageError(AIServiceError):
    """图片处理相关异常的基类。"""


class ImageDirectoryNotFoundError(ImageError):
    """图片目录不存在。"""


class NoImagesFoundError(ImageError):
    """目录下无有效图片文件。"""


class ImageLoadError(ImageError):
    """图片读取或解码失败（如文件损坏、格式不支持等）。"""


class ImageTooLargeError(ImageError):
    """图片文件超过大小限制。"""


# ---- LLM 调用相关异常 ----

class AICallError(AIServiceError):
    """LLM 调用失败（网络错误、API 返回错误等）。"""


class AIResponseParseError(AICallError):
    """LLM 返回结果无法解析为预期格式。"""
