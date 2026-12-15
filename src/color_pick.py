# -*- coding: utf-8 -*-
"""图形取色与 Hex 解析（供色板 / 主题编辑复用）。"""

from __future__ import annotations

import re
from typing import Optional, Tuple

from tkinter import colorchooser


RGB = Tuple[int, int, int]
RGBA = Tuple[int, int, int, int]

_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


def rgb_to_hex(rgb: RGB | RGBA) -> str:
    return f"#{int(rgb[0]):02x}{int(rgb[1]):02x}{int(rgb[2]):02x}"


def hex_to_rgb(text: str) -> Optional[RGB]:
    m = _HEX_RE.match((text or "").strip())
    if not m:
        return None
    h = m.group(1)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def pick_color(parent, initial: RGB | RGBA | str | None = None) -> Optional[RGB]:
    """
    弹出系统取色对话框。
    返回 (r,g,b) 或 None（取消）。
    """
    if isinstance(initial, str):
        rgb = hex_to_rgb(initial) or (0, 0, 0)
    elif initial is None:
        rgb = (0, 0, 0)
    else:
        rgb = (int(initial[0]), int(initial[1]), int(initial[2]))
    init_hex = rgb_to_hex(rgb)
    result = colorchooser.askcolor(color=init_hex, parent=parent, title="选择颜色")
    if not result or result[0] is None:
        return None
    r, g, b = result[0]
    return int(round(r)), int(round(g)), int(round(b))
