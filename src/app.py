# -*- coding: utf-8 -*-
"""
主控台：绘制工具、调色板、新建尺寸。
画布窗口自带：选区工具、剪贴板按钮、网格开关（剪贴板内存对象全局共享）。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import List, Optional, Tuple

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
from selection import SelectionClipboard
from tools import ToolController


class TextureEditorApp(tk.Tk):
    def __init__(self, app_config: Optional[dict] = None) -> None:
        super().__init__()
        self.app_config = app_config or {}
        self.title(f"{APP_TITLE} — 主控台")
        self.geometry(str(self.app_config.get("console_geometry", "420x640")))
        self.minsize(360, 480)
        self._default_grid = bool(self.app_config.get("default_grid", True))
        self._canvas_geometry = str(self.app_config.get("canvas_geometry", "640x700"))

        self.clipboard = SelectionClipboard()
        self._placement_mode = False
        # 锁定预览：冻结位置，停止跟随鼠标，直到「取消预览」恢复移动
        self._placement_locked = False
        self._locked_cw = None
        self._locked_anchor: Optional[Tuple[int, int]] = None
        self._preview_win: Optional[PastePreviewWindow] = None
        self._win_counter = 0
        self._windows: List[CanvasWindow] = []
        self.active_window: Optional[CanvasWindow] = None
        self.tool_var = tk.StringVar(value=TOOL_BRUSH)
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

        self.new_canvas_window(16, 16)
        self.bind("<Escape>", lambda e: self._on_escape())

    # ================================================================== UI
    def _build_menu(self) -> None:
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

        self.config(menu=menubar)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_toolbar(self) -> None:
        bar = tk.Frame(self, bd=1, relief=tk.RAISED)
        bar.pack(side=tk.TOP, fill=tk.X)

        tk.Label(bar, text="绘制工具（全局）").pack(anchor=tk.W, padx=4)
        # 选区工具已放到各画布窗口
        tools_order = [TOOL_BRUSH, TOOL_ERASER, TOOL_PICKER, TOOL_BUCKET]
        for tid in tools_order:
            tk.Radiobutton(
                bar,
                text=TOOL_LABELS[tid],
                value=tid,
                variable=self.tool_var,
                indicatoron=False,
                padx=4,
                command=self._on_tool_changed,
            ).pack(fill=tk.X, padx=4, pady=1)

        ttk.Separator(self, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=4)

        size_bar = tk.Frame(self)
        size_bar.pack(fill=tk.X, padx=4)
        tk.Label(size_bar, text="新建尺寸").pack(anchor=tk.W)
        row = tk.Frame(size_bar)
        row.pack(fill=tk.X)
        for s in PRESET_SIZES:
            tk.Button(
                row, text=f"{s}×{s}", command=lambda n=s: self.new_canvas_window(n, n)
            ).pack(side=tk.LEFT, padx=1, pady=2)
        tk.Button(size_bar, text="自由尺寸…", command=self.cmd_new_custom).pack(
            fill=tk.X, pady=2
        )

    def _build_body(self) -> None:
        body = tk.Frame(self, padx=6, pady=4)
        body.pack(fill=tk.BOTH, expand=True)

        self.palette = PalettePanel(body)
        self.palette.pack(anchor=tk.N, fill=tk.X)

        tip = tk.Label(
            body,
            text="选区 / 剪贴板 / 网格：请在各画布窗口操作\n（剪贴板数据全局共享）",
            justify=tk.LEFT,
            fg="#444",
        )
        tip.pack(anchor=tk.W, pady=8)

        self.clip_status = tk.Label(body, text="共享剪贴板: 空", anchor=tk.W, fg="#555")
        self.clip_status.pack(fill=tk.X, pady=2)

        tk.Button(body, text="清空活动画布", command=self.cmd_clear).pack(
            fill=tk.X, pady=4
        )

    def _build_statusbar(self) -> None:
        self.status = tk.Label(self, text="就绪", anchor=tk.W, bd=1, relief=tk.SUNKEN)
        self.status.pack(side=tk.BOTTOM, fill=tk.X)

    def _bind_shortcuts(self) -> None:
        self.bind("<Control-n>", lambda e: self.cmd_new())
        self.bind("<Control-o>", lambda e: self.cmd_open())
        self.bind("<Control-s>", lambda e: self.cmd_save())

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
            tool_var=self.tool_var,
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
        # 错开位置方便并排对比
        ox = 40 + (self._window_offset % 8) * 28
        oy = 40 + (self._window_offset % 8) * 28
        self._window_offset += 1
        win.geometry(f"+{ox + 430}+{oy}")

        self.tools.bind_canvas(
            win.canvas_widget,
            on_motion_extra=self._on_canvas_motion_placement,
            on_right_press=self._on_canvas_right_menu,
        )
        self._windows.append(win)
        self._set_active(win)
        self._on_tool_changed()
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
        if not self._windows:
            self.new_canvas_window(16, 16)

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
        self.status.config(text=text)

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
        self.clip_status.config(text=f"共享剪贴板: {text}")
        preview_on = self._placement_locked
        for win in self._windows:
            win.set_clip_status(text, preview_enabled=preview_on)

    def _on_tool_changed(self) -> None:
        self.tools.set_tool(self.tool_var.get())
        if self._placement_mode:
            self.cmd_cancel_placement()

    def _on_window_tool(self, win: CanvasWindow, tool_id: str) -> None:
        """画布窗口上的选区工具：切到该窗并设置全局工具。"""
        self._set_active(win)
        self.tool_var.set(tool_id)
        self._on_tool_changed()

    # ================================================================== 剪贴板放置
    def _on_canvas_motion_placement(self, cw, event) -> None:
        if not self._placement_mode or not self.clipboard.has_content:
            return
        # 锁定预览时不再跟随鼠标
        if self._placement_locked:
            return
        patch = self.clipboard.get_image()
        if patch is None:
            return
        ax, ay = cw.event_to_pixel_unclamped(event)
        # outline=True：每个非透明像素套边框
        cw.set_drag_preview(patch, (ax, ay), outline=True)
        cw.notify_coords(cw.event_to_pixel(event, clamp=True))

    def _on_canvas_right_menu(self, cw, event) -> None:
        """右键弹出：预览 / 粘贴 / 取消。"""
        if not self._placement_mode:
            return
        if not self.clipboard.has_content:
            messagebox.showinfo("剪贴板", "剪贴板为空。", parent=self)
            return

        if self._placement_locked:
            # 预览中右键仍可粘贴/取消预览/取消放置
            anchor = self._locked_anchor or cw.event_to_pixel_unclamped(event)
            target_cw = self._locked_cw or cw
        else:
            anchor = cw.event_to_pixel_unclamped(event)
            target_cw = cw
            # 先把预览钉在当前鼠标位置，菜单点选时位置不变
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
        """
        弹出预览窗口：显示目标画布在当前位置粘贴后的合成结果。
        预览期间暂停跟随移动；取消预览后恢复。
        """
        if not self.clipboard.has_content:
            return
        patch = self.clipboard.get_image()
        if patch is None:
            return
        # 先关掉旧预览窗
        self._destroy_preview_win(silent=True)

        result = build_paste_result(cw.image, patch, anchor)
        self._placement_locked = True
        self._locked_cw = cw
        self._locked_anchor = anchor
        # 源画布上钉住幽灵位置，方便对照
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
                # 避免关闭时再次回调 cmd_cancel_preview 造成重入
                win.on_cancel = None
                if win.winfo_exists():
                    win.destroy()
            except tk.TclError:
                pass

    def cmd_cancel_preview(self) -> None:
        """取消预览：关闭预览窗，恢复剪贴板跟随移动。"""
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
        need = self.clipboard.needed_size(anchor)
        assert need is not None
        need_w, need_h = need
        # 负锚点：需要先扩展没有意义（向右下扩展），钳到 0
        ax = max(0, anchor[0])
        ay = max(0, anchor[1])
        if anchor[0] < 0 or anchor[1] < 0:
            # 左/上越界：无法向左上拓展，裁切放置
            ax, ay = max(0, anchor[0]), max(0, anchor[1])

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
                # 撤回刚才的 push：弹出刚压入的当前帧等于还原前，再丢掉——简化为再 paste 裁切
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
        # 同步窗口标题
        for win in self._windows:
            if win.canvas_widget is cw:
                win._refresh_title()
                break
        self._update_status(f"已放置剪贴板于 ({ax}, {ay})")
        # 放置后保持剪贴板内容，退出放置模式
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
        """从指定画布窗口（或活动窗）选区写入共享剪贴板。"""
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
        """进入使用共享剪贴板模式（可从任意画布窗口发起）。"""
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
