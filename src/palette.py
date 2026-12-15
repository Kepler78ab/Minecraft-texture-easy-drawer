# -*- coding: utf-8 -*-
"""RGB 滑块、颜色预览与自定义色板（CTk 壳 + tk.Canvas 色格）。"""

from __future__ import annotations

import tkinter as tk
from typing import Callable, List, Optional, Tuple

import customtkinter as ctk

from constants import DEFAULT_COLOR, DEFAULT_PALETTE, PALETTE_COLS, PALETTE_ROWS


Color = Tuple[int, int, int, int]


class PalettePanel(ctk.CTkFrame):
    """
    调色区：
    - R/G/B CTkSlider（0～1 映射 0～255）
    - 当前色预览（tk.Canvas）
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
        self._updating = False

        ctk.CTkLabel(self, text="当前颜色").pack(anchor="w", padx=4, pady=(4, 0))

        # 预览仍用 tk.Canvas，嵌在宿主 Frame 里
        host = tk.Frame(self)
        host.pack(pady=4)
        self.preview = tk.Canvas(host, width=64, height=32, highlightthickness=1)
        self.preview.pack()
        self._preview_rect = self.preview.create_rectangle(
            2, 2, 62, 30, fill=self._to_hex(self._color), outline="#333"
        )

        self._sliders = {}
        for label, channel in (("R", 0), ("G", 1), ("B", 2)):
            row = ctk.CTkFrame(self, fg_color="transparent")
            row.pack(fill="x", pady=2, padx=4)
            ctk.CTkLabel(row, text=label, width=20).pack(side="left")
            slider = ctk.CTkSlider(
                row,
                from_=0,
                to=1,
                number_of_steps=255,
                command=lambda _v, ch=channel: self._on_slider(ch),
            )
            slider.set(self._color[channel] / 255.0)
            slider.pack(side="left", fill="x", expand=True, padx=4)
            self._sliders[channel] = slider

        self.hex_label = ctk.CTkLabel(self, text=self._to_hex(self._color))
        self.hex_label.pack(anchor="w", padx=4, pady=2)

        ctk.CTkLabel(self, text="色板（左键取用 / 右键保存）").pack(
            anchor="w", padx=4, pady=(8, 2)
        )
        self._swatches: List[Color] = list(DEFAULT_PALETTE)
        need = PALETTE_COLS * PALETTE_ROWS
        while len(self._swatches) < need:
            self._swatches.append((255, 255, 255, 255))
        self._swatches = self._swatches[:need]

        grid_host = tk.Frame(self)
        grid_host.pack(padx=4, pady=4)
        self._swatch_canvases: List[tk.Canvas] = []
        for i in range(need):
            r, c = divmod(i, PALETTE_COLS)
            cv = tk.Canvas(grid_host, width=22, height=22, highlightthickness=1)
            cv.grid(row=r, column=c, padx=1, pady=1)
            cv.create_rectangle(
                1, 1, 21, 21, fill=self._to_hex(self._swatches[i]), outline="#222"
            )
            cv.bind("<Button-1>", lambda e, idx=i: self._pick_swatch(idx))
            cv.bind("<Button-3>", lambda e, idx=i: self._store_swatch(idx))
            self._swatch_canvases.append(cv)

    def get_color(self) -> Color:
        return self._color

    def set_color(self, color: Color) -> None:
        r, g, b = int(color[0]), int(color[1]), int(color[2])
        a = int(color[3]) if len(color) > 3 else 255
        self._color = (r, g, b, a)
        self._updating = True
        try:
            self._sliders[0].set(r / 255.0)
            self._sliders[1].set(g / 255.0)
            self._sliders[2].set(b / 255.0)
        finally:
            self._updating = False
        self._update_preview()
        if self.on_color_change:
            self.on_color_change(self._color)

    def _on_slider(self, _channel: int) -> None:
        if self._updating:
            return
        self._color = (
            int(round(self._sliders[0].get() * 255)),
            int(round(self._sliders[1].get() * 255)),
            int(round(self._sliders[2].get() * 255)),
            255,
        )
        self._update_preview()
        if self.on_color_change:
            self.on_color_change(self._color)

    def _update_preview(self) -> None:
        hx = self._to_hex(self._color)
        self.preview.itemconfig(self._preview_rect, fill=hx)
        self.hex_label.configure(text=hx)

    def _pick_swatch(self, idx: int) -> None:
        self.set_color(self._swatches[idx])

    def _store_swatch(self, idx: int) -> None:
        self._swatches[idx] = self._color
        cv = self._swatch_canvases[idx]
        cv.delete("all")
        cv.create_rectangle(
            1, 1, 21, 21, fill=self._to_hex(self._color), outline="#222"
        )

    @staticmethod
    def _to_hex(color: Color) -> str:
        return f"#{color[0]:02x}{color[1]:02x}{color[2]:02x}"
