# -*- coding: utf-8 -*-
"""RGB 滑块、图形取色、Hex、自定义色板（可持久化）。"""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Dict, List, Optional, Tuple

import customtkinter as ctk

from color_pick import hex_to_rgb, pick_color, rgb_to_hex
from constants import DEFAULT_COLOR, DEFAULT_PALETTE, PALETTE_COLS, PALETTE_ROWS
from pd_config import load_palette, save_palette
from theme import Theme, apply_tk_chrome


Color = Tuple[int, int, int, int]


class PalettePanel(ctk.CTkFrame):
    """
    调色区：
    - 取色对话框 + R/G/B 滑块 + 可编辑 Hex
    - 自定义色板：左键取用，右键写入并自动落盘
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
        self._theme: Optional[Theme] = None

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=4, pady=(4, 0))
        ctk.CTkLabel(head, text="当前颜色").pack(side="left")
        ctk.CTkButton(head, text="取色…", width=64, command=self.cmd_pick_color).pack(
            side="right", padx=2
        )

        self._preview_host = tk.Frame(self)
        self._preview_host.pack(pady=4)
        self.preview = tk.Canvas(
            self._preview_host, width=64, height=32, highlightthickness=1, cursor="hand2"
        )
        self.preview.pack()
        self._preview_rect = self.preview.create_rectangle(
            2, 2, 62, 30, fill=rgb_to_hex(self._color), outline="#333"
        )
        self.preview.bind("<Button-1>", lambda _e: self.cmd_pick_color())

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

        hex_row = ctk.CTkFrame(self, fg_color="transparent")
        hex_row.pack(fill="x", padx=4, pady=2)
        ctk.CTkLabel(hex_row, text="Hex", width=36).pack(side="left")
        self.hex_entry = ctk.CTkEntry(hex_row, width=100)
        self.hex_entry.insert(0, rgb_to_hex(self._color))
        self.hex_entry.pack(side="left", padx=4)
        self.hex_entry.bind("<Return>", self._on_hex_commit)
        self.hex_entry.bind("<FocusOut>", self._on_hex_commit)

        ctk.CTkLabel(self, text="色板（左键取用 / 右键写入并保存）").pack(
            anchor="w", padx=4, pady=(8, 2)
        )
        self._swatches: List[Color] = self._load_swatches()
        need = PALETTE_COLS * PALETTE_ROWS
        while len(self._swatches) < need:
            self._swatches.append((255, 255, 255, 255))
        self._swatches = self._swatches[:need]

        self._grid_host = tk.Frame(self)
        self._grid_host.pack(padx=4, pady=4)
        self._swatch_canvases: List[tk.Canvas] = []
        for i in range(need):
            r, c = divmod(i, PALETTE_COLS)
            cv = tk.Canvas(self._grid_host, width=22, height=22, highlightthickness=1)
            cv.grid(row=r, column=c, padx=1, pady=1)
            cv.create_rectangle(
                1, 1, 21, 21, fill=rgb_to_hex(self._swatches[i]), outline="#222"
            )
            cv.bind("<Button-1>", lambda e, idx=i: self._pick_swatch(idx))
            cv.bind("<Button-3>", lambda e, idx=i: self._store_swatch(idx))
            self._swatch_canvases.append(cv)

        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.pack(fill="x", padx=4, pady=(2, 6))
        ctk.CTkButton(
            actions, text="保存调色盘", width=88, command=self.cmd_save_palette
        ).pack(side="left", padx=2)
        ctk.CTkButton(
            actions, text="恢复默认", width=80, command=self.cmd_reset_palette
        ).pack(side="left", padx=2)

    def _load_swatches(self) -> List[Color]:
        data = load_palette()
        if not data:
            return list(DEFAULT_PALETTE)
        raw = data.get("swatches") or []
        out: List[Color] = []
        for item in raw:
            if isinstance(item, str):
                rgb = hex_to_rgb(item)
                if rgb:
                    out.append((rgb[0], rgb[1], rgb[2], 255))
            elif isinstance(item, (list, tuple)) and len(item) >= 3:
                out.append(
                    (int(item[0]), int(item[1]), int(item[2]), 255)
                )
        return out if out else list(DEFAULT_PALETTE)

    def _palette_payload(self) -> Dict:
        return {
            "version": 1,
            "cols": PALETTE_COLS,
            "rows": PALETTE_ROWS,
            "swatches": [rgb_to_hex(c) for c in self._swatches],
        }

    def cmd_save_palette(self) -> bool:
        return save_palette(self._palette_payload())

    def cmd_reset_palette(self) -> None:
        from tkinter import messagebox

        if not messagebox.askyesno(
            "恢复默认色板",
            "将覆盖当前色板并写入 palette.json，确定？",
            parent=self.winfo_toplevel(),
        ):
            return
        self._swatches = list(DEFAULT_PALETTE)
        need = PALETTE_COLS * PALETTE_ROWS
        while len(self._swatches) < need:
            self._swatches.append((255, 255, 255, 255))
        self._swatches = self._swatches[:need]
        self._refresh_swatch_canvases()
        self.cmd_save_palette()

    def _refresh_swatch_canvases(self) -> None:
        for i, cv in enumerate(self._swatch_canvases):
            cv.delete("all")
            cv.create_rectangle(
                1, 1, 21, 21, fill=rgb_to_hex(self._swatches[i]), outline="#222"
            )

    def apply_chrome(self, theme: Theme | bool = False) -> None:
        """预览/色板 tk 宿主随主题刷底。"""
        if isinstance(theme, bool):
            from theme import BUILTIN_THEMES

            t = BUILTIN_THEMES["dark" if theme else "light"]
        else:
            t = theme
        self._theme = t
        apply_tk_chrome(self._preview_host, self._grid_host, theme=t)
        apply_tk_chrome(self.preview, *self._swatch_canvases, theme=t)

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
            self.hex_entry.delete(0, "end")
            self.hex_entry.insert(0, rgb_to_hex(self._color))
        finally:
            self._updating = False
        self._update_preview()
        if self.on_color_change:
            self.on_color_change(self._color)

    def cmd_pick_color(self) -> None:
        rgb = pick_color(self.winfo_toplevel(), self._color)
        if rgb is None:
            return
        self.set_color((rgb[0], rgb[1], rgb[2], 255))

    def _on_slider(self, _channel: int) -> None:
        if self._updating:
            return
        self._color = (
            int(round(self._sliders[0].get() * 255)),
            int(round(self._sliders[1].get() * 255)),
            int(round(self._sliders[2].get() * 255)),
            255,
        )
        self._updating = True
        try:
            self.hex_entry.delete(0, "end")
            self.hex_entry.insert(0, rgb_to_hex(self._color))
        finally:
            self._updating = False
        self._update_preview()
        if self.on_color_change:
            self.on_color_change(self._color)

    def _on_hex_commit(self, _event=None) -> None:
        if self._updating:
            return
        rgb = hex_to_rgb(self.hex_entry.get())
        if rgb is None:
            self._updating = True
            try:
                self.hex_entry.delete(0, "end")
                self.hex_entry.insert(0, rgb_to_hex(self._color))
            finally:
                self._updating = False
            return
        self.set_color((rgb[0], rgb[1], rgb[2], 255))

    def _update_preview(self) -> None:
        hx = rgb_to_hex(self._color)
        self.preview.itemconfig(self._preview_rect, fill=hx)

    def _pick_swatch(self, idx: int) -> None:
        self.set_color(self._swatches[idx])

    def _store_swatch(self, idx: int) -> None:
        self._swatches[idx] = self._color
        cv = self._swatch_canvases[idx]
        cv.delete("all")
        cv.create_rectangle(
            1, 1, 21, 21, fill=rgb_to_hex(self._color), outline="#222"
        )
        # 2026-12-15 cursor edit: 右键写入色格后自动持久化（方案_03）
        self.cmd_save_palette()
