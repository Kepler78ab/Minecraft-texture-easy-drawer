# -*- coding: utf-8 -*-
"""单画布控件：RGBA 缓冲、最近邻视觉放大、网格、选区高亮、撤回。"""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional, Set, Tuple

from PIL import Image, ImageDraw, ImageTk

from constants import (
    CHECKER_CELL,
    CHECKER_COLOR_A,
    CHECKER_COLOR_B,
    CLIPBOARD_PIXEL_OUTLINE,
    MAX_CANVAS_SIZE,
    MAX_VIEW_ZOOM,
    MAX_ZOOM,
    MIN_VIEW_ZOOM,
    MIN_ZOOM,
    SELECTION_OVERLAY,
    TARGET_VIEW_PX,
    UNDO_MAX_DEPTH,
    VIEW_ZOOM_STEP,
)
from image_io import create_blank
from selection import SelectionState
from undo import UndoStack


Pixel = Tuple[int, int]


class CanvasWidget(tk.Frame):
    """
    封装一张可编辑贴图。
    真实像素存在 self.image；显示层用 NEAREST * pixel_size 放大（仅视觉）。
    """

    def __init__(
        self,
        master,
        width: int = 16,
        height: int = 16,
        *,
        image: Optional[Image.Image] = None,
        on_coords: Optional[Callable[[Optional[Pixel]], None]] = None,
        on_dirty: Optional[Callable[[], None]] = None,
        on_view_zoom: Optional[Callable[[float], None]] = None,
        **kwargs,
    ) -> None:
        super().__init__(master, **kwargs)
        self.on_coords = on_coords
        self.on_dirty = on_dirty
        self.on_view_zoom = on_view_zoom

        if image is not None:
            self.image = image.convert("RGBA")
        else:
            self.image = create_blank(width, height)

        self.selection = SelectionState()
        self.undo_stack = UndoStack(UNDO_MAX_DEPTH)
        self.show_grid = True
        self.dirty = False
        self.file_path: Optional[str] = None
        self.tab_title = "未命名"

        # base_zoom：按画布尺寸自动；view_zoom：用户视觉倍率（不改像素）
        self.base_zoom = self._calc_base_zoom(self.image.width, self.image.height)
        self.view_zoom = 1.0
        self._photo: Optional[ImageTk.PhotoImage] = None
        self._drag_preview: Optional[Image.Image] = None
        self._drag_preview_pos: Optional[Pixel] = None
        # 剪贴板预览：每个非透明像素描边；锁定预览时显示「预览中」横幅
        self._preview_outline = True
        self._preview_banner = False
        # 笔画级撤回：一次按下拖拽只 push 一次
        self._stroke_pushed = False
        # 2026-12-15 cursor edit: 手动画布偏移代替 scan 滚动，避免 refresh 把视口打回原点
        self._chrome_dark = False
        self._view_ox = 0.0
        self._view_oy = 0.0
        self._pan_grab_ox = 0.0
        self._pan_grab_oy = 0.0

        self.canvas = tk.Canvas(
            self,
            highlightthickness=1,
            highlightbackground="#888",
            cursor="crosshair",
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self._image_id: Optional[int] = None

        self.refresh()

    # ------------------------------------------------------------------ 尺寸 / 缩放
    @staticmethod
    def _calc_base_zoom(w: int, h: int) -> int:
        m = max(w, h, 1)
        return max(MIN_ZOOM, min(MAX_ZOOM, TARGET_VIEW_PX // m))

    @property
    def pixel_size(self) -> int:
        """显示层每个逻辑像素占多少屏幕像素。"""
        return max(1, int(round(self.base_zoom * self.view_zoom)))

    @property
    def zoom(self) -> int:
        """兼容旧代码：等同 pixel_size。"""
        return self.pixel_size

    @property
    def size(self) -> Tuple[int, int]:
        return self.image.size

    def set_view_zoom(self, factor: float) -> None:
        self.view_zoom = max(MIN_VIEW_ZOOM, min(MAX_VIEW_ZOOM, float(factor)))
        self.refresh()
        if self.on_view_zoom:
            self.on_view_zoom(self.view_zoom)

    def zoom_in(self) -> None:
        self.set_view_zoom(self.view_zoom * VIEW_ZOOM_STEP)

    def zoom_out(self) -> None:
        self.set_view_zoom(self.view_zoom / VIEW_ZOOM_STEP)

    def zoom_reset(self) -> None:
        self.set_view_zoom(1.0)

    def zoom_at(self, event_x: int, event_y: int, *, zoom_in: bool) -> None:
        """
        以视口坐标 (event_x, event_y) 为锚点缩放：
        缩放前后该点下的贴图内容尽量仍停在指针下（保留平移偏移）。
        """
        old_ps = self.pixel_size
        if old_ps <= 0:
            return
        # 指针下相对贴图 NW 的显示坐标（不用 canvas scroll，避免 refresh 重置）
        content_x = float(event_x) - self._view_ox
        content_y = float(event_y) - self._view_oy
        factor = self.view_zoom * (VIEW_ZOOM_STEP if zoom_in else (1.0 / VIEW_ZOOM_STEP))
        new_zoom = max(MIN_VIEW_ZOOM, min(MAX_VIEW_ZOOM, factor))
        if abs(new_zoom - self.view_zoom) < 1e-12:
            return
        self.view_zoom = new_zoom
        new_ps = self.pixel_size
        scale = new_ps / float(old_ps)
        self._view_ox = float(event_x) - content_x * scale
        self._view_oy = float(event_y) - content_y * scale
        self.refresh()
        if self.on_view_zoom:
            self.on_view_zoom(self.view_zoom)

    def pan_grab(self) -> None:
        """右键拖平移开始：记下当前偏移。"""
        self._pan_grab_ox = self._view_ox
        self._pan_grab_oy = self._view_oy

    def pan_drag(self, dx: int, dy: int) -> None:
        """相对 pan_grab 时的指针位移更新贴图偏移。"""
        self._view_ox = self._pan_grab_ox + float(dx)
        self._view_oy = self._pan_grab_oy + float(dy)
        self._sync_view_items()

    def _sync_view_items(self) -> None:
        """只移动已有 Canvas 项，不重绘像素（平移用）。"""
        if self._image_id is not None:
            self.canvas.coords(self._image_id, self._view_ox, self._view_oy)

    def apply_chrome(self, theme_or_dark=False) -> None:
        """刷 Frame / Canvas 宿主底色（像素内容区仍由棋盘格绘制）。"""
        from theme import BUILTIN_THEMES, Theme, apply_tk_chrome

        if isinstance(theme_or_dark, Theme):
            theme = theme_or_dark
        else:
            theme = BUILTIN_THEMES["dark" if theme_or_dark else "light"]
        self._chrome_dark = theme.appearance == "Dark"
        apply_tk_chrome(self, self.canvas, theme=theme)

    def begin_stroke(self) -> None:
        """一次笔画/操作开始前调用：只 push 一次。"""
        if not self._stroke_pushed:
            self.undo_stack.push(self.image)
            self._stroke_pushed = True

    def end_stroke(self) -> None:
        self._stroke_pushed = False

    def push_undo(self) -> None:
        """立即压入当前帧（用于清空、导入、放置等整步操作）。"""
        self.undo_stack.push(self.image)

    def undo(self) -> bool:
        prev = self.undo_stack.pop()
        if prev is None:
            return False
        self.image = prev
        self.selection.clear()
        self._drag_preview = None
        self._drag_preview_pos = None
        self.mark_dirty()
        self.refresh()
        return True

    def set_image(self, image: Image.Image, *, mark_dirty: bool = True, push_undo: bool = True) -> None:
        if push_undo:
            self.push_undo()
        self.image = image.convert("RGBA")
        self.base_zoom = self._calc_base_zoom(*self.image.size)
        self.selection.clear()
        self._drag_preview = None
        self._drag_preview_pos = None
        if mark_dirty:
            self.mark_dirty()
        self.refresh()

    def clear_canvas(self) -> None:
        """一键清空：全部透明 + 清空选区。"""
        self.push_undo()
        self.image = create_blank(self.image.width, self.image.height)
        self.selection.clear()
        self._drag_preview = None
        self._drag_preview_pos = None
        self.mark_dirty()
        self.refresh()

    def expand_canvas(self, new_w: int, new_h: int) -> bool:
        """
        向右/下拓展画布，原图贴在 (0,0)，新区域透明。
        超过 MAX_CANVAS_SIZE 返回 False。
        """
        new_w = min(MAX_CANVAS_SIZE, max(self.image.width, int(new_w)))
        new_h = min(MAX_CANVAS_SIZE, max(self.image.height, int(new_h)))
        if new_w == self.image.width and new_h == self.image.height:
            return True
        if new_w > MAX_CANVAS_SIZE or new_h > MAX_CANVAS_SIZE:
            return False
        expanded = create_blank(new_w, new_h)
        expanded.paste(self.image, (0, 0))
        self.image = expanded
        self.base_zoom = self._calc_base_zoom(new_w, new_h)
        self.mark_dirty()
        self.refresh()
        return True

    def mark_dirty(self) -> None:
        self.dirty = True
        if self.on_dirty:
            self.on_dirty()

    # ------------------------------------------------------------------ 坐标
    def event_to_pixel(self, event, *, clamp: bool = False) -> Optional[Pixel]:
        """
        视口坐标 → 逻辑像素（计入平移偏移）。
        clamp=True 时越界钳到边缘（剪贴板预览跟随时用）。
        """
        ps = self.pixel_size
        x = int((event.x - self._view_ox) // ps)
        y = int((event.y - self._view_oy) // ps)
        w, h = self.image.size
        if clamp:
            x = max(0, min(w - 1, x)) if w > 0 else 0
            y = max(0, min(h - 1, y)) if h > 0 else 0
            return x, y
        if 0 <= x < w and 0 <= y < h:
            return x, y
        return None

    def event_to_pixel_unclamped(self, event) -> Pixel:
        """允许落在画布外的逻辑坐标（用于判断粘贴越界）。"""
        ps = self.pixel_size
        x = int((event.x - self._view_ox) // ps)
        y = int((event.y - self._view_oy) // ps)
        return x, y

    def notify_coords(self, pixel: Optional[Pixel]) -> None:
        if self.on_coords:
            self.on_coords(pixel)

    # ------------------------------------------------------------------ 像素读写
    def get_pixel(self, x: int, y: int) -> Tuple[int, int, int, int]:
        return self.image.getpixel((x, y))

    def set_pixel(self, x: int, y: int, color: Tuple[int, int, int, int]) -> None:
        if 0 <= x < self.image.width and 0 <= y < self.image.height:
            self.image.putpixel((x, y), color)
            self.mark_dirty()

    def set_pixels(self, points: Set[Pixel], color: Tuple[int, int, int, int]) -> None:
        w, h = self.image.size
        for x, y in points:
            if 0 <= x < w and 0 <= y < h:
                self.image.putpixel((x, y), color)
        self.mark_dirty()

    # ------------------------------------------------------------------ 选区 / 剪贴板预览
    def set_drag_preview(
        self,
        patch: Optional[Image.Image],
        pos: Optional[Pixel],
        *,
        outline: bool = True,
    ) -> None:
        self._drag_preview = patch
        self._drag_preview_pos = pos
        self._preview_outline = outline
        self.refresh()

    def set_preview_banner(self, visible: bool) -> None:
        """锁定预览时在画布上显示「预览中」。"""
        self._preview_banner = bool(visible)
        self.refresh()

    # ------------------------------------------------------------------ 渲染
    def refresh(self) -> None:
        """合成棋盘底 + 图像 + 选区高亮 + 预览，NEAREST 放大后贴到 Canvas。"""
        w, h = self.image.size
        base = self._make_checker(w, h)
        base = Image.alpha_composite(base, self.image)

        if self.selection:
            overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)
            for x, y in self.selection.pixels:
                draw.point((x, y), fill=SELECTION_OVERLAY)
            base = Image.alpha_composite(base, overlay)

        if self._drag_preview is not None and self._drag_preview_pos is not None:
            preview_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            ax, ay = self._drag_preview_pos
            faded = self._drag_preview.copy()
            r, g, b, a = faded.split()
            a = a.point(lambda v: int(v * 0.7))
            faded = Image.merge("RGBA", (r, g, b, a))
            preview_layer.paste(faded, (ax, ay), faded)
            base = Image.alpha_composite(base, preview_layer)

        ps = self.pixel_size
        disp_w, disp_h = w * ps, h * ps
        display = base.resize((disp_w, disp_h), Image.Resampling.NEAREST)

        if self.show_grid and ps >= 4:
            display = self._draw_grid(display, w, h, ps)

        # 放大后再描边：每个剪贴板非透明像素套一层边框，移动时能看清范围
        if (
            self._preview_outline
            and self._drag_preview is not None
            and self._drag_preview_pos is not None
        ):
            display = self._draw_preview_pixel_outlines(display, w, h, ps)

        self._photo = ImageTk.PhotoImage(display)
        # 不用 scrollregion/scan：贴图放在 _view_ox/_view_oy，缩放不会弹回原点
        self.canvas.config(scrollregion="")
        ox, oy = self._view_ox, self._view_oy
        if self._image_id is None:
            self._image_id = self.canvas.create_image(
                ox, oy, anchor=tk.NW, image=self._photo
            )
        else:
            self.canvas.itemconfig(self._image_id, image=self._photo)
            self.canvas.coords(self._image_id, ox, oy)

        # 「预览中」横幅钉在视口顶部（不随贴图平移）
        self.canvas.delete("preview_banner")
        if self._preview_banner:
            try:
                vw = max(int(self.canvas.winfo_width()), disp_w)
            except tk.TclError:
                vw = disp_w
            self.canvas.create_rectangle(
                0,
                0,
                vw,
                28,
                fill="#222222",
                outline="",
                tags="preview_banner",
            )
            self.canvas.create_text(
                vw // 2,
                14,
                text="预览中",
                fill="#FFEE55",
                font=("Microsoft YaHei", 12, "bold"),
                tags="preview_banner",
            )

    def _draw_preview_pixel_outlines(
        self, display: Image.Image, logic_w: int, logic_h: int, ps: int
    ) -> Image.Image:
        """为跟随/锁定预览中的每个非透明像素画矩形边框。"""
        assert self._drag_preview is not None and self._drag_preview_pos is not None
        ax, ay = self._drag_preview_pos
        patch = self._drag_preview
        draw = ImageDraw.Draw(display)
        color = CLIPBOARD_PIXEL_OUTLINE
        for ly in range(patch.height):
            for lx in range(patch.width):
                if patch.getpixel((lx, ly))[3] == 0:
                    continue
                gx, gy = ax + lx, ay + ly
                if not (0 <= gx < logic_w and 0 <= gy < logic_h):
                    continue
                x0, y0 = gx * ps, gy * ps
                x1, y1 = x0 + ps - 1, y0 + ps - 1
                draw.rectangle([x0, y0, x1, y1], outline=color)
        return display

    def _make_checker(self, w: int, h: int) -> Image.Image:
        img = Image.new("RGBA", (w, h))
        cell = max(1, CHECKER_CELL)
        for y in range(h):
            for x in range(w):
                if ((x // cell) + (y // cell)) % 2 == 0:
                    img.putpixel((x, y), CHECKER_COLOR_A)
                else:
                    img.putpixel((x, y), CHECKER_COLOR_B)
        return img

    def _draw_grid(self, display: Image.Image, logic_w: int, logic_h: int, ps: int) -> Image.Image:
        draw = ImageDraw.Draw(display)
        color = (64, 64, 64, 255)
        for x in range(logic_w + 1):
            px = x * ps
            draw.line([(px, 0), (px, logic_h * ps)], fill=color)
        for y in range(logic_h + 1):
            py = y * ps
            draw.line([(0, py), (logic_w * ps, py)], fill=color)
        return display

    def set_grid_visible(self, visible: bool) -> None:
        self.show_grid = visible
        self.refresh()
