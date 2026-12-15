# -*- coding: utf-8 -*-
"""
主题：内置 light/dark + pd_configs/themes.json 自定义。
CTk appearance + tk 宿主底色；菜单仍为 tk.Menu。
"""

from __future__ import annotations

import re
import tkinter as tk
from dataclasses import dataclass
from typing import Dict, List, Optional

import customtkinter as ctk

from color_pick import pick_color, rgb_to_hex
from pd_config import load_themes, save_themes


@dataclass
class Theme:
    id: str
    name: str
    appearance: str  # "Light" | "Dark"
    frame: str
    canvas: str
    highlight: str
    accent: str = "#3B8ED0"
    builtin: bool = False

    def chrome(self) -> Dict[str, str]:
        return {
            "frame": self.frame,
            "canvas": self.canvas,
            "highlight": self.highlight,
        }


# 2026-12-15 cursor edit: 内置主题替代布尔 dark_mode（方案_03）
BUILTIN_THEMES: Dict[str, Theme] = {
    "light": Theme(
        id="light",
        name="浅色",
        appearance="Light",
        frame="#E8E8E8",
        canvas="#D4D4D4",
        highlight="#888888",
        accent="#3B8ED0",
        builtin=True,
    ),
    "dark": Theme(
        id="dark",
        name="深色",
        appearance="Dark",
        frame="#2B2B2B",
        canvas="#1A1A1A",
        highlight="#555555",
        accent="#3B8ED0",
        builtin=True,
    ),
}

_RESERVED_IDS = frozenset(BUILTIN_THEMES.keys())


def _theme_from_dict(data: dict, *, builtin: bool = False) -> Optional[Theme]:
    try:
        tid = str(data["id"]).strip()
        if not tid:
            return None
        appearance = str(data.get("appearance", "Light"))
        if appearance not in ("Light", "Dark"):
            appearance = "Dark" if appearance.lower() == "dark" else "Light"
        return Theme(
            id=tid,
            name=str(data.get("name") or tid),
            appearance=appearance,
            frame=str(data.get("frame", "#E8E8E8")),
            canvas=str(data.get("canvas", "#D4D4D4")),
            highlight=str(data.get("highlight", "#888888")),
            accent=str(data.get("accent", "#3B8ED0")),
            builtin=builtin,
        )
    except (KeyError, TypeError, ValueError):
        return None


def list_custom_themes() -> List[Theme]:
    raw = load_themes()
    out: List[Theme] = []
    for item in raw.get("themes") or []:
        if not isinstance(item, dict):
            continue
        t = _theme_from_dict(item, builtin=False)
        if t is None:
            continue
        # 自定义不得占用内置 id
        if t.id in _RESERVED_IDS:
            continue
        out.append(t)
    return out


def list_themes() -> List[Theme]:
    """内置在前，其后为自定义。"""
    return list(BUILTIN_THEMES.values()) + list_custom_themes()


def get_theme(theme_id: str) -> Theme:
    tid = (theme_id or "light").strip()
    if tid in BUILTIN_THEMES:
        return BUILTIN_THEMES[tid]
    for t in list_custom_themes():
        if t.id == tid:
            return t
    return BUILTIN_THEMES["light"]


def theme_display_names() -> List[str]:
    return [t.name for t in list_themes()]


def theme_by_name(name: str) -> Optional[Theme]:
    for t in list_themes():
        if t.name == name:
            return t
    return None


def _slug_id(name: str) -> str:
    base = re.sub(r"[^a-zA-Z0-9_]+", "_", (name or "custom").strip().lower()).strip("_")
    if not base:
        base = "custom"
    if base in _RESERVED_IDS:
        base = f"user_{base}"
    existing = {t.id for t in list_themes()}
    cand = base
    n = 2
    while cand in existing or cand in _RESERVED_IDS:
        cand = f"{base}_{n}"
        n += 1
    return cand


def save_custom_theme(theme: Theme) -> bool:
    if theme.id in _RESERVED_IDS:
        return False
    data = load_themes()
    themes: List[dict] = []
    replaced = False
    for item in data.get("themes") or []:
        if isinstance(item, dict) and str(item.get("id")) == theme.id:
            themes.append(
                {
                    "id": theme.id,
                    "name": theme.name,
                    "appearance": theme.appearance,
                    "frame": theme.frame,
                    "canvas": theme.canvas,
                    "highlight": theme.highlight,
                    "accent": theme.accent,
                }
            )
            replaced = True
        elif isinstance(item, dict):
            themes.append(item)
    if not replaced:
        themes.append(
            {
                "id": theme.id,
                "name": theme.name,
                "appearance": theme.appearance,
                "frame": theme.frame,
                "canvas": theme.canvas,
                "highlight": theme.highlight,
                "accent": theme.accent,
            }
        )
    return save_themes({"version": 1, "themes": themes})


