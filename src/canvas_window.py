# -*- coding: utf-8 -*-
"""
画布顶层窗口（CustomTkinter）：
- 本窗：撤回 / 缩放 / 选区 Segmented / 剪贴板 / 网格
- 内嵌 tk.Canvas 像素编辑（CanvasWidget）
- 剪贴板数据由 App 共享对象提供
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional, TYPE_CHECKING

import customtkinter as ctk

from canvas_widget import CanvasWidget
from constants import (
    TOOL_DESELECT,
    TOOL_LABELS,
    TOOL_MOVE_SELECTION,
    TOOL_SELECT,
)
from theme import Theme, apply_tk_chrome, get_theme

if TYPE_CHECKING:
    from PIL import Image


# 选区工具：显示名 → tool id
_SEL_LABELS = [
    TOOL_LABELS[TOOL_SELECT],
    TOOL_LABELS[TOOL_DESELECT],
    TOOL_LABELS[TOOL_MOVE_SELECTION],
]
_SEL_IDS = [TOOL_SELECT, TOOL_DESELECT, TOOL_MOVE_SELECTION]
_LABEL_TO_SEL = dict(zip(_SEL_LABELS, _SEL_IDS))
_SEL_TO_LABEL = dict(zip(_SEL_IDS, _SEL_LABELS))


class CanvasWindow(ctk.CTkToplevel):
    def __init__(
        self,
        master,
        *,
        width: int = 16,
        height: int = 16,
        image: Optional["Image.Image"] = None,
        title: str = "画布",
        path: Optional[str] = None,
        grid_visible: bool = True,
        geometry: str = "640x700",
        current_tool: str = "",
        on_focus: Optional[Callable[["CanvasWindow"], None]] = None,
        on_close: Optional[Callable[["CanvasWindow"], None]] = None,
        on_coords: Optional[Callable] = None,
        on_dirty: Optional[Callable] = None,
        on_tool: Optional[Callable[["CanvasWindow", str], None]] = None,
        on_to_clipboard: Optional[Callable[["CanvasWindow"], None]] = None,
        on_use_clipboard: Optional[Callable[["CanvasWindow"], None]] = None,
        on_cancel_preview: Optional[Callable[[], None]] = None,
        on_cancel_placement: Optional[Callable[[], None]] = None,
        **kwargs,
    ) -> None:
        super().__init__(master, **kwargs)
        self.on_focus = on_focus
        self.on_close_cb = on_close
        self.on_tool = on_tool
        self.on_to_clipboard = on_to_clipboard
        self.on_use_clipboard = on_use_clipboard
        self.on_cancel_preview = on_cancel_preview
        self.on_cancel_placement = on_cancel_placement
        self._syncing_seg = False

        self.title(title)
        self.geometry(geometry)

        # —— 撤回 / 缩放 / 网格 ——
        bar = ctk.CTkFrame(self)
        bar.pack(side="top", fill="x", padx=4, pady=4)
        ctk.CTkButton(bar, text="撤回", width=56, command=self.cmd_undo).pack(
            side="left", padx=2, pady=4
        )
        ctk.CTkButton(bar, text="放大", width=56, command=self.cmd_zoom_in).pack(
            side="left", padx=2
        )
        ctk.CTkButton(bar, text="缩小", width=56, command=self.cmd_zoom_out).pack(
            side="left", padx=2
        )
        ctk.CTkButton(bar, text="重置缩放", width=72, command=self.cmd_zoom_reset).pack(
            side="left", padx=2
        )
        self.zoom_label = ctk.CTkLabel(bar, text="×1.00")
        self.zoom_label.pack(side="left", padx=8)
        self.grid_switch = ctk.CTkSwitch(
            bar, text="显示网格", command=self._on_grid_toggle
        )
        self.grid_switch.pack(side="right", padx=8)
        if grid_visible:
            self.grid_switch.select()
        else:
            self.grid_switch.deselect()

        # —— 选区工具 ——
        sel = ctk.CTkFrame(self)
        sel.pack(side="top", fill="x", padx=4, pady=2)
        ctk.CTkLabel(sel, text="选区").pack(side="left", padx=6)
        self.sel_seg = ctk.CTkSegmentedButton(
            sel,
            values=_SEL_LABELS,
            command=self._on_sel_seg,
        )
        self.sel_seg.pack(side="left", padx=4, pady=4)
        if current_tool in _SEL_TO_LABEL:
            self._syncing_seg = True
            try:
                self.sel_seg.set(_SEL_TO_LABEL[current_tool])
            finally:
                self._syncing_seg = False

        # —— 剪贴板 ——
        clip = ctk.CTkFrame(self)
        clip.pack(side="top", fill="x", padx=4, pady=2)
        ctk.CTkLabel(clip, text="剪贴板").pack(side="left", padx=6)
        ctk.CTkButton(
            clip, text="放入剪贴板", width=88, command=self._fire_to_clipboard
        ).pack(side="left", padx=2, pady=4)
        ctk.CTkButton(
            clip, text="使用剪贴板", width=88, command=self._fire_use_clipboard
        ).pack(side="left", padx=2)
        self.cancel_preview_btn = ctk.CTkButton(
            clip,
            text="取消预览",
            width=80,
            command=self._fire_cancel_preview,
            state="disabled",
        )
        self.cancel_preview_btn.pack(side="left", padx=2)
        ctk.CTkButton(
            clip, text="取消放置", width=80, command=self._fire_cancel_placement
        ).pack(side="left", padx=2)
        self.clip_status = ctk.CTkLabel(clip, text="空")
        self.clip_status.pack(side="left", padx=8)

        # —— 像素画布（tk.Frame 宿主 + CanvasWidget）——
        self._holder = tk.Frame(self)
        self._holder.pack(fill="both", expand=True)

        self.canvas_widget = CanvasWidget(
            self._holder,
            width=width,
            height=height,
            image=image,
            on_coords=on_coords,
            on_dirty=self._on_dirty_wrap(on_dirty),
            on_view_zoom=lambda _z: self._refresh_zoom_label(),
        )
        if path:
            self.canvas_widget.file_path = path
        self.canvas_widget.tab_title = title
        self.canvas_widget.set_grid_visible(self.grid_switch.get() == 1)
        # 2026-12-15 cursor edit: 画布填满宿主以便视口平移；宿主随主题刷色
        self.canvas_widget.pack(fill="both", expand=True, padx=8, pady=8)

        self.bind("<FocusIn>", self._on_focus_in)
        self.protocol("WM_DELETE_WINDOW", self._on_user_close)
        self._refresh_title()
        self._refresh_zoom_label()
        try:
            appearance = str(ctk.get_appearance_mode())
            theme_id = "dark" if appearance.lower() == "dark" else "light"
        except Exception:
            theme_id = "light"
        self.apply_chrome(get_theme(theme_id))

    def apply_chrome(self, theme_or_dark=False) -> None:
        """非像素 tk 宿主随主题刷新底色。"""
        if isinstance(theme_or_dark, Theme):
            theme = theme_or_dark
        else:
            theme = get_theme("dark" if theme_or_dark else "light")
        apply_tk_chrome(self._holder, theme=theme)
        self.canvas_widget.apply_chrome(theme)

    def sync_tool_ui(self, tool_id: str) -> None:
        """主控台切换绘制工具时，清空本窗选区 Segmented 高亮（若非选区工具）。"""
        self._syncing_seg = True
        try:
            if tool_id in _SEL_TO_LABEL:
                self.sel_seg.set(_SEL_TO_LABEL[tool_id])
            else:
                # CTkSegmentedButton 无官方 clear；设为当前值以外时用 set 选区首项再忽略
                # 保持显示但不触发回调：仅当已是选区工具才改
                pass
        finally:
            self._syncing_seg = False

    def _on_sel_seg(self, value: str) -> None:
        if self._syncing_seg:
            return
        tool_id = _LABEL_TO_SEL.get(value)
        if tool_id:
            self._fire_tool(tool_id)

    def _fire_tool(self, tool_id: str) -> None:
        if self.on_focus:
            self.on_focus(self)
        if self.on_tool:
            self.on_tool(self, tool_id)

    def _fire_to_clipboard(self) -> None:
        if self.on_focus:
            self.on_focus(self)
        if self.on_to_clipboard:
            self.on_to_clipboard(self)

    def _fire_use_clipboard(self) -> None:
        if self.on_focus:
            self.on_focus(self)
        if self.on_use_clipboard:
            self.on_use_clipboard(self)

    def _fire_cancel_preview(self) -> None:
        if self.on_cancel_preview:
            self.on_cancel_preview()

    def _fire_cancel_placement(self) -> None:
        if self.on_cancel_placement:
            self.on_cancel_placement()

    def _on_grid_toggle(self) -> None:
        self.canvas_widget.set_grid_visible(self.grid_switch.get() == 1)

    def set_clip_status(self, text: str, *, preview_enabled: bool = False) -> None:
        self.clip_status.configure(text=text)
        self.cancel_preview_btn.configure(
            state="normal" if preview_enabled else "disabled"
        )

    def _on_dirty_wrap(self, on_dirty):
        def _inner():
            self._refresh_title()
            if on_dirty:
                on_dirty()

        return _inner

    def _on_focus_in(self, _event=None) -> None:
        if self.on_focus:
            self.on_focus(self)

    def _on_user_close(self) -> None:
        if self.on_close_cb:
            self.on_close_cb(self)
        else:
            self.destroy()

    def cmd_undo(self) -> None:
        if self.canvas_widget.undo():
            self._refresh_title()
            self._refresh_zoom_label()

    def cmd_zoom_in(self) -> None:
        self.canvas_widget.zoom_in()
        self._refresh_zoom_label()

    def cmd_zoom_out(self) -> None:
        self.canvas_widget.zoom_out()
        self._refresh_zoom_label()

    def cmd_zoom_reset(self) -> None:
        self.canvas_widget.zoom_reset()
        self._refresh_zoom_label()

    def _refresh_zoom_label(self) -> None:
        self.zoom_label.configure(text=f"×{self.canvas_widget.view_zoom:.2f}")

    def _refresh_title(self) -> None:
        cw = self.canvas_widget
        mark = "*" if cw.dirty else ""
        self.title(f"{mark}{cw.tab_title}  ({cw.image.width}×{cw.image.height})")

    def set_title_name(self, name: str) -> None:
        self.canvas_widget.tab_title = name
        self._refresh_title()
