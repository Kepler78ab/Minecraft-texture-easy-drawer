# -*- coding: utf-8 -*-
"""
主控台（CustomTkinter）：绘制工具、调色板、新建尺寸、主题下拉。
菜单栏 / 右键菜单仍用 tk.Menu。
画布窗口自带选区与剪贴板按钮；剪贴板内存对象全局共享。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
from typing import List, Optional, Tuple

import customtkinter as ctk

from canvas_window import CanvasWindow
from constants import (
    APP_TITLE,
    MAX_CANVAS_SIZE,
    MIN_CANVAS_SIZE,
    PRESET_SIZES,
    TOOL_BRUSH,
    TOOL_BUCKET,
    TOOL_ERASER,
    TOOL_LABELS,
    TOOL_PICKER,
)
from image_io import (
    import_onto_canvas,
    open_png,
    save_png,
    suggest_tab_name,
)
from palette import PalettePanel
from paste_preview import PastePreviewWindow, build_paste_result
from pd_config import save_config_value
from selection import SelectionClipboard
from theme import (
    SaveThemeDialog,
    Theme,
    apply_theme_appearance,
    delete_custom_theme,
    get_theme,
    init_appearance,
    list_themes,
    theme_by_name,
    theme_display_names,
)
from tools import ToolController


_DRAW_IDS = [TOOL_BRUSH, TOOL_ERASER, TOOL_PICKER, TOOL_BUCKET]
_DRAW_LABELS = [TOOL_LABELS[t] for t in _DRAW_IDS]
_LABEL_TO_DRAW = dict(zip(_DRAW_LABELS, _DRAW_IDS))
_DRAW_TO_LABEL = dict(zip(_DRAW_IDS, _DRAW_LABELS))


class TextureEditorApp(ctk.CTk):
    def __init__(self, app_config: Optional[dict] = None) -> None:
        self.app_config = app_config or {}
        # 2026-12-15 cursor edit: active_theme 替代 dark_mode；启动不自动开画布
        theme_id = str(self.app_config.get("active_theme") or "light")
        if "active_theme" not in self.app_config and self.app_config.get("dark_mode"):
            theme_id = "dark"
        self._theme: Theme = get_theme(theme_id)
        init_appearance(self._theme)
        super().__init__()

        self.title(f"{APP_TITLE} — 主控台")
        self.geometry(str(self.app_config.get("console_geometry", "420x640")))
        self.minsize(360, 480)
        self._default_grid = bool(self.app_config.get("default_grid", True))
        self._canvas_geometry = str(self.app_config.get("canvas_geometry", "640x700"))
        self._current_tool = TOOL_BRUSH
        self._syncing_draw_seg = False
        self._syncing_theme = False

        self.clipboard = SelectionClipboard()
        self._placement_mode = False
        self._placement_locked = False
        self._locked_cw = None
        self._locked_anchor: Optional[Tuple[int, int]] = None
        self._preview_win: Optional[PastePreviewWindow] = None
        self._win_counter = 0
        self._windows: List[CanvasWindow] = []
        self.active_window: Optional[CanvasWindow] = None
        self._window_offset = 0

        self._build_menu()
        self._build_toolbar()
        self._build_body()
        self._build_statusbar()
        self._bind_shortcuts()

        self.tools = ToolController(
            get_color=lambda: self.palette.get_color(),
            set_color=lambda c: self.palette.set_color(c),
            is_placement_mode=lambda: self._placement_mode,
        )

        self.bind("<Escape>", lambda e: self._on_escape())
        self.apply_theme(self._theme, persist=False)
        self._update_status("就绪 — 无活动画布，请新建或打开 PNG")

    # ================================================================== UI
    def _build_menu(self) -> None:
        # 按方案保留 tk.Menu
        menubar = tk.Menu(self)

        file_m = tk.Menu(menubar, tearoff=0)
        file_m.add_command(label="新建画布…", command=self.cmd_new, accelerator="Ctrl+N")
        file_m.add_command(label="打开 PNG…", command=self.cmd_open, accelerator="Ctrl+O")
        file_m.add_command(label="导入到活动画布…", command=self.cmd_import)
        file_m.add_separator()
        file_m.add_command(label="保存活动画布", command=self.cmd_save, accelerator="Ctrl+S")
        file_m.add_command(label="另存为…", command=self.cmd_save_as)
        file_m.add_separator()
        file_m.add_command(label="退出", command=self._on_close)
        menubar.add_cascade(label="文件", menu=file_m)

        edit_m = tk.Menu(menubar, tearoff=0)
        edit_m.add_command(label="一键清空活动画布", command=self.cmd_clear)
        edit_m.add_separator()
        edit_m.add_command(label="取消预览", command=self.cmd_cancel_preview)
        edit_m.add_command(label="取消放置", command=self.cmd_cancel_placement)
        menubar.add_cascade(label="编辑", menu=edit_m)

        view_m = tk.Menu(menubar, tearoff=0)
        self._theme_menu = tk.Menu(view_m, tearoff=0)
        view_m.add_cascade(label="主题", menu=self._theme_menu)
        view_m.add_command(label="另存为自定义主题…", command=self.cmd_save_theme_as)
        view_m.add_command(label="删除当前自定义主题", command=self.cmd_delete_theme)
        menubar.add_cascade(label="视图", menu=view_m)
        self._rebuild_theme_menu()

        self.configure(menu=menubar)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_toolbar(self) -> None:
        bar = ctk.CTkFrame(self)
        bar.pack(side="top", fill="x", padx=6, pady=6)

        ctk.CTkLabel(bar, text="绘制工具（全局）").pack(anchor="w", padx=4, pady=(4, 2))
        self.draw_seg = ctk.CTkSegmentedButton(
            bar,
            values=_DRAW_LABELS,
            command=self._on_draw_seg,
        )
        self.draw_seg.set(_DRAW_TO_LABEL[TOOL_BRUSH])
        self.draw_seg.pack(fill="x", padx=4, pady=4)

        size_bar = ctk.CTkFrame(self)
        size_bar.pack(fill="x", padx=6, pady=4)
        ctk.CTkLabel(size_bar, text="新建尺寸").pack(anchor="w", padx=4)
        row = ctk.CTkFrame(size_bar, fg_color="transparent")
        row.pack(fill="x", padx=4, pady=2)
        for s in PRESET_SIZES:
            ctk.CTkButton(
                row,
                text=f"{s}×{s}",
                width=56,
                command=lambda n=s: self.new_canvas_window(n, n),
            ).pack(side="left", padx=2)
        ctk.CTkButton(
            size_bar, text="自由尺寸…", command=self.cmd_new_custom
        ).pack(fill="x", padx=4, pady=4)

        theme_row = ctk.CTkFrame(size_bar, fg_color="transparent")
        theme_row.pack(fill="x", padx=4, pady=6)
        ctk.CTkLabel(theme_row, text="主题").pack(side="left")
        self.theme_option = ctk.CTkOptionMenu(
            theme_row,
            values=theme_display_names(),
            command=self._on_theme_option,
        )
        self.theme_option.set(self._theme.name)
        self.theme_option.pack(side="left", padx=8, fill="x", expand=True)

    def _build_body(self) -> None:
        body = ctk.CTkFrame(self)
        body.pack(fill="both", expand=True, padx=6, pady=4)

        self.palette = PalettePanel(body)
        self.palette.pack(anchor="n", fill="x", padx=4, pady=4)

        self.tip_label = ctk.CTkLabel(
            body,
            text="选区 / 剪贴板 / 网格：请在各画布窗口操作\n（剪贴板数据全局共享）",
            justify="left",
            anchor="w",
        )
        self.tip_label.pack(anchor="w", padx=4, pady=8)

        self.clip_status = ctk.CTkLabel(
            body, text="共享剪贴板: 空", anchor="w"
        )
        self.clip_status.pack(fill="x", padx=4, pady=2)

        ctk.CTkButton(body, text="清空活动画布", command=self.cmd_clear).pack(
            fill="x", padx=4, pady=8
        )

    def _build_statusbar(self) -> None:
        self.status = ctk.CTkLabel(self, text="就绪", anchor="w")
        self.status.pack(side="bottom", fill="x", padx=6, pady=4)

    def _bind_shortcuts(self) -> None:
        self.bind("<Control-n>", lambda e: self.cmd_new())
        self.bind("<Control-o>", lambda e: self.cmd_open())
        self.bind("<Control-s>", lambda e: self.cmd_save())

    # ================================================================== 工具
    def _on_draw_seg(self, value: str) -> None:
        if self._syncing_draw_seg:
            return
        tool_id = _LABEL_TO_DRAW.get(value)
        if tool_id:
            self._set_tool(tool_id)

    def _set_tool(self, tool_id: str) -> None:
        self._current_tool = tool_id
        self.tools.set_tool(tool_id)
        if tool_id in _DRAW_TO_LABEL:
            self._syncing_draw_seg = True
            try:
                self.draw_seg.set(_DRAW_TO_LABEL[tool_id])
            finally:
                self._syncing_draw_seg = False
        for win in self._windows:
            win.sync_tool_ui(tool_id)
        if self._placement_mode:
            self.cmd_cancel_placement()

    def _on_window_tool(self, win: CanvasWindow, tool_id: str) -> None:
        self._set_active(win)
        self._set_tool(tool_id)

    # ================================================================== 窗口
    def new_canvas_window(
        self,
        width: int,
        height: int,
        *,
        image=None,
        title: Optional[str] = None,
        path: Optional[str] = None,
    ) -> CanvasWindow:
        self._win_counter += 1
        name = title or f"画布 {self._win_counter} ({width}×{height})"
        win = CanvasWindow(
            self,
            width=width,
            height=height,
            image=image,
            title=name,
            path=path,
            grid_visible=self._default_grid,
            geometry=self._canvas_geometry,
            current_tool=self._current_tool,
            on_focus=self._set_active,
            on_close=self._close_window,
            on_coords=self._update_coords,
            on_dirty=lambda: None,
            on_tool=self._on_window_tool,
            on_to_clipboard=self.cmd_to_clipboard,
            on_use_clipboard=self.cmd_use_clipboard,
            on_cancel_preview=self.cmd_cancel_preview,
            on_cancel_placement=self.cmd_cancel_placement,
        )
        ox = 40 + (self._window_offset % 8) * 28
        oy = 40 + (self._window_offset % 8) * 28
        self._window_offset += 1
        win.geometry(f"+{ox + 430}+{oy}")

        self.tools.bind_canvas(
            win.canvas_widget,
            on_motion_extra=self._on_canvas_motion_placement,
            on_right_press=self._on_canvas_right_menu,
        )
        win.apply_chrome(self._theme)
        self._windows.append(win)
        self._set_active(win)
        self._set_tool(self._current_tool)
        self._update_clip_status()
        return win

    def _set_active(self, win: CanvasWindow) -> None:
        self.active_window = win
        cw = win.canvas_widget
        self._update_status(
            f"活动: {cw.tab_title}  {cw.image.width}×{cw.image.height}"
        )

    def _close_window(self, win: CanvasWindow) -> None:
        cw = win.canvas_widget
        if cw.dirty:
            if not messagebox.askyesno(
                "关闭",
                "该画布有未保存更改，确定关闭？",
                parent=win,
            ):
                return
        if win in self._windows:
            self._windows.remove(win)
        if self.active_window is win:
            self.active_window = self._windows[0] if self._windows else None
        win.destroy()
        if self.active_window is None:
            self._update_status("就绪 — 无活动画布，请新建或打开 PNG")
        else:
            self._set_active(self.active_window)

    def current_canvas(self):
        if self.active_window is None:
            return None
        return self.active_window.canvas_widget

    def _update_coords(self, pixel: Optional[Tuple[int, int]]) -> None:
        cw = self.current_canvas()
        base = ""
        if cw:
            base = f"{cw.tab_title}  {cw.image.width}×{cw.image.height}  "
        if self._placement_locked:
            extra = "  [预览中：查看弹出窗口，取消预览后可继续移动]"
        elif self._placement_mode:
            extra = "  [使用剪贴板：移动中，右键→预览/粘贴/取消]"
        else:
            extra = ""
        if pixel is None:
            self._update_status(base + "像素坐标: —" + extra)
        else:
            self._update_status(base + f"像素坐标: ({pixel[0]}, {pixel[1]})" + extra)

    def _update_status(self, text: str) -> None:
        self.status.configure(text=text)

    def _update_clip_status(self) -> None:
        if not self.clipboard.has_content:
            text = "空"
        else:
            w, h = self.clipboard.size
            if self._placement_locked:
                mode = "预览中"
            elif self._placement_mode:
                mode = "移动中"
            else:
                mode = "就绪"
            text = f"{w}×{h}  ({mode})"
        self.clip_status.configure(text=f"共享剪贴板: {text}")
        preview_on = self._placement_locked
        for win in self._windows:
            win.set_clip_status(text, preview_enabled=preview_on)

    # ================================================================== 剪贴板
    def _on_canvas_motion_placement(self, cw, event) -> None:
        if not self._placement_mode or not self.clipboard.has_content:
            return
        if self._placement_locked:
            return
        patch = self.clipboard.get_image()
        if patch is None:
            return
        ax, ay = cw.event_to_pixel_unclamped(event)
        cw.set_drag_preview(patch, (ax, ay), outline=True)
        cw.notify_coords(cw.event_to_pixel(event, clamp=True))

    def _on_canvas_right_menu(self, cw, event) -> None:
        """右键仍用 tk.Menu。"""
        if not self._placement_mode:
            return
        if not self.clipboard.has_content:
            messagebox.showinfo("剪贴板", "剪贴板为空。", parent=self)
            return

        if self._placement_locked:
            anchor = self._locked_anchor or cw.event_to_pixel_unclamped(event)
            target_cw = self._locked_cw or cw
        else:
            anchor = cw.event_to_pixel_unclamped(event)
            target_cw = cw
            patch = self.clipboard.get_image()
            if patch is not None:
                cw.set_drag_preview(patch, anchor, outline=True)

        menu = tk.Menu(self, tearoff=0)
        menu.add_command(
            label="预览",
            command=lambda: self._open_paste_preview(target_cw, anchor),
        )
        menu.add_command(
            label="粘贴",
            command=lambda: self._place_clipboard(target_cw, anchor),
        )
        menu.add_separator()
        if self._placement_locked:
            menu.add_command(label="取消预览", command=self.cmd_cancel_preview)
        menu.add_command(label="取消", command=self.cmd_cancel_placement)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _open_paste_preview(self, cw, anchor: Tuple[int, int]) -> None:
        if not self.clipboard.has_content:
            return
        patch = self.clipboard.get_image()
        if patch is None:
            return
        self._destroy_preview_win(silent=True)

        result = build_paste_result(cw.image, patch, anchor)
        self._placement_locked = True
        self._locked_cw = cw
        self._locked_anchor = anchor
        for win in self._windows:
            if win.canvas_widget is cw:
                win.canvas_widget.set_drag_preview(patch, anchor, outline=True)
            else:
                win.canvas_widget.set_drag_preview(None, None)

        self._preview_win = PastePreviewWindow(
            self,
            result,
            anchor=anchor,
            on_cancel=self.cmd_cancel_preview,
        )
        self._update_clip_status()
        self._update_status(
            f"预览中 @ ({anchor[0]}, {anchor[1]}) — 查看弹出窗口；取消预览后可继续移动"
        )

    def _destroy_preview_win(self, *, silent: bool = False) -> None:
        win = self._preview_win
        self._preview_win = None
        if win is not None:
            try:
                win.on_cancel = None
                if win.winfo_exists():
                    win.destroy()
            except tk.TclError:
                pass

    def cmd_cancel_preview(self) -> None:
        if not self._placement_locked and self._preview_win is None:
            return
        self._destroy_preview_win(silent=True)
        self._placement_locked = False
        self._locked_cw = None
        self._locked_anchor = None
        self._update_clip_status()
        self._update_status("已取消预览，可继续移动剪贴板")

    def _on_escape(self) -> None:
        if self._placement_locked or self._preview_win is not None:
            self.cmd_cancel_preview()
        else:
            self.cmd_cancel_placement()

    def _place_clipboard(self, cw, anchor: Tuple[int, int]) -> None:
        patch = self.clipboard.get_image()
        if patch is None:
            return
        ax = max(0, anchor[0])
        ay = max(0, anchor[1])

        overflows = (
            ax + patch.width > cw.image.width or ay + patch.height > cw.image.height
        )
        expand = False
        if overflows:
            ans = messagebox.askyesnocancel(
                "超出画布",
                "粘贴部分超过画布，是否拓展画布？\n"
                "是 = 向右/下拓展；否 = 忽略超出部分；取消 = 不放置",
                parent=self,
            )
            if ans is None:
                return
            expand = bool(ans)

        cw.push_undo()
        if expand:
            new_w = max(cw.image.width, ax + patch.width)
            new_h = max(cw.image.height, ay + patch.height)
            if new_w > MAX_CANVAS_SIZE or new_h > MAX_CANVAS_SIZE:
                messagebox.showerror(
                    "拓展失败",
                    f"需要 {new_w}×{new_h}，超过上限 {MAX_CANVAS_SIZE}。",
                    parent=self,
                )
                cw.undo_stack.pop()
                return
            if not cw.expand_canvas(new_w, new_h):
                messagebox.showerror("拓展失败", "无法拓展画布。", parent=self)
                cw.undo_stack.pop()
                return

        self.clipboard.paste_onto(cw.image, (ax, ay), only_opaque=True)
        cw.mark_dirty()
        cw.set_drag_preview(None, None)
        cw.refresh()
        for win in self._windows:
            if win.canvas_widget is cw:
                win._refresh_title()
                break
        self._update_status(f"已放置剪贴板于 ({ax}, {ay})")
        self._destroy_preview_win(silent=True)
        self._placement_mode = False
        self._placement_locked = False
        self._locked_cw = None
        self._locked_anchor = None
        self._update_clip_status()
        self._clear_all_previews()

    def _clear_all_previews(self) -> None:
        for win in self._windows:
            win.canvas_widget.set_drag_preview(None, None)

    # ================================================================== 命令
    def cmd_new(self) -> None:
        self.new_canvas_window(16, 16)

    def cmd_new_custom(self) -> None:
        w = simpledialog.askinteger(
            "自由画布",
            f"宽度 ({MIN_CANVAS_SIZE}–{MAX_CANVAS_SIZE})",
            parent=self,
            minvalue=MIN_CANVAS_SIZE,
            maxvalue=MAX_CANVAS_SIZE,
            initialvalue=16,
        )
        if w is None:
            return
        h = simpledialog.askinteger(
            "自由画布",
            f"高度 ({MIN_CANVAS_SIZE}–{MAX_CANVAS_SIZE})",
            parent=self,
            minvalue=MIN_CANVAS_SIZE,
            maxvalue=MAX_CANVAS_SIZE,
            initialvalue=w,
        )
        if h is None:
            return
        self.new_canvas_window(w, h)

    def cmd_open(self) -> None:
        path = filedialog.askopenfilename(
            title="打开 PNG",
            filetypes=[("PNG 图片", "*.png"), ("所有文件", "*.*")],
            parent=self,
        )
        if not path:
            return
        try:
            img = open_png(path)
        except Exception as exc:
            messagebox.showerror("打开失败", str(exc), parent=self)
            return
        win = self.new_canvas_window(
            img.width, img.height, image=img, title=suggest_tab_name(path), path=path
        )
        win.canvas_widget.dirty = False
        win._refresh_title()

    def cmd_import(self) -> None:
        cw = self.current_canvas()
        if cw is None:
            messagebox.showinfo("提示", "请先打开或新建画布。", parent=self)
            return
        path = filedialog.askopenfilename(
            title="导入到活动画布",
            filetypes=[("PNG 图片", "*.png"), ("所有文件", "*.*")],
            parent=self,
        )
        if not path:
            return
        try:
            img = import_onto_canvas(path, cw.size)
        except Exception as exc:
            messagebox.showerror("导入失败", str(exc), parent=self)
            return
        if not messagebox.askyesno(
            "确认导入",
            "导入将覆盖当前画布内容（NEAREST 缩放到画布尺寸）。继续？",
            parent=self,
        ):
            return
        cw.set_image(img, mark_dirty=True, push_undo=True)
        if self.active_window:
            self.active_window._refresh_title()

    def cmd_save(self) -> None:
        cw = self.current_canvas()
        if cw is None:
            return
        if cw.file_path:
            try:
                save_png(cw.image, cw.file_path)
                cw.dirty = False
                if self.active_window:
                    self.active_window._refresh_title()
                self._update_status(f"已保存: {cw.file_path}")
            except Exception as exc:
                messagebox.showerror("保存失败", str(exc), parent=self)
        else:
            self.cmd_save_as()

    def cmd_save_as(self) -> None:
        cw = self.current_canvas()
        if cw is None:
            return
        path = filedialog.asksaveasfilename(
            title="另存为 PNG",
            defaultextension=".png",
            filetypes=[("PNG 图片", "*.png")],
            parent=self,
        )
        if not path:
            return
        try:
            save_png(cw.image, path)
            cw.file_path = path
            cw.tab_title = suggest_tab_name(path)
            cw.dirty = False
            if self.active_window:
                self.active_window._refresh_title()
            self._update_status(f"已保存: {path}")
        except Exception as exc:
            messagebox.showerror("保存失败", str(exc), parent=self)

    def cmd_clear(self) -> None:
        cw = self.current_canvas()
        if cw is None:
            return
        if not messagebox.askyesno("一键清空", "确定清空活动画布全部像素？", parent=self):
            return
        cw.clear_canvas()
        if self.active_window:
            self.active_window._refresh_title()

    def cmd_to_clipboard(self, win: Optional[CanvasWindow] = None) -> None:
        if win is not None:
            self._set_active(win)
            cw = win.canvas_widget
            parent = win
        else:
            cw = self.current_canvas()
            parent = self
        if cw is None:
            return
        if not cw.selection:
            messagebox.showinfo(
                "放入剪贴板",
                "请先在本窗口用「选中」工具选择像素。",
                parent=parent,
            )
            return
        if self.clipboard.copy_from(cw.image, cw.selection):
            w, h = self.clipboard.size
            self._update_status(f"已放入共享剪贴板 {w}×{h}（{len(cw.selection)} 像素）")
            self._update_clip_status()

    def cmd_use_clipboard(self, win: Optional[CanvasWindow] = None) -> None:
        if win is not None:
            self._set_active(win)
            parent = win
        else:
            parent = self
        if not self.clipboard.has_content:
            messagebox.showinfo(
                "使用剪贴板",
                "共享剪贴板为空，请先在某窗口「放入剪贴板」。",
                parent=parent,
            )
            return
        self._destroy_preview_win(silent=True)
        self._placement_mode = True
        self._placement_locked = False
        self._locked_cw = None
        self._locked_anchor = None
        self._update_clip_status()
        self._update_status("使用共享剪贴板：在目标画布移动，右键→预览窗口/粘贴/取消")

    def cmd_cancel_placement(self) -> None:
        if not self._placement_mode and not self._placement_locked:
            return
        self._destroy_preview_win(silent=True)
        self._placement_mode = False
        self._placement_locked = False
        self._locked_cw = None
        self._locked_anchor = None
        self._clear_all_previews()
        self._update_clip_status()
        self._update_status("已取消放置")

    def _rebuild_theme_menu(self) -> None:
        self._theme_menu.delete(0, "end")
        for t in list_themes():
            self._theme_menu.add_command(
                label=t.name,
                command=lambda tid=t.id: self.apply_theme(get_theme(tid)),
            )

    def _refresh_theme_option(self) -> None:
        names = theme_display_names()
        self.theme_option.configure(values=names)
        self._syncing_theme = True
        try:
            self.theme_option.set(self._theme.name)
        finally:
            self._syncing_theme = False
        self._rebuild_theme_menu()

    def _on_theme_option(self, name: str) -> None:
        if self._syncing_theme:
            return
        t = theme_by_name(name)
        if t:
            self.apply_theme(t)

    def apply_theme(self, theme: Theme, *, persist: bool = True) -> None:
        # 2026-12-15 cursor edit: 主题下拉 + chrome（方案_03）
        self._theme = theme
        apply_theme_appearance(theme)
        if hasattr(self, "palette"):
            self.palette.apply_chrome(theme)
        for win in getattr(self, "_windows", []):
            try:
                win.apply_chrome(theme)
            except Exception:
                pass
        if hasattr(self, "theme_option"):
            self._refresh_theme_option()
        if persist:
            save_config_value("active_theme", theme.id)
            self.app_config["active_theme"] = theme.id
            self._update_status(f"已切换主题：{theme.name}")

    def cmd_save_theme_as(self) -> None:
        def _on_saved(theme: Theme) -> None:
            self.apply_theme(theme)
            self._update_status(f"已保存主题：{theme.name}")

        SaveThemeDialog(self, self._theme, on_saved=_on_saved)

    def cmd_delete_theme(self) -> None:
        if self._theme.builtin:
            messagebox.showinfo("删除主题", "内置主题不可删除。", parent=self)
            return
        if not messagebox.askyesno(
            "删除主题",
            f"确定删除自定义主题「{self._theme.name}」？",
            parent=self,
        ):
            return
        tid = self._theme.id
        if delete_custom_theme(tid):
            self.apply_theme(get_theme("light"))
            self._update_status(f"已删除主题，已回退到浅色")
        else:
            messagebox.showwarning("删除主题", "删除失败。", parent=self)

    def _on_close(self) -> None:
        dirty = [w for w in self._windows if w.canvas_widget.dirty]
        if dirty:
            if not messagebox.askyesno(
                "退出",
                f"有 {len(dirty)} 个画布未保存，确定退出？",
                parent=self,
            ):
                return
        for win in list(self._windows):
            win.destroy()
        self._windows.clear()
        self.destroy()


def run_app(app_config: Optional[dict] = None) -> None:
    app = TextureEditorApp(app_config)
    app.mainloop()
