# -*- coding: utf-8 -*-
"""
外观模式封装：CustomTkinter appearance mode。
菜单/右键仍为 tk.Menu，不走递归刷色。
"""

from __future__ import annotations

import customtkinter as ctk


def set_dark_mode(dark: bool) -> None:
    """切换全局浅/深色（影响所有 CTk 控件）。"""
    ctk.set_appearance_mode("Dark" if dark else "Light")


def init_appearance(dark: bool = False) -> None:
    """启动时调用一次。"""
    ctk.set_default_color_theme("dark-blue")
    set_dark_mode(dark)
