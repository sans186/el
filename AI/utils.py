"""
AI 模块辅助工具

提供图片目录路径构建、图片文件读取、base64 编码等通用功能。
所有路径操作使用 pathlib，兼容 Windows / Linux / macOS。
"""

import base64
import logging
from io import BytesIO
from pathlib import Path
from typing import List, Tuple

from PIL import Image, UnidentifiedImageError

from .config import MAX_IMAGE_SIZE_MB, MAX_IMAGES_PER_ANALYSIS
from .exceptions import (
    ImageDirectoryNotFoundError,
    ImageLoadError,
    ImageTooLargeError,
    NoImagesFoundError,
)

log = logging.getLogger(__name__)

# 支持的图片格式及其 MIME 类型
SUPPORTED_FORMATS = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
}


def build_image_dir(uid: str | int, log_id: str | int) -> Path:
    """
    构建失物图片存放目录路径。

    目录结构: static/users/{uid}/upload/find/{log_id}/

    Args:
        uid: 用户 ID
        log_id: 失物日志 ID

    Returns:
        Path: 指向图片目录的绝对路径
    """
    return Path("static") / "users" / str(uid) / "upload" / "find" / str(log_id)


def load_images_from_dir(
    dir_path: Path,
    max_count: int = MAX_IMAGES_PER_ANALYSIS,
    max_size_mb: int = MAX_IMAGE_SIZE_MB,
) -> List[Tuple[Path, str, str]]:
    """
    从目录中读取前 N 张图片，返回 (路径, base64 字符串, MIME 类型) 列表。

    按文件名排序，仅取支持格式的文件，跳过过大或损坏的文件。

    Args:
        dir_path: 图片目录路径
        max_count: 最多读取图片数
        max_size_mb: 单张图片最大大小 (MB)

    Returns:
        List[Tuple[Path, str, str]]: 图片信息列表

    Raises:
        ImageDirectoryNotFoundError: 目录不存在
        NoImagesFoundError: 目录下无有效图片
    """
    if not dir_path.is_dir():
        raise ImageDirectoryNotFoundError(f"图片目录不存在: {dir_path}")

    max_bytes = max_size_mb * 1024 * 1024

    # 收集所有支持的图片文件，按文件名排序
    image_files: List[Path] = []
    for ext in SUPPORTED_FORMATS:
        image_files.extend(sorted(dir_path.glob(f"*{ext}")))
        image_files.extend(sorted(dir_path.glob(f"*{ext.upper()}")))

    # 去重（不同大小写可能匹配到同一文件）
    seen = set()
    unique_files: List[Path] = []
    for f in sorted(image_files, key=lambda p: p.name.lower()):
        if f not in seen:
            seen.add(f)
            unique_files.append(f)

    if not unique_files:
        raise NoImagesFoundError(
            f"目录 {dir_path} 下无有效图片文件（支持格式: {', '.join(SUPPORTED_FORMATS)}）"
        )

    results: List[Tuple[Path, str, str]] = []
    skipped: List[str] = []

    for img_path in unique_files[:max_count]:
        try:
            b64str, mime = encode_image_to_base64(img_path, max_bytes)
            results.append((img_path, b64str, mime))
            log.debug("已加载图片: %s (%d bytes)", img_path.name, img_path.stat().st_size)
        except (ImageLoadError, ImageTooLargeError) as e:
            skipped.append(f"{img_path.name}: {e}")
            log.warning("跳过图片: %s (%s)", img_path.name, e)

    if not results:
        raise NoImagesFoundError(
            f"目录 {dir_path} 下未能成功加载任何图片。跳过的文件: {skipped}"
        )

    log.info("从 %s 加载了 %d/%d 张图片", dir_path, len(results), len(unique_files))
    return results


def encode_image_to_base64(
    image_path: Path,
    max_bytes: int | None = None,
) -> Tuple[str, str]:
    """
    读取图片文件并编码为 base64 字符串。

    同时检测真实 MIME 类型（通过 PIL 读取文件头，不依赖扩展名）。

    Args:
        image_path: 图片文件路径
        max_bytes: 文件大小上限（bytes），None 表示不检查

    Returns:
        Tuple[str, str]: (base64 字符串, MIME 类型如 "image/jpeg")

    Raises:
        ImageLoadError: 文件读取或解码失败
        ImageTooLargeError: 文件超过大小限制
    """
    if not image_path.is_file():
        raise ImageLoadError(f"图片文件不存在: {image_path}")

    file_size = image_path.stat().st_size
    if max_bytes and file_size > max_bytes:
        raise ImageTooLargeError(
            f"图片 {image_path.name} 大小 {file_size / 1024 / 1024:.1f}MB "
            f"超过限制 {max_bytes / 1024 / 1024}MB"
        )

    try:
        img_data = image_path.read_bytes()
    except OSError as e:
        raise ImageLoadError(f"读取图片文件失败 {image_path}: {e}") from e

    # 通过 PIL 检测真实 MIME 类型
    mime = "image/jpeg"  # 默认回退
    try:
        with Image.open(BytesIO(img_data)) as img:
            if img.format:
                mime = f"image/{img.format.lower()}"
    except (UnidentifiedImageError, OSError):
        log.warning("PIL 无法识别图片格式: %s，回退为 image/jpeg", image_path.name)

    img_base64 = base64.b64encode(img_data).decode("utf-8")
    return img_base64, mime
