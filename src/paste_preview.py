# -*- coding: utf-8 -*-
"""粘贴结果预览窗口：显示目标画布粘贴后的合成效果（不改真实画布）。"""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional, Tuple

from PIL import Image, ImageTk

from constants import (
    CHECKER_CELL,
    CHECKER_COLOR_A,
    CHECKER_COLOR_B,
    MAX_CANVAS_SIZE,
    MAX_ZOOM,
    MIN_ZOOM,
    TARGET_VIEW_PX,
)
from selection import blit_opaque


Pixel = Tuple[int, int]


def build_paste_result(
    base: Image.Image,
    patch: Image.Image,
    anchor: Pixel,
) -> Image.Image:
    """
    生成粘贴后的合成图（仅用于预览）。
    若超出原画布，向右/下虚拟拓展（上限 MAX_CANVAS_SIZE），原图贴 (0,0)。
    """
    ax = max(0, int(anchor[0]))
    ay = max(0, int(anchor[1]))
    base = base.convert("RGBA")
    patch = patch.convert("RGBA")
    need_w = min(MAX_CANVAS_SIZE, max(base.width, ax + patch.width))
    need_h = min(MAX_CANVAS_SIZE, max(base.height, ay + patch.height))
    out = Image.new("RGBA", (need_w, need_h), (0, 0, 0, 0))
    out.paste(base, (0, 0))
    blit_opaque(out, patch, (ax, ay))
    return out


def _checker(w: int, h: int) -> Image.Image:
    img = Image.new("RGBA", (w, h))
    cell = max(1, CHECKER_CELL)
    for y in range(h):
        for x in range(w):
            c = CHECKER_COLOR_A if ((x // cell) + (y // cell)) % 2 == 0 else CHECKER_COLOR_B
            img.putpixel((x, y), c)
    return img


class PastePreviewWindow(tk.Toplevel):
    """
    弹出预览：标题「预览中」+「取消预览」按钮；
    内容为粘贴后的完整图像（NEAREST 放大显示）。
    """

    def __init__(
        self,
        master,
        result: Image.Image,
        *,
        anchor: Pixel,
        on_cancel: Optional[Callable[[], None]] = None,
        **kwargs,
    ) -> None:
        super().__init__(master, **kwargs)
        self.on_cancel = on_cancel
        self.result = result.convert("RGBA")
        w, h = self.result.size
        self.title(f"预览中 — 粘贴后 ({w}×{h}) @ ({anchor[0]}, {anchor[1]})")
        self.geometry("520x560")
        self.transient(master)

        bar = tk.Frame(self, bg="#333333")
        bar.pack(side=tk.TOP, fill=tk.X)
        tk.Label(
            bar,
            text="预览中",
            fg="#FFEE55",
            bg="#333333",
            font=("Microsoft YaHei", 12, "bold"),
        ).pack(side=tk.LEFT, padx=10, pady=6)
        tk.Button(bar, text="取消预览", command=self._do_cancel).pack(
            side=tk.LEFT, padx=4, pady=4
        )
        tk.Label(
            bar,
            text="关闭本窗可继续移动剪贴板定位",
            fg="#CCCCCC",
            bg="#333333",
        ).pack(side=tk.LEFT, padx=8)

        m = max(w, h, 1)
        zoom = max(MIN_ZOOM, min(MAX_ZOOM, TARGET_VIEW_PX // m))
        composed = Image.alpha_composite(_checker(w, h), self.result)
        display = composed.resize((w * zoom, h * zoom), Image.Resampling.NEAREST)
        self._photo = ImageTk.PhotoImage(display)

        canvas = tk.Canvas(
            self,
            width=w * zoom,
            height=h * zoom,
            highlightthickness=0,
        )
        canvas.pack(padx=8, pady=8)
        canvas.create_image(0, 0, anchor=tk.NW, image=self._photo)

        self.protocol("WM_DELETE_WINDOW", self._do_cancel)

    def _do_cancel(self) -> None:
        cb = self.on_cancel
        self.destroy()
        if cb:
            cb()
