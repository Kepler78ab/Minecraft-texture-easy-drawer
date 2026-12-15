# -*- coding: utf-8 -*-
"""MC 材质编辑器常量与默认配置。"""

# 预设画布边长（正方形）
PRESET_SIZES = (16, 32, 64, 128)

# 自由画布宽高上下限
MIN_CANVAS_SIZE = 1
MAX_CANVAS_SIZE = 256

# 显示区目标边长（像素），按尺寸自适应 zoom = TARGET_VIEW_PX // max(w,h)
TARGET_VIEW_PX = 512

# 单逻辑像素最小/最大放大倍数（base_zoom 范围），避免过小或过大
MIN_ZOOM = 4
MAX_ZOOM = 32

# 用户视觉缩放倍率（不改变实际像素尺寸）
MIN_VIEW_ZOOM = 0.25
MAX_VIEW_ZOOM = 8.0
VIEW_ZOOM_STEP = 1.25

# 每画布撤回栈深度
UNDO_MAX_DEPTH = 32

# 棋盘格表示透明：两色边长（逻辑像素）
CHECKER_CELL = 1
CHECKER_COLOR_A = (180, 180, 180, 255)
CHECKER_COLOR_B = (220, 220, 220, 255)

# 选区高亮叠加色（半透明青）
SELECTION_OVERLAY = (0, 200, 255, 110)

# 剪贴板移动预览：每个非透明像素的描边色（显示层）
CLIPBOARD_PIXEL_OUTLINE = (255, 220, 0, 255)

# 网格线颜色
GRID_COLOR = "#404040"

# 默认画笔色（不透明黑）
DEFAULT_COLOR = (0, 0, 0, 255)

# 自定义色板默认色（含常见 MC 风格色）
DEFAULT_PALETTE = [
    (0, 0, 0, 255),
    (255, 255, 255, 255),
    (139, 139, 139, 255),
    (85, 85, 85, 255),
    (116, 70, 39, 255),
    (160, 91, 46, 255),
    (125, 125, 125, 255),
    (0, 124, 0, 255),
    (0, 217, 58, 255),
    (0, 64, 0, 255),
    (64, 64, 255, 255),
    (0, 187, 255, 255),
    (255, 0, 0, 255),
    (255, 125, 0, 255),
    (255, 255, 0, 255),
    (128, 0, 128, 255),
]

PALETTE_COLS = 8
PALETTE_ROWS = 2

# 应用名与窗口标题
APP_NAME = "MC Texture Editor"
APP_TITLE = "MC 像素材质编辑器"

# 工具标识
TOOL_BRUSH = "brush"
TOOL_ERASER = "eraser"
TOOL_PICKER = "picker"
TOOL_BUCKET = "bucket"
TOOL_SELECT = "select"
TOOL_DESELECT = "deselect"
TOOL_MOVE_SELECTION = "move_selection"

TOOL_LABELS = {
    TOOL_BRUSH: "画笔",
    TOOL_ERASER: "橡皮",
    TOOL_PICKER: "取色",
    TOOL_BUCKET: "油漆桶",
    TOOL_SELECT: "选中",
    TOOL_DESELECT: "取消选中",
    TOOL_MOVE_SELECTION: "拖放选区",
}
