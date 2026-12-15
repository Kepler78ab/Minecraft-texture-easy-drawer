# -*- coding: utf-8 -*-
"""选区集合与进程内复制粘贴缓冲。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Optional, Set, Tuple

from PIL import Image


Pixel = Tuple[int, int]  # (x, y)


@dataclass
class SelectionState:
    """当前画布上的选中像素集合。"""

    pixels: Set[Pixel] = field(default_factory=set)

    def clear(self) -> None:
        self.pixels.clear()

    def add(self, x: int, y: int) -> None:
        self.pixels.add((x, y))

    def discard(self, x: int, y: int) -> None:
        self.pixels.discard((x, y))

    def add_many(self, pts: Iterable[Pixel]) -> None:
        self.pixels.update(pts)

    def discard_many(self, pts: Iterable[Pixel]) -> None:
        self.pixels.difference_update(pts)

    def __bool__(self) -> bool:
        return bool(self.pixels)

    def __len__(self) -> int:
        return len(self.pixels)

    def bounds(self) -> Optional[Tuple[int, int, int, int]]:
        """返回 (min_x, min_y, max_x, max_y)，空选区返回 None。"""
        if not self.pixels:
            return None
        xs = [p[0] for p in self.pixels]
        ys = [p[1] for p in self.pixels]
        return min(xs), min(ys), max(xs), max(ys)


@dataclass
class ClipboardPayload:
    """
    复制缓冲：以选区包围盒为局部坐标的子图。
    透明像素表示未选中或不覆盖目标。
    """

    image: Image.Image  # RGBA，包围盒大小
    # 包围盒左上角相对「粘贴锚点」的偏移（通常为 0,0，锚点即包围盒左上）
    origin_offset: Tuple[int, int] = (0, 0)


class SelectionClipboard:
    """进程内全局剪贴板（跨多个画布窗口共用一份）。"""

    def __init__(self) -> None:
        self._payload: Optional[ClipboardPayload] = None

    @property
    def has_content(self) -> bool:
        return self._payload is not None

    @property
    def size(self) -> Optional[Tuple[int, int]]:
        if self._payload is None:
            return None
        return self._payload.image.size

    def clear(self) -> None:
        self._payload = None

    def copy_from(self, source: Image.Image, selection: SelectionState) -> bool:
        """
        按选区包围盒 (max_x-min_x+1)×(max_y-min_y+1) 写入剪贴板。
        未选中格保持透明。
        """
        bounds = selection.bounds()
        if bounds is None:
            return False
        min_x, min_y, max_x, max_y = bounds
        w = max_x - min_x + 1
        h = max_y - min_y + 1
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        src = source.convert("RGBA")
        for x, y in selection.pixels:
            px = src.getpixel((x, y))
            out.putpixel((x - min_x, y - min_y), px)
        self._payload = ClipboardPayload(image=out, origin_offset=(0, 0))
        return True

    def needed_size(self, anchor: Pixel) -> Optional[Tuple[int, int]]:
        """粘贴到 anchor 后需要的画布宽高（右下角+1）。"""
        if self._payload is None:
            return None
        img = self._payload.image
        ox, oy = self._payload.origin_offset
        ax = anchor[0] + ox
        ay = anchor[1] + oy
        return ax + img.width, ay + img.height

    def overflows(self, anchor: Pixel, canvas_size: Tuple[int, int]) -> bool:
        need = self.needed_size(anchor)
        if need is None:
            return False
        return need[0] > canvas_size[0] or need[1] > canvas_size[1]

    def paste_onto(
        self,
        target: Image.Image,
        anchor: Pixel,
        *,
        only_opaque: bool = True,
    ) -> bool:
        """
        以 anchor 为包围盒左上角粘贴；越界部分跳过。
        only_opaque=True 时仅非透明像素覆盖目标。
        """
        if self._payload is None:
            return False
        img = self._payload.image
        ox, oy = self._payload.origin_offset
        ax = anchor[0] + ox
        ay = anchor[1] + oy
        tw, th = target.size
        for y in range(img.height):
            for x in range(img.width):
                px = img.getpixel((x, y))
                if only_opaque and (px[3] == 0):
                    continue
                tx, ty = ax + x, ay + y
                if 0 <= tx < tw and 0 <= ty < th:
                    target.putpixel((tx, ty), px)
        return True

    def get_image(self) -> Optional[Image.Image]:
        if self._payload is None:
            return None
        return self._payload.image.copy()


def blit_opaque(
    target: Image.Image,
    patch: Image.Image,
    anchor: Pixel,
) -> None:
    """将 patch 的非透明像素写入 target，锚点为左上角。"""
    tw, th = target.size
    ax, ay = anchor
    patch = patch.convert("RGBA")
    for y in range(patch.height):
        for x in range(patch.width):
            px = patch.getpixel((x, y))
            if px[3] == 0:
                continue
            tx, ty = ax + x, ay + y
            if 0 <= tx < tw and 0 <= ty < th:
                target.putpixel((tx, ty), px)


def extract_selection_patch(
    source: Image.Image, selection: SelectionState
) -> Optional[Tuple[Image.Image, Tuple[int, int]]]:
    """
    提取选区子图，返回 (patch, (min_x, min_y))。
    用于画布内拖放：从原位置「提起」再放到新位置。
    """
    bounds = selection.bounds()
    if bounds is None:
        return None
    min_x, min_y, max_x, max_y = bounds
    w = max_x - min_x + 1
    h = max_y - min_y + 1
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    src = source.convert("RGBA")
    for x, y in selection.pixels:
        out.putpixel((x - min_x, y - min_y), src.getpixel((x, y)))
    return out, (min_x, min_y)


def clear_selection_pixels(target: Image.Image, selection: SelectionState) -> None:
    """将选中像素清空为透明（移动选区时从原位置挖走）。"""
    for x, y in selection.pixels:
        if 0 <= x < target.width and 0 <= y < target.height:
            target.putpixel((x, y), (0, 0, 0, 0))


def shift_selection(selection: SelectionState, dx: int, dy: int, width: int, height: int) -> None:
    """平移选区坐标，丢弃越界像素。"""
    new_set: Set[Pixel] = set()
    for x, y in selection.pixels:
        nx, ny = x + dx, y + dy
        if 0 <= nx < width and 0 <= ny < height:
            new_set.add((nx, ny))
    selection.pixels = new_set
