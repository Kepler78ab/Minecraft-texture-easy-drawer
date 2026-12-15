# -*- coding: utf-8 -*-
"""
MC 像素材质编辑器入口。
打包后为单文件 exe；配置读取 exe 旁 ./pd_configs/（开发为入口脚本旁）。
"""

# 必须先加载配置再 import app，否则 constants 的 from-import 会拿到旧值
from pd_config import apply_config_to_constants, load_config

_cfg = apply_config_to_constants(load_config())

from app import run_app  # noqa: E402


if __name__ == "__main__":
    run_app(_cfg)
