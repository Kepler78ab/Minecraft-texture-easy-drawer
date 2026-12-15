# -*- coding: utf-8 -*-
"""RGB 滑块、颜色预览与自定义色板。"""

from __future__ import annotations

import tkinter as tk
from typing import Callable, List, Optional, Tuple

from constants import DEFAULT_COLOR, DEFAULT_PALETTE, PALETTE_COLS, PALETTE_ROWS


Color = Tuple[int, int, int, int]


class PalettePanel(tk.Frame):
    """
    左侧/右侧调色区：
    - R/G/B Scale
    - 当前色预览
    - 自定义色板：左键取用，右键写入当前色
    """

    def __init__(
        self,
        master,
        *,
        on_color_change: Optional[Callable[[Color], None]] = None,
        **kwargs,
    ) -> None:
        super().__init__(master, **kwargs)
        self.on_color_change = on_color_change
        self._color: Color = DEFAULT_COLOR
        self._updating = False  # 防止滑块回调循环

        self.r_var = tk.IntVar(value=self._color[0])
        self.g_var = tk.IntVar(value=self._color[1])
        self.b_var = tk.IntVar(value=self._color[2])

        tk.Label(self, text="当前颜色").pack(anchor=tk.W)
        self.preview = tk.Canvas(self, width=64, height=32, highlightthickness=1)
        self.preview.pack(pady=4)
        self._preview_rect = self.preview.create_rectangle(
            2, 2, 62, 30, fill=self._to_hex(self._color), outline="#333"
        )

        for label, var in (("R", self.r_var), ("G", self.g_var), ("B", self.b_var)):
            row = tk.Frame(self)
            row.pack(fill=tk.X, pady=1)
            tk.Label(row, text=label, width=2).pack(side=tk.LEFT)
            scale = tk.Scale(
                row,
                from_=0,
                to=255,
                orient=tk.HORIZONTAL,
                variable=var,
                length=140,
                command=lambda _v: self._on_slider(),
            )
            scale.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.hex_label = tk.Label(self, text=self._to_hex(self._color))
        self.hex_label.pack(anchor=tk.W, pady=2)

        tk.Label(self, text="色板（左键取用 / 右键保存）").pack(anchor=tk.W, pady=(8, 2))
        self._swatches: List[Color] = list(DEFAULT_PALETTE)
        # 不足则补白
        need = PALETTE_COLS * PALETTE_ROWS
        while len(self._swatches) < need:
            self._swatches.append((255, 255, 255, 255))
        self._swatches = self._swatches[:need]

        grid = tk.Frame(self)
        grid.pack()
        self._swatch_canvases: List[tk.Canvas] = []
        for i in range(need):
            r, c = divmod(i, PALETTE_COLS)
            cv = tk.Canvas(grid, width=22, height=22, highlightthickness=1)
            cv.grid(row=r, column=c, padx=1, pady=1)
            cv.create_rectangle(1, 1, 21, 21, fill=self._to_hex(self._swatches[i]), outline="#222")
            cv.bind("<Button-1>", lambda e, idx=i: self._pick_swatch(idx))
            cv.bind("<Button-3>", lambda e, idx=i: self._store_swatch(idx))
            self._swatch_canvases.append(cv)

    # ------------------------------------------------------------------ API
    def get_color(self) -> Color:
        return self._color

    def set_color(self, color: Color) -> None:
        """外部（取色工具）设置颜色，同步滑块。"""
        r, g, b = int(color[0]), int(color[1]), int(color[2])
        a = int(color[3]) if len(color) > 3 else 255
        self._color = (r, g, b, a)
        self._updating = True
        try:
            self.r_var.set(r)
            self.g_var.set(g)
            self.b_var.set(b)
        finally:
            self._updating = False
        self._update_preview()
        if self.on_color_change:
            self.on_color_change(self._color)

    # ------------------------------------------------------------------ 内部
    def _on_slider(self) -> None:
        if self._updating:
            return
        self._color = (
            int(self.r_var.get()),
            int(self.g_var.get()),
            int(self.b_var.get()),
            255,
        )
        self._update_preview()
        if self.on_color_change:
            self.on_color_change(self._color)

    def _update_preview(self) -> None:
        hx = self._to_hex(self._color)
        self.preview.itemconfig(self._preview_rect, fill=hx)
        self.hex_label.config(text=hx)

    def _pick_swatch(self, idx: int) -> None:
        self.set_color(self._swatches[idx])

    def _store_swatch(self, idx: int) -> None:
        self._swatches[idx] = self._color
        cv = self._swatch_canvases[idx]
        cv.delete("all")
        cv.create_rectangle(1, 1, 21, 21, fill=self._to_hex(self._color), outline="#222")

    @staticmethod
    def _to_hex(color: Color) -> str:
        return f"#{color[0]:02x}{color[1]:02x}{color[2]:02x}"
