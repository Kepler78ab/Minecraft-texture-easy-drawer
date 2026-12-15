# -*- coding: utf-8 -*-
"""
读取 exe 同目录（或开发时工作目录）下的 ./pd_config.json。
打包为单文件后，配置不进 exe 内部，始终相对可执行文件所在目录。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict


CONFIG_FILENAME = "pd_config.json"

# 默认配置（文件不存在时使用；也可作为示例写入 dist）
DEFAULT_CONFIG: Dict[str, Any] = {
    "max_canvas_size": 256,
    "min_canvas_size": 1,
    "target_view_px": 512,
    "undo_max_depth": 32,
    "default_grid": True,
    "dark_mode": False,
    "console_geometry": "420x640",
    "canvas_geometry": "640x700",
    "min_view_zoom": 0.25,
    "max_view_zoom": 8.0,
}


def get_app_dir() -> Path:
    """
    配置与资源的基准目录：
    - 冻结（PyInstaller onefile）：exe 所在目录
    - 开发运行：当前工作目录
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path.cwd()


def config_path() -> Path:
    return get_app_dir() / CONFIG_FILENAME


def load_config() -> Dict[str, Any]:
    """合并默认值与 pd_config.json；文件缺失或损坏时返回默认。"""
    cfg = dict(DEFAULT_CONFIG)
    path = config_path()
    if not path.is_file():
        return cfg
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            cfg.update(data)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"警告: 无法读取 {path}: {exc}", file=sys.stderr)
    return cfg


def write_default_config(path: Path | None = None, *, overwrite: bool = False) -> Path:
    """写出默认配置文件（打包脚本可调用）。"""
    path = path or config_path()
    if path.exists() and not overwrite:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return path


def save_config_value(key: str, value: Any) -> None:
    """合并写入单项配置到 exe 同目录 pd_config.json（保留其它键）。"""
    cfg = load_config()
    cfg[key] = value
    path = config_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
            f.write("\n")
    except OSError as exc:
        print(f"警告: 无法写入 {path}: {exc}", file=sys.stderr)


def apply_config_to_constants(cfg: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """把配置覆盖到 constants 模块（启动时调用一次）。"""
    import constants as C

    cfg = cfg if cfg is not None else load_config()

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
