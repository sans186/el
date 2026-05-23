"""
AI 服务抽象基类

定义通用 AI 服务接口，所有 AI 能力（失物识别、人脸匹配、文本分析等）
均继承 BaseAIService 并实现 analyze() 方法。

扩展新的 AI 能力时：
  1. 继承 BaseAIService
  2. 实现 analyze() 方法，签名自定义（通过 **kwargs 灵活传递）
  3. 在 __init__.py 中注册导出
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional
import logging

log = logging.getLogger(__name__)


class BaseAIService(ABC):
    """
    AI 服务抽象基类。

    子类用法示例：
        class MyAnalyzer(BaseAIService):
            async def analyze(self, text: str, **kwargs) -> Dict[str, Any]:
                ...
    """

    def __init__(self, name: Optional[str] = None):
        self.name = name or self.__class__.__name__
        log.info("初始化 %s", self.name)

    @abstractmethod
    async def analyze(self, **kwargs: Any) -> Dict[str, Any]:
        """
        执行 AI 分析。

        Returns:
            Dict[str, Any]: 结构化分析结果，必须包含 "success" 布尔字段。
                            成功时额外携带业务字段；失败时包含 "error" 和 "detail"。

        Raises:
            AIServiceError: 子类可抛出具体异常，调用方统一捕获。
        """
        ...
