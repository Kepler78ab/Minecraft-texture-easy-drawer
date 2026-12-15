# -*- coding: utf-8 -*-
"""PNG 新建 / 打开 / 导入 / 保存。"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Tuple

from PIL import Image

from constants import MAX_CANVAS_SIZE, MIN_CANVAS_SIZE


def create_blank(width: int, height: int) -> Image.Image:
    """创建空白透明 RGBA 画布。"""
    w = _clamp_size(width)
    h = _clamp_size(height)
    return Image.new("RGBA", (w, h), (0, 0, 0, 0))


def open_png(path: str | Path) -> Image.Image:
    """
    打开 PNG，按文件自身尺寸返回 RGBA。
    超出 MAX_CANVAS_SIZE 时抛 ValueError。
    """
    path = Path(path)
    img = Image.open(path).convert("RGBA")
    w, h = img.size
    if w < MIN_CANVAS_SIZE or h < MIN_CANVAS_SIZE:
        raise ValueError(f"图像尺寸过小: {w}x{h}")
    if w > MAX_CANVAS_SIZE or h > MAX_CANVAS_SIZE:
        raise ValueError(
            f"图像尺寸 {w}x{h} 超过上限 {MAX_CANVAS_SIZE}x{MAX_CANVAS_SIZE}"
        )
    return img


def import_onto_canvas(path: str | Path, canvas_size: Tuple[int, int]) -> Image.Image:
    """
    导入 PNG 并最近邻缩放到当前画布尺寸（硬像素，不模糊）。
    """
    path = Path(path)
    img = Image.open(path).convert("RGBA")
    tw, th = canvas_size
    # NEAREST 保证 MC 风格硬边缘
    return img.resize((tw, th), Image.Resampling.NEAREST)


def save_png(image: Image.Image, path: str | Path) -> None:
    """保存为 PNG，保留 alpha。"""
    path = Path(path)
    image.convert("RGBA").save(path, format="PNG")


def suggest_tab_name(path: Optional[str | Path], fallback: str = "未命名") -> str:
    """从路径取文件名作为 Tab 标题。"""
    if path is None:
        return fallback
    return Path(path).name


def _clamp_size(n: int) -> int:
    return max(MIN_CANVAS_SIZE, min(MAX_CANVAS_SIZE, int(n)))
