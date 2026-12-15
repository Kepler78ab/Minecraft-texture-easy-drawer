# 方案：pixel_drawer 升级 CustomTkinter — 方案与可行性分析

> 对象：本目录上级 [`pixel_drawer`](../)（MC 像素材质编辑器）  
> 现状：Python 3.12 + **CustomTkinter** 壳 + `tk.Canvas` 画布 + Pillow；单文件 PyInstaller；外观用 `set_appearance_mode`（[`theme.py`](../src/theme.py)）  
> 目标：评估并规划迁移到 **CustomTkinter**（已按本文「一期」落地：菜单/右键仍 `tk.Menu`）  
> 日期：2026-12-15  
> 文档位置：`pixel_drawer/docs/`（不在仓库根 `docs/`）

---

## 1. 结论摘要

| 项 | 判断 |
|----|------|
| **总体可行性** | **可行**，建议作为独立小版本改造，不阻塞现有功能 |
| **推荐策略** | **渐进迁移**：先壳层（窗口/按钮/开关/滑块/主题），**保留 `tk.Canvas` 画布核心** |
| **不推荐** | 一次性全量重写；或为「更好看」引入 Qt/Electron（过重） |
| **风险等级** | **中低**（UI 层工作量大，业务逻辑可不动） |
| **预估工期** | 熟悉现状的开发者约 **2～4 人日**（含回归与重打包） |

**一句话**：CustomTkinter 适合升级「外壳 UI + 原生深色主题」；像素编辑的硬核仍应留在 `tk.Canvas` + Pillow，两边可以共存。

---

## 2. 背景与动机

### 2.1 现状痛点

1. **原生 tkinter 观感偏旧**：Windows 上按钮/单选/勾选样式不统一，Radiobutton `indicatoron=False` 等技巧脆弱。  
2. **自研深色主题成本高**：当前用递归 `configure(bg/fg/...)`（`theme.py`）覆盖控件，Windows 系统菜单、部分 Scale/Radiobutton 仍易「漏色」或发灰。  
3. **摸鱼场景需求**：希望一键深色、整体偏黑灰、少刺眼；CustomTkinter 内置 `set_appearance_mode("Dark")` 更贴合。

### 2.2 CustomTkinter 能提供什么

- 现代圆角按钮、开关（`CTkSwitch`）、滑块（`CTkSlider`）、框架、滚动框等。  
- **内置 Light / Dark / System** 外观模式，与现有 `pd_config.json` 的 `dark_mode` 可直接对齐。  
- 仍基于 tkinter，**可与 `tk.Canvas`、`filedialog`、`messagebox` 混用**（这是选型关键）。  
- PyInstaller 有社区实践，可继续打 **onefile**（体积会增大）。

---

## 3. 现状架构与控件盘点

### 3.1 模块职责（迁移时尽量不动的层）

```mermaid
flowchart TB
  subgraph keep [建议保留逻辑层]
    image_io[image_io]
    selection[selection]
    undo[undo]
    tools[tools 事件逻辑]
    pd_config[pd_config]
    constants[constants]
  end
  subgraph ui [需改造的 UI 壳]
    app[app TextureEditorApp]
    canvas_window[canvas_window]
    palette[palette]
    paste_preview[paste_preview]
    theme[theme.py 将收缩或删除]
  end
  subgraph canvas_core [建议继续用 tk.Canvas]
    canvas_widget[canvas_widget 像素缓冲与 NEAREST 显示]
  end
  app --> canvas_window
  app --> palette
  canvas_window --> canvas_widget
  tools --> canvas_widget
  canvas_widget --> image_io
  canvas_widget --> selection
  canvas_widget --> undo
```

### 3.2 控件使用统计（改造面）

| 控件 / API | 出现位置 | CustomTkinter 对应 | 难度 |
|------------|----------|-------------------|------|
| `tk.Tk` | `app.py` | `ctk.CTk` | 低 |
| `tk.Toplevel` | `canvas_window` / `paste_preview` | `ctk.CTkToplevel` | 低～中 |
| `tk.Frame` / `LabelFrame` | 多处 | `CTkFrame` | 低 |
| `tk.Button` | 多处 | `CTkButton` | 低 |
| `tk.Label` | 多处 | `CTkLabel` | 低 |
| `tk.Checkbutton` | 深色、网格 | `CTkCheckBox` 或 `CTkSwitch` | 低 |
| `tk.Radiobutton` | 工具 / 选区 | `CTkSegmentedButton` 或一组 `CTkButton` 模拟 | 中 |
| `tk.Scale` | `palette.py` RGB | `CTkSlider`（0～1 需映射到 0～255） | 中 |
| `ttk.Separator` | 主控台 | `CTkFrame` 细线或省略 | 低 |
| `tk.Menu` | 菜单栏、右键菜单 | **无完美替代**；菜单栏可保留 `tk.Menu`，或改为顶栏按钮；右键可用自定义 `CTk` 弹出框 | **高** |
| `tk.Canvas` | **画布 / 色预览 / 色板格** | **无等价像素编辑组件** → **继续用 `tk.Canvas`** | 关键：不换 |
| `filedialog` / `messagebox` / `simpledialog` | 文件与对话框 | 继续用标准库即可 | 低 |
| `ImageTk.PhotoImage` | 画布刷新 | 仍挂到 `tk.Canvas` | 低 |
| 自研 `theme.apply_theme` | 全局 | 改为 `ctk.set_appearance_mode` + 少量自定义色 | 低（删旧逻辑） |

