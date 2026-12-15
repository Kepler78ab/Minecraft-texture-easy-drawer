# -*- coding: utf-8 -*-
"""
单个画布顶层窗口：
- 本窗：撤回 / 视觉缩放 / 选中·取消选中·拖放 / 剪贴板按钮 / 网格
- 剪贴板数据由 App 注入的共享对象，跨窗口共用
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional, TYPE_CHECKING

from canvas_widget import CanvasWidget
from constants import (
    TOOL_DESELECT,
    TOOL_LABELS,
    TOOL_MOVE_SELECTION,
    TOOL_SELECT,
)

if TYPE_CHECKING:
    from PIL import Image


class CanvasWindow(tk.Toplevel):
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
        tool_var: Optional[tk.StringVar] = None,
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

        # 与主控台共用同一 tool_var，便于单选同步
        self.tool_var = tool_var if tool_var is not None else tk.StringVar(value="")
        self.grid_var = tk.BooleanVar(value=grid_visible)

        self.title(title)
        self.geometry(geometry)

        # —— 撤回 / 缩放 ——
        bar = tk.Frame(self, bd=1, relief=tk.RAISED)
        bar.pack(side=tk.TOP, fill=tk.X)
        tk.Button(bar, text="撤回", command=self.cmd_undo).pack(side=tk.LEFT, padx=2, pady=2)
        tk.Button(bar, text="放大", command=self.cmd_zoom_in).pack(side=tk.LEFT, padx=2)
        tk.Button(bar, text="缩小", command=self.cmd_zoom_out).pack(side=tk.LEFT, padx=2)
        tk.Button(bar, text="重置缩放", command=self.cmd_zoom_reset).pack(side=tk.LEFT, padx=2)
        self.zoom_label = tk.Label(bar, text="×1.00")
        self.zoom_label.pack(side=tk.LEFT, padx=6)
        tk.Checkbutton(
            bar,
            text="显示网格",
            variable=self.grid_var,
            command=self._on_grid_toggle,
        ).pack(side=tk.RIGHT, padx=8)

        # —— 本窗选区工具（与画布绑定）——
        sel = tk.Frame(self, bd=1, relief=tk.GROOVE)
        sel.pack(side=tk.TOP, fill=tk.X, padx=2, pady=2)
        tk.Label(sel, text="选区:").pack(side=tk.LEFT, padx=4)
        for tid in (TOOL_SELECT, TOOL_DESELECT, TOOL_MOVE_SELECTION):
            tk.Radiobutton(
                sel,
                text=TOOL_LABELS[tid],
                value=tid,
                variable=self.tool_var,
                indicatoron=False,
                padx=6,
                command=lambda t=tid: self._fire_tool(t),
            ).pack(side=tk.LEFT, padx=1, pady=2)

        # —— 本窗剪贴板操作（数据用 App 共享内存对象）——
        clip = tk.Frame(self, bd=1, relief=tk.GROOVE)
        clip.pack(side=tk.TOP, fill=tk.X, padx=2, pady=2)
        tk.Label(clip, text="剪贴板:").pack(side=tk.LEFT, padx=4)
        tk.Button(clip, text="放入剪贴板", command=self._fire_to_clipboard).pack(
            side=tk.LEFT, padx=2, pady=2
        )
        tk.Button(clip, text="使用剪贴板", command=self._fire_use_clipboard).pack(
            side=tk.LEFT, padx=2, pady=2
        )
        self.cancel_preview_btn = tk.Button(
            clip, text="取消预览", command=self._fire_cancel_preview, state=tk.DISABLED
        )
        self.cancel_preview_btn.pack(side=tk.LEFT, padx=2)
        tk.Button(clip, text="取消放置", command=self._fire_cancel_placement).pack(
            side=tk.LEFT, padx=2
        )
        self.clip_status = tk.Label(clip, text="空", fg="#555")
        self.clip_status.pack(side=tk.LEFT, padx=8)

        self._holder = tk.Frame(self)
        self._holder.pack(fill=tk.BOTH, expand=True)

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
        self.canvas_widget.set_grid_visible(self.grid_var.get())
        self.canvas_widget.pack(padx=8, pady=8)

        self.bind("<FocusIn>", self._on_focus_in)
        self.protocol("WM_DELETE_WINDOW", self._on_user_close)
        self._refresh_title()
        self._refresh_zoom_label()

    # ------------------------------------------------------------------ 回调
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
        # 仅影响本窗画布
        self.canvas_widget.set_grid_visible(self.grid_var.get())

    def set_clip_status(self, text: str, *, preview_enabled: bool = False) -> None:
        self.clip_status.config(text=text)
        self.cancel_preview_btn.config(
            state=tk.NORMAL if preview_enabled else tk.DISABLED
        )

    # ------------------------------------------------------------------ 生命周期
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
        self.zoom_label.config(text=f"×{self.canvas_widget.view_zoom:.2f}")

    def _refresh_title(self) -> None:
        cw = self.canvas_widget
        mark = "*" if cw.dirty else ""
        self.title(f"{mark}{cw.tab_title}  ({cw.image.width}×{cw.image.height})")

    def set_title_name(self, name: str) -> None:
        self.canvas_widget.tab_title = name
        self._refresh_title()
