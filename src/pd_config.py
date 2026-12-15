# -*- coding: utf-8 -*-
"""
配置读写：始终落在「应用目录」下的 ./pd_configs/。
- 冻结：exe 所在目录
- 开发：本模块所在目录（通常为 src/），不用 cwd
兼容旧版根目录 pd_config.json 的一次迁移。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


CONFIGS_DIRNAME = "pd_configs"
APP_FILENAME = "app.json"
PALETTE_FILENAME = "palette.json"
THEMES_FILENAME = "themes.json"
LEGACY_CONFIG_FILENAME = "pd_config.json"

DEFAULT_APP_CONFIG: Dict[str, Any] = {
    "max_canvas_size": 256,
    "min_canvas_size": 1,
    "target_view_px": 512,
    "undo_max_depth": 32,
    "default_grid": True,
    "active_theme": "light",
    "console_geometry": "420x640",
    "canvas_geometry": "640x700",
    "min_view_zoom": 0.25,
    "max_view_zoom": 8.0,
}

# 兼容旧 import 名
DEFAULT_CONFIG = DEFAULT_APP_CONFIG


def get_app_dir() -> Path:
    """
    配置与资源的基准目录（不用 cwd）：
    - 冻结：exe 所在目录
    - 开发：pd_config.py 所在目录
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def configs_dir() -> Path:
    return get_app_dir() / CONFIGS_DIRNAME


def app_config_path() -> Path:
    return configs_dir() / APP_FILENAME


def palette_config_path() -> Path:
    return configs_dir() / PALETTE_FILENAME


def themes_config_path() -> Path:
    return configs_dir() / THEMES_FILENAME


def legacy_config_path() -> Path:
    return get_app_dir() / LEGACY_CONFIG_FILENAME


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError) as exc:
        print(f"警告: 无法读取 {path}: {exc}", file=sys.stderr)
        return None


def _write_json(path: Path, data: Dict[str, Any]) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        return True
    except OSError as exc:
        print(f"警告: 无法写入 {path}: {exc}", file=sys.stderr)
        return False


def _migrate_legacy_if_needed() -> None:
    """旧 pd_config.json → pd_configs/app.json（一次）；原文件改名为 .bak。"""
    app_path = app_config_path()
    if app_path.is_file():
        return
    legacy = legacy_config_path()
    data = _read_json(legacy)
    if data is None:
        return
    migrated = dict(DEFAULT_APP_CONFIG)
    migrated.update(data)
    if "active_theme" not in data and "dark_mode" in data:
        migrated["active_theme"] = "dark" if data.get("dark_mode") else "light"
    migrated.pop("dark_mode", None)
    if _write_json(app_path, migrated):
        bak = legacy.with_suffix(legacy.suffix + ".bak")
        try:
            if not bak.exists():
                legacy.rename(bak)
        except OSError as exc:
            print(f"警告: 无法重命名旧配置 {legacy}: {exc}", file=sys.stderr)


def load_app_config() -> Dict[str, Any]:
    """合并默认值与 pd_configs/app.json；必要时先迁移旧文件。"""
    _migrate_legacy_if_needed()
    cfg = dict(DEFAULT_APP_CONFIG)
    data = _read_json(app_config_path())
    if data:
        cfg.update(data)
        if "active_theme" not in data and "dark_mode" in data:
            cfg["active_theme"] = "dark" if data.get("dark_mode") else "light"
        cfg.pop("dark_mode", None)
    return cfg


def load_config() -> Dict[str, Any]:
    """兼容旧入口名。"""
    return load_app_config()


def save_app_config(cfg: Dict[str, Any]) -> None:
    out = dict(DEFAULT_APP_CONFIG)
    out.update(cfg)
    out.pop("dark_mode", None)
    _write_json(app_config_path(), out)


def save_config_value(key: str, value: Any) -> None:
    """合并写入 app.json 单项。"""
    cfg = load_app_config()
    cfg[key] = value
    save_app_config(cfg)


def write_default_config(path: Path | None = None, *, overwrite: bool = False) -> Path:
    """写出默认 app.json（打包脚本可调用）。"""
    path = path or app_config_path()
    if path.exists() and not overwrite:
        return path
    _write_json(path, dict(DEFAULT_APP_CONFIG))
    return path


def load_palette() -> Optional[Dict[str, Any]]:
    return _read_json(palette_config_path())


def save_palette(data: Dict[str, Any]) -> bool:
    return _write_json(palette_config_path(), data)


def load_themes() -> Dict[str, Any]:
    data = _read_json(themes_config_path())
    if not data:
        return {"version": 1, "themes": []}
    themes = data.get("themes")
    if not isinstance(themes, list):
        data["themes"] = []
    return data


def save_themes(data: Dict[str, Any]) -> bool:
    payload = {
        "version": int(data.get("version", 1)),
        "themes": list(data.get("themes") or []),
    }
    return _write_json(themes_config_path(), payload)


def apply_config_to_constants(cfg: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """把配置覆盖到 constants 模块（启动时调用一次）。"""
    import constants as C

    cfg = cfg if cfg is not None else load_app_config()

    if "max_canvas_size" in cfg:
        C.MAX_CANVAS_SIZE = int(cfg["max_canvas_size"])
    if "min_canvas_size" in cfg:
        C.MIN_CANVAS_SIZE = int(cfg["min_canvas_size"])
    if "target_view_px" in cfg:
        C.TARGET_VIEW_PX = int(cfg["target_view_px"])
    if "undo_max_depth" in cfg:
        C.UNDO_MAX_DEPTH = int(cfg["undo_max_depth"])
    if "min_view_zoom" in cfg:
        C.MIN_VIEW_ZOOM = float(cfg["min_view_zoom"])
    if "max_view_zoom" in cfg:
        C.MAX_VIEW_ZOOM = float(cfg["max_view_zoom"])

    return cfg