**结论**：约 70% 壳层可替换；**画布与剪贴板预览渲染路径不必也不应换成 CustomTkinter 控件**。

---

## 4. 技术方案

### 4.1 推荐架构：混合 UI（Hybrid）

```text
CTk / CTkToplevel          ← 窗口与工具栏、调色板、开关
  └── 内嵌 tk.Frame
        └── tk.Canvas      ← 像素编辑（NEAREST、网格、选区描边、幽灵预览）
```

- CustomTkinter 文档与实践允许在 `CTkFrame` 内放置原生 tk 控件。  
- `ToolController` 仍绑定 `canvas_widget.canvas` 的鼠标事件，业务零改或少改。  
- 深色模式：`ctk.set_appearance_mode("Dark"|"Light")`；`pd_config.json` 的 `dark_mode` 继续作为持久化开关。

### 4.2 主题策略

| 现状 | 升级后 |
|------|--------|
| `theme.py` 递归刷 bg/fg | 主路径用 CustomTkinter appearance mode |
| 漏色、菜单不跟主题 | 系统菜单若保留 `tk.Menu`，深色下仍可能偏系统色 → 见 4.3 |
| `dark_mode` 写回 json | 保留；启动时 `set_appearance_mode` |

可选：用 `ctk.set_default_color_theme("dark-blue"|"blue"|"green")` 或自定义主题 JSON，把摸鱼灰黑做成专用 theme 文件（如 `pixel_drawer/src/themes/moeyu.json`），仍放 exe 旁或打包进 onefile。

### 4.3 菜单与右键（最大兼容点）

**方案 A（推荐，工作量小）**

- 主菜单栏继续 `tk.Menu`（接受深色下菜单条偏系统原生）。  
- 剪贴板右键继续 `tk.Menu.tk_popup`（与现逻辑一致）。  

**方案 B（观感统一）**

- 去掉菜单栏，改成主控台顶栏 `CTkButton`（文件/编辑）。  
- 右键弹出小型 `CTkToplevel`（预览 / 粘贴 / 取消），需处理焦点与销毁。  

建议 **一期用 A，二期再视需要上 B**。

### 4.4 工具单选的替代设计

现状：`Radiobutton` + 共享 `StringVar`（主控台绘制工具 + 各窗选区工具）。

升级建议：

- 主控台：`CTkSegmentedButton`（画笔 | 橡皮 | 取色 | 桶）。  
- 画布窗：另一组 `CTkSegmentedButton`（选中 | 取消选中 | 拖放）。  
- 两端通过回调写入同一逻辑 `tool` 状态（可继续用 `StringVar` 或 App 内属性）。

### 4.5 调色板 RGB

- `CTkSlider` 默认多为 0.0～1.0：映射 `int(value * 255)`。  
- 颜色预览小块：可继续 `tk.Canvas` 小矩形，或 `CTkFrame` + `fg_color`。  
- 色板格：保留小 `tk.Canvas` 最省事（点击取色/右键存色逻辑不变）。

### 4.6 打包（onefile）影响

| 项 | 说明 |
|----|------|
| 依赖 | `requirements.txt` 增加 `customtkinter`（建议钉版本，如 `customtkinter>=5.2,<6`） |
| 体积 | 单文件 exe 预计再增加约数 MB～十余 MB（含主题资源） |
| PyInstaller | 可能需 `--collect-all customtkinter` 或等价，避免运行时缺主题文件 |
| Tcl/Tk | CustomTkinter 仍依赖系统/嵌入的 Tk，与现打包方式兼容 |
| 配置 | 继续 `./pd_config.json` 相对 exe；**不**把用户配置打进包内 |

`build_exe.py` 需增加收集参数，并在 README 中注明。

### 4.7 建议实施阶段

| 阶段 | 内容 | 验收 |
|------|------|------|
| **P0** | 引入依赖；`CTk` 替换主窗口与画布 `Toplevel` 壳；appearance mode 接 `dark_mode` | 能开多窗、深浅切换 |
| **P1** | Button/Label/Check/Switch/Slider/Segmented 替换；删掉或空洞化递归 `theme.py` | 主控台+画布窗视觉统一 |
| **P2** | 右键/菜单观感（可选方案 B）；预览窗 `CTkToplevel` | 交互与现版一致 |
| **P3** | onefile 打包参数、体积与启动时间回归；更新 README | `dist/MCTextureEditor.exe` 单文件可用 |

**非目标（本方案不做）**：用 OpenGL/Qt 重做画布；改剪贴板/选区/撤回算法；改模组 Java 侧。

---

## 5. 可行性分析

### 5.1 技术可行性 — **高**

