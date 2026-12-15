# -*- coding: utf-8 -*-
"""绘图工具：画笔、橡皮、取色、油漆桶、选中、取消选中、拖放选区。"""

from __future__ import annotations

from collections import deque
from typing import Callable, Optional, Set, Tuple

from PIL import Image

from constants import (
    TOOL_BRUSH,
    TOOL_BUCKET,
    TOOL_DESELECT,
    TOOL_ERASER,
    TOOL_MOVE_SELECTION,
    TOOL_PICKER,
    TOOL_SELECT,
)
from selection import (
    blit_opaque,
    clear_selection_pixels,
    extract_selection_patch,
    shift_selection,
)


Pixel = Tuple[int, int]
Color = Tuple[int, int, int, int]


class ToolController:
    """
    把鼠标事件路由到当前工具。
    颜色由外部 palette 通过 get_color / set_color 回调同步。
    """

    def __init__(
        self,
        *,
        get_color: Callable[[], Color],
        set_color: Callable[[Color], None],
        on_after_edit: Optional[Callable[[], None]] = None,
        is_placement_mode: Optional[Callable[[], bool]] = None,
    ) -> None:
        self.get_color = get_color
        self.set_color = set_color
        self.on_after_edit = on_after_edit
        # 剪贴板放置模式：左键不绘图，由 App 处理右键放置
        self.is_placement_mode = is_placement_mode or (lambda: False)
        self.tool = TOOL_BRUSH
        self._last_pixel: Optional[Pixel] = None
        self._moving = False
        self._move_patch: Optional[Image.Image] = None
        self._move_origin: Optional[Pixel] = None
        self._move_grab: Optional[Pixel] = None
        self._move_start_sel: Optional[Set[Pixel]] = None
        # 2026-12-15 cursor edit: 指针在画布上门控滚轮；右键拖平移 / 短按菜单分流
        self._pointer_on_canvas = False
        self._pan_active = False
        self._pan_moved = False
        self._pan_start: Optional[Tuple[int, int]] = None
        self._pan_threshold = 5

    def set_tool(self, tool: str) -> None:
        self._reset_move()
        self.tool = tool
        self._last_pixel = None

    def _reset_move(self) -> None:
        self._moving = False
        self._move_patch = None
        self._move_origin = None
        self._move_grab = None
        self._move_start_sel = None

    def bind_canvas(
        self,
        canvas_widget,
        *,
        on_motion_extra=None,
        on_right_press=None,
    ) -> None:
        """
        绑定到 CanvasWidget。
        on_motion_extra(cw, event)：剪贴板预览等额外处理。
        on_right_press(cw, event)：右键短按（放置模式菜单）；右键拖由本类做平移。
        """
        c = canvas_widget.canvas

        def _press(e, w=canvas_widget):
            if self.is_placement_mode():
                return
            self.on_press(w, e)

        def _drag(e, w=canvas_widget):
            if self.is_placement_mode():
                return
            self.on_drag(w, e)

        def _release(e, w=canvas_widget):
            if self.is_placement_mode():
                w.end_stroke()
                return
            self.on_release(w, e)

        def _motion(e, w=canvas_widget):
            self.on_motion(w, e)
            if on_motion_extra is not None:
                on_motion_extra(w, e)

        def _right_press(e, w=canvas_widget):
            self._pan_active = True
            self._pan_moved = False
            self._pan_start = (e.x, e.y)
            w.pan_grab()

        def _right_drag(e, w=canvas_widget):
            if not self._pan_active or self._pan_start is None:
                return
            dx = e.x - self._pan_start[0]
            dy = e.y - self._pan_start[1]
            if not self._pan_moved and (abs(dx) >= self._pan_threshold or abs(dy) >= self._pan_threshold):
                self._pan_moved = True
                w.canvas.configure(cursor="fleur")
            if self._pan_moved:
                w.pan_drag(dx, dy)

        def _right_release(e, w=canvas_widget):
            was_pan = self._pan_moved
            self._pan_active = False
            self._pan_start = None
            self._pan_moved = False
            w.canvas.configure(cursor="crosshair")
            if was_pan:
                return
            # 短按：仅放置模式交给 App 弹菜单
            if on_right_press is not None and self.is_placement_mode():
                on_right_press(w, e)

        def _enter(_e, w=canvas_widget):
            self._pointer_on_canvas = True

        def _leave(e, w=canvas_widget):
            self._pointer_on_canvas = False
            self._on_leave(w)

        c.bind("<ButtonPress-1>", _press)
        c.bind("<B1-Motion>", _drag)
        c.bind("<ButtonRelease-1>", _release)
        c.bind("<Motion>", _motion)
        c.bind("<Enter>", _enter)
        c.bind("<Leave>", _leave)
        c.bind("<ButtonPress-3>", _right_press)
        c.bind("<B3-Motion>", _right_drag)
        c.bind("<ButtonRelease-3>", _right_release)
        # 滚轮视觉缩放（仅指针在该画布上；光标锚定）
        c.bind("<MouseWheel>", lambda e, w=canvas_widget: self._on_wheel(w, e))

    def _on_leave(self, cw) -> None:
        cw.notify_coords(None)
        if self.is_placement_mode():
            cw.set_drag_preview(None, None)

    def _on_wheel(self, cw, event) -> None:
        if not self._pointer_on_canvas:
            return
        cw.zoom_at(event.x, event.y, zoom_in=event.delta > 0)
    # ------------------------------------------------------------------ 事件
    def on_motion(self, cw, event) -> None:
        pixel = cw.event_to_pixel(event)
        cw.notify_coords(pixel)
        if self._moving and self._move_patch is not None and pixel is not None:
            ax, ay = self._preview_anchor(pixel)
            cw.set_drag_preview(self._move_patch, (ax, ay))

    def on_press(self, cw, event) -> None:
        pixel = cw.event_to_pixel(event)
        cw.notify_coords(pixel)
        if pixel is None:
            return
        self._last_pixel = pixel
        x, y = pixel
        tool = self.tool

        if tool == TOOL_BRUSH:
            cw.begin_stroke()
            cw.set_pixel(x, y, self.get_color())
            self._finish_edit(cw)
        elif tool == TOOL_ERASER:
            cw.begin_stroke()
            cw.set_pixel(x, y, (0, 0, 0, 0))
            self._finish_edit(cw)
        elif tool == TOOL_PICKER:
            rgba = cw.get_pixel(x, y)
            self.set_color((rgba[0], rgba[1], rgba[2], 255 if rgba[3] == 0 else rgba[3]))
        elif tool == TOOL_BUCKET:
            cw.begin_stroke()
            self._flood_fill(cw, x, y, self.get_color())
            self._finish_edit(cw)
            cw.end_stroke()
        elif tool == TOOL_SELECT:
            cw.selection.add(x, y)
            cw.refresh()
        elif tool == TOOL_DESELECT:
            cw.selection.discard(x, y)
            cw.refresh()
        elif tool == TOOL_MOVE_SELECTION:
            self._begin_move(cw, pixel)

    def on_drag(self, cw, event) -> None:
        pixel = cw.event_to_pixel(event)
        cw.notify_coords(pixel)
        if pixel is None:
            return
        tool = self.tool
        x, y = pixel

        if tool in (TOOL_BRUSH, TOOL_ERASER):
            cw.begin_stroke()
            color = self.get_color() if tool == TOOL_BRUSH else (0, 0, 0, 0)
            if self._last_pixel is not None:
                for px, py in _bresenham(self._last_pixel, pixel):
                    cw.set_pixel(px, py, color)
            else:
                cw.set_pixel(x, y, color)
            self._last_pixel = pixel
            self._finish_edit(cw, refresh_only=True)
        elif tool == TOOL_SELECT:
            if self._last_pixel is not None:
                for px, py in _bresenham(self._last_pixel, pixel):
                    cw.selection.add(px, py)
            else:
                cw.selection.add(x, y)
            self._last_pixel = pixel
            cw.refresh()
        elif tool == TOOL_DESELECT:
            if self._last_pixel is not None:
                for px, py in _bresenham(self._last_pixel, pixel):
                    cw.selection.discard(px, py)
            else:
                cw.selection.discard(x, y)
            self._last_pixel = pixel
            cw.refresh()
        elif tool == TOOL_MOVE_SELECTION and self._moving:
            ax, ay = self._preview_anchor(pixel)
            cw.set_drag_preview(self._move_patch, (ax, ay))

    def on_release(self, cw, event) -> None:
        pixel = cw.event_to_pixel(event)
        if self.tool == TOOL_MOVE_SELECTION and self._moving:
            self._commit_move(cw, pixel)
        cw.end_stroke()
        self._last_pixel = None

    # ------------------------------------------------------------------ 油漆桶
    def _flood_fill(self, cw, sx: int, sy: int, new_color: Color) -> None:
        img = cw.image
        w, h = img.size
        target = img.getpixel((sx, sy))
        if target == new_color:
            return
        q = deque([(sx, sy)])
        visited = set()
        while q:
            x, y = q.popleft()
            if (x, y) in visited:
                continue
            if not (0 <= x < w and 0 <= y < h):
                continue
            if img.getpixel((x, y)) != target:
                continue
            visited.add((x, y))
            img.putpixel((x, y), new_color)
            q.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
        cw.mark_dirty()

    # ------------------------------------------------------------------ 拖放选区
    def _begin_move(self, cw, pixel: Pixel) -> None:
        if not cw.selection or pixel not in cw.selection.pixels:
            return
        extracted = extract_selection_patch(cw.image, cw.selection)
        if extracted is None:
            return
        patch, origin = extracted
        cw.begin_stroke()
        self._moving = True
        self._move_patch = patch
        self._move_origin = origin
        self._move_grab = pixel
        self._move_start_sel = set(cw.selection.pixels)
        clear_selection_pixels(cw.image, cw.selection)
        cw.mark_dirty()
        ax, ay = self._preview_anchor(pixel)
        cw.set_drag_preview(patch, (ax, ay))

    def _preview_anchor(self, pixel: Pixel) -> Pixel:
        assert self._move_origin is not None and self._move_grab is not None
        ox, oy = self._move_origin
        gx, gy = self._move_grab
        return ox + (pixel[0] - gx), oy + (pixel[1] - gy)

    def _commit_move(self, cw, pixel: Optional[Pixel]) -> None:
        if not self._moving or self._move_patch is None:
            self._reset_move()
            cw.set_drag_preview(None, None)
            return
        if pixel is None:
            blit_opaque(cw.image, self._move_patch, self._move_origin)
            if self._move_start_sel:
                cw.selection.pixels = set(self._move_start_sel)
        else:
            ax, ay = self._preview_anchor(pixel)
            blit_opaque(cw.image, self._move_patch, (ax, ay))
            dx = ax - self._move_origin[0]
            dy = ay - self._move_origin[1]
            if self._move_start_sel:
                cw.selection.pixels = set(self._move_start_sel)
                shift_selection(
                    cw.selection, dx, dy, cw.image.width, cw.image.height
                )
        cw.mark_dirty()
        cw.set_drag_preview(None, None)
        self._reset_move()
        self._finish_edit(cw)

    def _finish_edit(self, cw, *, refresh_only: bool = False) -> None:
        cw.refresh()
        if self.on_after_edit and not refresh_only:
            self.on_after_edit()


def _bresenham(p0: Pixel, p1: Pixel):
    x0, y0 = p0
    x1, y1 = p1
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    while True:
        yield x0, y0
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy
