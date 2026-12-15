# -*- coding: utf-8 -*-
"""
使用 pixel_drawer/src/.venv 中的 PyInstaller 打包为【单个】可执行文件。
产物：pixel_drawer/dist/MCTextureEditor.exe
同目录写入示例配置目录：pixel_drawer/dist/pd_configs/app.json
（运行时从 exe 所在目录读取 ./pd_configs/）

用法:
  python pixel_drawer/build_exe.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parent  # pixel_drawer/
    src = root / "src"
    venv_py = src / ".venv" / "Scripts" / "python.exe"
    if not venv_py.is_file():
        venv_py = src / ".venv" / "bin" / "python"
    if not venv_py.is_file():
        print(f"找不到虚拟环境 Python: {venv_py}", file=sys.stderr)
        return 1

    entry = src / "main.py"
    if not entry.is_file():
        print(f"找不到入口: {entry}", file=sys.stderr)
        return 1

    dist = root / "dist"
    work = root / "build"
    dist.mkdir(parents=True, exist_ok=True)

    # 清理旧版 onedir 目录，保证 dist 以单文件为主
    old_dir = dist / "MCTextureEditor"
    if old_dir.is_dir():
        shutil.rmtree(old_dir, ignore_errors=True)
        print(f"已删除旧目录: {old_dir}")

    # --onefile：只输出一个 exe；--collect-all customtkinter：打包主题资源
    cmd = [
        str(venv_py),
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "MCTextureEditor",
        "--collect-all",
        "customtkinter",
        "--paths",
        str(src),
        "--distpath",
        str(dist),
        "--workpath",
        str(work),
        "--specpath",
        str(work),
        str(entry),
    ]
    print("运行:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=str(root))
    if result.returncode != 0:
        return result.returncode

    # 写出与 exe 同目录的示例配置（不覆盖用户已有文件）
    cfg_dir = dist / "pd_configs"
    cfg_path = cfg_dir / "app.json"
    if not cfg_path.is_file():
        sys.path.insert(0, str(src))
        try:
            from pd_config import DEFAULT_APP_CONFIG  # type: ignore

            data = dict(DEFAULT_APP_CONFIG)
        except Exception:
            data = {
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
        cfg_dir.mkdir(parents=True, exist_ok=True)
        with cfg_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(f"已写入示例配置: {cfg_path}")
    else:
        print(f"保留已有配置: {cfg_path}")

    exe = dist / "MCTextureEditor.exe"
    if not exe.is_file():
        exe = dist / "MCTextureEditor"
    print(f"打包完成（单文件）: {exe}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
