# -*- coding: utf-8 -*-
"""每画布独立撤回栈：存 Image 快照，与窗口绑定、不绑快捷键。"""

from __future__ import annotations

from typing import List, Optional

from PIL import Image


class UndoStack:
    """深度有限的图像历史；push 在修改前调用。"""

    def __init__(self, max_depth: int = 32) -> None:
        self.max_depth = max(1, int(max_depth))
        self._stack: List[Image.Image] = []

    def clear(self) -> None:
        self._stack.clear()

    def __len__(self) -> int:
        return len(self._stack)

    @property
    def can_undo(self) -> bool:
        return bool(self._stack)

    def push(self, image: Image.Image) -> None:
        """保存当前状态副本，供之后撤回。"""
        self._stack.append(image.convert("RGBA").copy())
        while len(self._stack) > self.max_depth:
            self._stack.pop(0)

    def pop(self) -> Optional[Image.Image]:
        """弹出上一帧；空栈返回 None。"""
        if not self._stack:
            return None
        return self._stack.pop()