- CustomTkinter 与 `tk.Canvas`、Pillow、`ImageTk` 混用是成熟路径。  
- 现有分层已把「像素缓冲 / 工具逻辑」与「窗口壳」分开，利于只改壳。  
- 配置与打包模型（exe 旁 json）无需推倒。

### 5.2 功能回归风险 — **中低**

| 风险 | 影响 | 缓解 |
|------|------|------|
| `CTkToplevel` 与主窗焦点、关闭协议 | 多画布/预览窗异常 | 显式 `protocol`、`transient`、焦点测试清单 |
| SegmentedButton 与跨窗工具同步 | 工具状态错乱 | 单一 App 级 `set_tool` 入口 |
| Slider 浮点精度 | RGB 差 1 | 四舍五入并在松手时写回 |
| 打包漏资源 | 运行白屏/缺主题 | `--collect-all customtkinter` + 干净机冒烟 |
| 菜单深色不一致 | 观感瑕疵 | 一期接受；或去菜单栏 |

### 5.3 性能 — **可接受**

- CustomTkinter 控件绘制略重于原生 tk，但本工具控件数量少（主控台 + 数个画布窗工具条）。  
- 热点仍在 `canvas_widget.refresh`（NEAREST 缩放与描边）；**不因 CTk 显著变慢**。  
- 注意：不要对每帧像素画布改用 CTk 重绘。

### 5.4 维护与依赖 — **中**

- 新增第三方依赖：需锁定版本、关注 CustomTkinter 对 Tk 版本的要求。  
- 删除大量手写主题代码后，**深色维护成本下降**。  
- 团队需接受「混合 tk + ctk」文档约定，避免有人把 Canvas 强行 CTk 化。

### 5.5 替代方案对比

| 方案 | 优点 | 缺点 | 结论 |
|------|------|------|------|
| **CustomTkinter（推荐）** | 改动面可控、深色原生、仍可 onefile | 菜单弱、多一依赖 | **采用** |
| 继续自研 theme.py | 零新依赖 | 深色永远半吊子 | 仅作过渡 |
| PyQt / PySide | 控件强、主题强 | 体积大、API 重写面大、与现结构差远 | 不建议 |
| Dear PyGui / 其它 | 好看 | Canvas/像素工作流不匹配 | 不建议 |
| Web（本地浏览器） | UI 现代 | 重写 + 分发模型变 | 过重 |

### 5.6 与「摸鱼深色」目标匹配度

- CustomTkinter Dark 模式可快速达到「整窗发黑」；比递归刷 tk 属性更稳。  
- 画布棋盘格仍可用现有亮/暗灰像素表示透明（与外壳深色无关）；可选后续把棋盘对比度做成配置项。  
- **不替代** 系统任务栏/Alt-Tab 图标识别；摸鱼仍主要靠窗口配色，而非隐身。

---

## 6. 工作量与依赖变更

### 6.1 预估

| 工作项 | 人日 |
|--------|------|
| 依赖与工程骨架（CTk 主窗跑通） | 0.5 |
| app / canvas_window / paste_preview 壳迁移 | 1～1.5 |
| palette 滑块与色板 | 0.5 |
| 主题与 `pd_config` 对接、删除旧 theme 路径 | 0.5 |
| 打包参数与回归（多窗、剪贴板、预览、深色） | 0.5～1 |
| **合计** | **约 2～4** |

### 6.2 依赖

```text
# requirements.txt 预期
Pillow>=10.0.0
customtkinter>=5.2,<6
```

venv：`pixel_drawer/src/.venv` 中 `pip install customtkinter`。

---

## 7. 决策建议

1. **批准「渐进混合迁移」**：CustomTkinter 做壳，`tk.Canvas` 做画布。  
2. **一期保留 `tk.Menu`**，优先交付深色与控件观感。  
3. **明确非目标**：不重写选区/剪贴板/撤回；不换 GUI 框架全家桶。  
4. 实施时另开提交/PR；完成后更新 [`README.md`](../README.md) 与 `build_exe.py`。（一期改造已完成）

---

## 8. 附录：关键文件清单（改造时）

| 文件 | 动作 |
|------|------|
| `src/app.py` | `Tk`→`CTk`；控件替换；appearance mode |
| `src/canvas_window.py` | `Toplevel`→`CTkToplevel`；工具条 CTk 化 |
| `src/paste_preview.py` | 壳 CTk；内部显示仍可用 Canvas |
| `src/palette.py` | Slider/Label/Frame CTk 化 |
| `src/canvas_widget.py` | **基本不动**（仍 `tk.Frame`+`tk.Canvas`） |
| `src/tools.py` | **基本不动** |
| `src/theme.py` | 删减为薄封装或删除 |
| `src/pd_config.py` / `main.py` | 启动时 `set_appearance_mode` |
| `build_exe.py` / `requirements.txt` / `README.md` | 依赖与打包 |

---

## 9. 参考

- CustomTkinter 文档：Appearance mode、CTkToplevel、与 tkinter 混用说明  
- 本工具说明：[`README.md`](../README.md)、[`src/theme.py`](../src/theme.py)