def delete_custom_theme(theme_id: str) -> bool:
    if theme_id in _RESERVED_IDS:
        return False
    data = load_themes()
    themes = [
        item
        for item in (data.get("themes") or [])
        if not (isinstance(item, dict) and str(item.get("id")) == theme_id)
    ]
    return save_themes({"version": 1, "themes": themes})


def set_appearance_mode(appearance: str) -> None:
    ctk.set_appearance_mode("Dark" if str(appearance).lower() == "dark" else "Light")


def init_appearance(theme: Theme | str | bool = "light") -> None:
    """启动时调用一次。"""
    ctk.set_default_color_theme("dark-blue")
    if isinstance(theme, bool):
        t = BUILTIN_THEMES["dark" if theme else "light"]
    elif isinstance(theme, Theme):
        t = theme
    else:
        t = get_theme(str(theme))
    set_appearance_mode(t.appearance)


def apply_theme_appearance(theme: Theme) -> None:
    set_appearance_mode(theme.appearance)


def apply_tk_chrome(*widgets, colors: Optional[Dict[str, str]] = None, theme: Optional[Theme] = None) -> None:
    """给 tk.Frame / tk.Canvas 刷宿主底色。"""
    if colors is None:
        colors = (theme or BUILTIN_THEMES["light"]).chrome()
    for w in widgets:
        if w is None:
            continue
        try:
            if w.winfo_class() == "Canvas":
                w.configure(
                    bg=colors["canvas"],
                    highlightbackground=colors["highlight"],
                )
            else:
                w.configure(bg=colors["frame"])
        except tk.TclError:
            pass


# ---- 兼容旧 API ----
def set_dark_mode(dark: bool) -> None:
    set_appearance_mode("Dark" if dark else "Light")


def chrome_colors(dark: bool) -> Dict[str, str]:
    return BUILTIN_THEMES["dark" if dark else "light"].chrome()


class SaveThemeDialog(ctk.CTkToplevel):
    """简易另存主题：名称 + appearance + 若干取色。"""

    def __init__(self, master, base: Theme, on_saved=None) -> None:
        super().__init__(master)
        self.title("另存为自定义主题")
        self.geometry("360x320")
        self.resizable(False, False)
        self.on_saved = on_saved
        self._result: Optional[Theme] = None
        self.transient(master)
        self.grab_set()

        self._name = ctk.CTkEntry(self, placeholder_text="主题名称")
        self._name.insert(0, f"{base.name} 副本")
        self._name.pack(fill="x", padx=12, pady=(12, 6))

        self._appearance = ctk.CTkSegmentedButton(self, values=["Light", "Dark"])
        self._appearance.set(base.appearance)
        self._appearance.pack(fill="x", padx=12, pady=6)

        self._colors = {
            "frame": base.frame,
            "canvas": base.canvas,
            "highlight": base.highlight,
            "accent": base.accent,
        }
        self._swatches: Dict[str, ctk.CTkButton] = {}
        for key, label in (
            ("frame", "宿主底 frame"),
            ("canvas", "画布底 canvas"),
            ("highlight", "边框 highlight"),
            ("accent", "强调 accent"),
        ):
            row = ctk.CTkFrame(self, fg_color="transparent")
            row.pack(fill="x", padx=12, pady=4)
            ctk.CTkLabel(row, text=label, width=120, anchor="w").pack(side="left")
            btn = ctk.CTkButton(
                row,
                text=self._colors[key],
                width=120,
                fg_color=self._colors[key],
                command=lambda k=key: self._pick(k),
            )
            btn.pack(side="right")
            self._swatches[key] = btn

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=12, pady=16)
        ctk.CTkButton(bar, text="取消", width=80, command=self.destroy).pack(
            side="right", padx=4
        )
        ctk.CTkButton(bar, text="保存", width=80, command=self._save).pack(side="right")

    def _pick(self, key: str) -> None:
        rgb = pick_color(self, self._colors[key])
        if rgb is None:
            return
        hx = rgb_to_hex(rgb)
        self._colors[key] = hx
        self._swatches[key].configure(text=hx, fg_color=hx)

    def _save(self) -> None:
        name = self._name.get().strip() or "自定义主题"
        tid = _slug_id(name)
        theme = Theme(
            id=tid,
            name=name,
            appearance=self._appearance.get(),
            frame=self._colors["frame"],
            canvas=self._colors["canvas"],
            highlight=self._colors["highlight"],
            accent=self._colors["accent"],
            builtin=False,
        )
        if save_custom_theme(theme):
            self._result = theme
            if self.on_saved:
                self.on_saved(theme)
            self.destroy()

    def result(self) -> Optional[Theme]:
        return self._result
