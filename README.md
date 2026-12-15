# MC 像素材质编辑器（pixel_drawer）

用 **Python + CustomTkinter + tkinter Canvas + Pillow** 做的 Minecraft 风格像素贴图编辑器：硬像素显示（最近邻放大）、多画布窗口、选区与共享剪贴板、仅视觉缩放、每窗撤回。UI 壳为 CustomTkinter；像素画布与菜单/右键仍用标准 `tk.Canvas` / `tk.Menu`。

## 功能概览

| 类别 | 说明 |
|------|------|
| 文件 | 新建（16/32/64/128 或自由尺寸）、打开 / 导入 / 保存 PNG（保留透明） |
| 绘制 | 画笔、橡皮、取色、油漆桶（主控台） |
| 选区 | 选中、取消选中、拖放选区（**各画布窗口**） |
| 剪贴板 | 放入 / 使用共享内存剪贴板；跟随预览（像素描边）；右键：预览窗口 / 粘贴 / 取消；越界可拓展画布 |
| 视图 | 每窗网格开关、光标锚定滚轮缩放、右键拖平移、像素坐标、主题下拉（内置浅/深 + 自定义） |
| 撤回 | 每窗独立撤回栈（窗口内「撤回」按钮，不绑 Ctrl+Z） |

主控台：全局绘制工具 + 调色板（取色/Hex/持久化）+ 新建尺寸 + 主题。启动默认**不**打开画布，需手动新建/打开。  
画布窗口：选区工具、剪贴板按钮、网格、缩放、撤回。剪贴板数据**全局一份**，可跨窗口粘贴。

## 目录结构

```
pixel_drawer/
  README.md
  build_exe.py          # 打包为单文件 exe
  .gitignore
  docs/                 # 方案与可行性等文档
  dist/                 # 打包输出（gitignore）
  src/
    main.py             # 入口
    app.py              # 主控台（CTk）
    canvas_window.py    # 画布顶层窗口（CTkToplevel）
    canvas_widget.py    # 像素画布（tk.Canvas）
    tools.py / palette.py / theme.py / color_pick.py / ...
    pd_config.py        # 读写 ./pd_configs/（相对应用目录，不用 cwd）
    pd_configs/         # 运行后生成：app.json / palette.json / themes.json
    requirements.txt
    .venv/              # 建议使用此虚拟环境
```

相关方案：[`docs/方案_01_CustomTkinter升级与可行性.md`](docs/方案_01_CustomTkinter升级与可行性.md)、[`docs/方案_03_配置目录与色板主题.md`](docs/方案_03_配置目录与色板主题.md)

## 环境与运行

依赖：Python 3.10+（已用 3.12 验证）、tkinter、Pillow、CustomTkinter。

```bash
# 进入源码目录并激活 venv（Windows 示例）
cd pixel_drawer/src
.\.venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt

# 启动
python main.py
```

也可不激活 venv，直接：

```bash
pixel_drawer\src\.venv\Scripts\python.exe pixel_drawer\src\main.py
```

## 打包（单文件）

在仓库内执行：

```bash
python pixel_drawer/build_exe.py
```

- 使用 `pixel_drawer/src/.venv` 中的 PyInstaller（含 `--collect-all customtkinter`）  
- 输出：`pixel_drawer/dist/MCTextureEditor.exe`（**一个可执行文件**）  
- 同目录生成示例：`pixel_drawer/dist/pd_configs/app.json`（已存在则不覆盖）

把 `MCTextureEditor.exe` 与旁侧 `pd_configs/` 放在同一目录即可分发使用。

## 配置目录 `pd_configs/`

运行时从 **应用目录** 读取 `./pd_configs/`（**不用 cwd**）：

- 打包后：exe 所在文件夹  
- 开发：`pd_config.py` 所在目录（通常为 `src/`）

| 文件 | 内容 |
|------|------|
| `app.json` | 窗口几何、网格、`active_theme`、画布限制等 |
| `palette.json` | 用户调色盘色格 |
| `themes.json` | 自定义主题列表 |

若仍存在旧版根目录 `pd_config.json` 且尚无 `pd_configs/app.json`，启动时会自动迁移并改名为 `pd_config.json.bak`。

`app.json` 示例：

```json
{
  "max_canvas_size": 256,
  "min_canvas_size": 1,
  "target_view_px": 512,
  "undo_max_depth": 32,
  "default_grid": true,
  "active_theme": "light",
  "console_geometry": "420x640",
  "canvas_geometry": "640x700",
  "min_view_zoom": 0.25,
  "max_view_zoom": 8.0
}
```

| 字段 | 含义 |
|------|------|
| `max_canvas_size` / `min_canvas_size` | 画布宽高上下限 |
| `target_view_px` | 显示区目标边长，影响初始放大 |
| `undo_max_depth` | 每窗撤回步数 |
| `default_grid` | 新画布是否默认开网格 |
| `active_theme` | 当前主题 id（`light` / `dark` / 自定义） |
| `console_geometry` / `canvas_geometry` | 主控台 / 画布窗口默认尺寸 |
| `min_view_zoom` / `max_view_zoom` | 视觉缩放倍率范围 |

## 常用操作提示

1. **跨窗复制**：在 A 窗选中像素 →「放入剪贴板」→ 在 B 窗「使用剪贴板」→ 移动对准 → 右键「预览」看合成效果或「粘贴」写入。  
2. **预览**：弹出窗口显示粘贴后的完整结果；「取消预览」后可继续移动定位。  
3. **缩放 / 平移**：只改显示，PNG 逻辑尺寸不变。指针在画布上滚轮按光标位置缩放；右键拖平移视口；放置模式下右键短按仍弹菜单。  
4. **Esc**：预览中先取消预览，否则取消放置模式。

## 许可与说明

本工具为 Hands on Overgeared 相关配套像素编辑小工具；`src/.venv`、`build/`、`dist/` 等已由 `.gitignore` 排除，请勿把虚拟环境与打包产物提交进仓库。
