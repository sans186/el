"""
AI 模块公共配置

所有配置项从环境变量读取，无硬编码值。
可通过 .env 文件或系统环境变量设置。
"""

import os
import logging
from dotenv import load_dotenv

load_dotenv()

# ============================================================
# LLM 服务商配置
# ============================================================
# 模型名（如 glm-4.6v, gpt-4o, claude-3-opus 等）
LLM_MODEL: str = os.environ.get("LLM_MODEL", "glm-4.6v")

# API 密钥 —— 按服务商选择对应的环境变量
LLM_API_KEY: str = (
    os.environ.get("GLM_API_KEY")
    or os.environ.get("OPENAI_API_KEY")
    or os.environ.get("DEEPSEEK_API_KEY")
    or ""
)

# API 端点（OpenAI 兼容格式）
LLM_BASE_URL: str = os.environ.get(
    "LLM_BASE_URL",
    "https://open.bigmodel.cn/api/paas/v4/",
)

# ============================================================
# 视觉分析参数
# ============================================================
# 单张图片最大尺寸 (MB)
MAX_IMAGE_SIZE_MB: int = int(os.environ.get("MAX_IMAGE_SIZE_MB", "20"))

# 每次分析最多读取图片数
MAX_IMAGES_PER_ANALYSIS: int = int(os.environ.get("MAX_IMAGES_PER_ANALYSIS", "3"))

# LLM 调用超时 (秒)
LLM_TIMEOUT: int = int(os.environ.get("LLM_TIMEOUT", "60"))

# LLM 返回最大 token 数
LLM_MAX_TOKENS: int = int(os.environ.get("LLM_MAX_TOKENS", "1000"))

# ============================================================
# 日志
# ============================================================
LOG_LEVEL: str = os.environ.get("AI_LOG_LEVEL", "INFO")

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL.upper(), logging.INFO),
    format="[%(asctime)s] %(name)s %(levelname)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
