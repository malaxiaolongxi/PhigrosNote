# PhigrosNote (English attached below)

一个 Phigros 风格的**判定键摆盘与音效演示工具**：在画布上摆放 Tap / Drag / Flick 判定键与可自由编辑的判定线，同一水平线自动切换为「双押提示」样式，支持拖动、等比缩放、真实判定音效、击打特效、自定义资源包与自定义背景。

> 仅用于学习、制谱示意、视频封面与整活，非游戏本体。内置默认素材版权归 Pigeon Games 所有。

## 功能一览

### 判定键
- **三种按键**：Tap / Drag / Flick，单次批量添加 1–10 个，总量不限
- **双押提示**：以按键可见横条中轴判定同一水平线（容差 12px），自动切换带黄边的双押贴图，高亮中心对齐视觉轴而非图片边界
- **摆放方式**：同一位置 / 随机分布（整窗可用区自动避让重叠，拥挤时均匀分散，不再挤在右侧一条带）
- **编辑模式**：拖动移动、右下白色圆点斜向等比缩放（0.4×–3×），从原始分辨率贴图重采样，放大不糊
- **命中判定**（编辑模式下不触发）：
  - Tap：在键上点击一次触发一次
  - Drag：鼠标按下状态下经过按键持续触发（0.08 秒限频）
  - Flick：按住向任意方向滑动才触发，一次按下可连续多次滑动；停住约 0.12 秒或反向划动（夹角 >120°）算新的一次滑动

### 判定线
- **添加**：添加面板「判定线」区选黄 / 蓝 / 白三色后点「添加判定线」；默认放在画面底部附近（原版判定线位置），多条自动上下错开；判定线默认**无限长**（长度远大于窗口对角线，任意旋转角度甚至对角线摆放都超出屏幕很多）
- **绘制**：复刻 Phigros 原版判定线——纯色实心细长条（无圆角、无发光、无高光），颜色取原版 FC/AP 指示色：黄 `#FEFFA9`、蓝 `#A2EEFF`、白 `#FFFFFF`；画在按键下层，粗细 = 矩形高度；无限长线段按当前角度裁剪到窗口绘制
- **编辑**（编辑模式下每根线独立操作，手柄随线一起旋转；**已移除左右改长度手柄**，长度恒为无限长）：
  - 上 / 下白点：拖动只改粗细（2～64px），对侧一边固定
  - 橙点：360° 旋转，线方向跟随鼠标
  - 红点：单独删除该线；拖动线身可移动（中心自动夹在窗口内）
  - 删除 / 旋转手柄位于线中心两侧固定偏移处；线靠近窗口边缘时整组手柄平移回窗口内，避免重叠点不到

### 视觉与反馈
- **击打特效**：30 帧特效图集，颜色可选黄 / 蓝 / 随机，层级可切「按键后方 / 按键前方」，可选击打后删除按键（Tap / Drag / Flick 全部生效）
- **开发者模式**：3 秒内连点「添加」面板的数量框 10 次开启（无可见按钮）；开启后设置面板才出现「关闭开发者模式」按钮，并弹出独立 Windows 调试窗口（900×720，长文本完整折行不省略），含当前图信息、缓存命中、蒙版 HSV、按键统计、FPS 与带时间戳的实时日志；关闭调试窗口即退出开发者模式，普通界面不受影响
- **编辑模式**：设置 →「编辑」后，拖按键移动、右下白点等比缩放、顶部橙点 360° 无限旋转、左上红点单独删除该键；判定线支持拖动、上下白点调粗细、橙点旋转与红点删除（长度无限，不可拉长）
- **绿色提示**：各浮窗底部操作提示自动换行、2 秒后淡出，不再超出边框；灰色操作提示同样按宽度折行，浮窗高度按内容自适应（内容放得下就紧凑，提示换行或状态出现时才加高，消失后自动收紧）
- **自定义背景**：本地图片（Windows 原生对话框，支持 png/jpg/bmp/webp）、六种适应模式（填充 / 适应 / 拉伸 / 平铺 / 居中 / 跨区）、颜色蒙版（色号输入 + **亮度 / 饱和度 / 颜色三滑条** + 默认按钮，双向同步）、真毛玻璃（PIL 高斯模糊 + 提亮提饱和，强度精度 0.01）、六个滑块（亮度 / 饱和度 / 颜色 / 蒙版不透明度 / 毛玻璃强度 / 背景不透明度）
  - 色号支持 6 位（如 `1E90FF`）与 3 位简写（如 `abc` → `#AABBCC`）；按物理键码录入大写字母 / 数字，符号不键入，中文输入法下也能一次按下即录入
  - 点击输入框保留当前色号，首次按键直接覆盖；输入 / 应用后三条滑条同步定位
  - 「默认」按钮把色号与三条颜色滑条一并切到默认背景色 `#000000`
- **配置持久化**：背景与蒙版写入 `Assets/bg_config.json`，下次启动自动恢复；图片被移走时静默回退纯黑

### 资源包
- 支持 PhiPack / respack 格式的 **ZIP 或文件夹**，一键同步音效、按键贴图、特效、粒子
- 自动读取 `info.yml` 的 `hitFx` 网格切帧（如 `[8,8]` = 64 帧）
- 未导入时显示「默认」，随时可切回

### 窗口
- 1440×810（16:9），DPI 感知、自动居中；F11 全屏（按桌面分辨率等比缩放逻辑画面，不切换显示器模式，按住 F11 不连发、不再闪动）
- 三块独立浮窗：设置 / 添加 / 背景，均为悬停浮出 + 点击常驻，关闭（×）播返回音效
- 所有按钮、圆点、面板边框统一抗锯齿渲染，中文用显式微软雅黑 TTF、拉丁与数字用 Saira Bold，3× 超采样混合渲染，清晰锐利

## 运行

```bash
pip install pygame pillow
python src/PhigrosNote.py
```

首次运行请在同目录准备 `Assets/` 素材文件夹（见下方目录结构）。

## 打包

```bash
cd src
python -m PyInstaller --noconfirm PhigrosNote.spec
```

生成的 exe 会读取同目录下的 `Assets/`（**外置素材，不打包进 exe**）：首次运行时从 exe 内置资源释放 `Assets/` 到 exe 所在目录，之后不再覆盖已有文件。下载解压即玩，无需安装 Python。

## 安装程序

```bash
python installer/build.py
```

需先把编译好的 `PhigrosNote.exe` 放在仓库根目录，产物为 `PhigrosNote-Setup.exe`。双击运行后可选择任意目录安装，一并安装 `PhigrosNote.exe`、`Assets/`（判定键贴图 / 音效 / 特效）、`scripts/fonts/`（Saira Bold 字体）、`README.md` 与 `CHANGELOG.md`；可选创建桌面快捷方式与安装完成后启动。覆盖安装会保留已有资源包（`Assets/Packs/`）与背景配置。也支持静默安装：

```bash
PhigrosNote-Setup.exe --silent --dir "D://Games//PhigrosNote" [--no-shortcut] [--launch]
```

## 目录结构

```
PhigrosNote/
├─ PhigrosNote.exe          # 已打包程序（便携版）
├─ PhigrosNote-Setup.exe    # 图形安装程序（自选目录，一并安装主体 / 素材 / README）
├─ PhigrosNote.zip          # 便携压缩包：PhigrosNote/PhigrosNote.exe + README.md
├─ CHANGELOG.md             # 各版本更新记录
├─ Assets/                  # 外置素材
│  ├─ Tap.png / TapHL.png   # 普通 / 双押提示
│  ├─ Drag.png / DragHL.png
│  ├─ Flick.png / FlickHL.png
│  ├─ Hold.png / HoldHL.png
│  ├─ Audio/                # 音效
│  ├─ FX/                   # 击打特效图集
│  ├─ Packs/                # 导入的资源包
│  ├─ bg_config.json        # 背景配置（运行时生成）
│  └─ icon.png              # 窗口图标
├─ scripts/fonts/
│  └─ Saira-Variable.ttf    # 拉丁字符 / 数字字体（Saira Bold）
├─ installer/
│  ├─ setup.py              # 安装界面与安装逻辑（支持 --silent 静默安装）
│  ├─ build.py              # 构建脚本：暂存发布文件并打包
│  └─ PhigrosNoteSetup.spec # PyInstaller 配置
└─ src/
   ├─ PhigrosNote.py        # 主程序
   ├─ test_logic.py         # 逻辑回归测试（82 项）
   ├─ test_bug_panel_hover.py
   ├─ PhigrosNote.spec      # PyInstaller 配置
   └─ icon.ico              # exe 图标
```

## 快捷键

| 键 | 功能 |
|---|---|
| F11 | 切换窗口 / 全屏 |
| 回车（在色号输入框内） | 应用色号蒙版（6 位 / 3 位简写） |

## 测试

```bash
cd src
python -m unittest test_logic test_bug_panel_hover -q
```

## 版本与下载

- 完整更新记录见 [CHANGELOG.md](CHANGELOG.md)
- GitHub Releases：每个版本提供便携包 `PhigrosNote.zip`（含 `README.md`），最新版另附图形安装程序 `PhigrosNote-Setup.exe`（自选目录安装）：https://github.com/malaxiaolongxi/PhigrosNote/releases
- 最新版直链：https://github.com/malaxiaolongxi/PhigrosNote/releases/latest

## 素材与致谢

- 判定键、音效、特效：Phigros 官方素材（Pigeon Games），版权归原权利人所有
- 窗口 / exe / 任务栏图标：Phigros 2.0 前的 phi 标志
- 毛玻璃效果参考开源实现 `pygame-PIL-Based-Gaussian-Blur`（PIL `ImageFilter.GaussianBlur` + `ImageEnhance`）
- 本项目与 Pigeon Games 无关，仅供学习交流，请勿商用

---

# PhigrosNote (English)

A **Phigros-style note placement and hit-sound demo tool**: place Tap / Drag / Flick notes and freely editable judgment lines on the canvas; notes on the same horizontal line automatically switch to the "simultaneous hit" style; supports dragging, proportional scaling, real hit sounds, hit effects, custom resource packs and custom backgrounds.

> For study, chart mockups, video covers and fun only — not the game itself. Bundled default assets are copyrighted by Pigeon Games.

## Features

### Notes
- **Three kinds of notes**: Tap / Drag / Flick; add 1–10 per batch, unlimited total
- **Simultaneous-hit hint**: detects notes on the same horizontal line by the center axis of the visible bar (12px tolerance) and automatically switches to the yellow-edged simultaneous-hit texture; the highlight center aligns to the visual axis rather than the image bounds
- **Placement**: same position / random distribution (automatically avoids overlap across the whole usable window, spreads evenly when crowded, no longer huddled in a strip on the right)
- **Edit mode**: drag to move, drag the bottom-right white dot to scale diagonally and proportionally (0.4×–3×); resamples from the original full-resolution texture so enlarged notes stay sharp
- **Hit detection** (disabled in edit mode):
  - Tap: one click on the note triggers one hit
  - Drag: triggers continuously while the mouse button is held and moves over the note (0.08s rate limit)
  - Flick: requires holding and sliding in any direction; multiple slides per press; pausing for ~0.12s or reversing (angle >120°) counts as a new slide

### Judgment lines
- **Add**: in the Add panel's "Judgment line" section choose yellow / blue / white, then click "Add judgment line"; new lines appear near the bottom (matching the original line's placement) and cascade vertically when there are several; lines are **infinitely long** by default (far longer than the window diagonal, so any rotation — even diagonal — extends well beyond the screen)
- **Rendering**: faithful to the original Phigros judgment line — a flat, solid bar with no rounding, glow or highlight; colors use the original FC/AP indicator palette: yellow `#FEFFA9`, blue `#A2EEFF`, white `#FFFFFF`; drawn beneath notes with thickness equal to the rect height; the infinite line is clipped to the window at its current angle
- **Edit** (each line is edited independently in edit mode; handles rotate with the line; **left / right length handles removed**, length is always infinite):
  - Top / bottom white dots: drag to change thickness only (2–64px), the opposite edge stays anchored
  - Orange dot: 360° rotation, line direction follows the mouse
  - Red dot: delete that line; drag the line body to move it (center clamped inside the window)
  - Delete / rotate handles sit at fixed offsets from the line center; when the line nears a window edge the whole handle group shifts back inside so handles never overlap or become unclickable

### Visuals & feedback
- **Hit effects**: 30-frame effect atlas; color yellow / blue / random; layer behind / in front of notes; optional delete-on-hit (works for Tap / Drag / Flick)
- **Developer mode**: tap the count box in the "Add" panel 10 times within 3 seconds to toggle (no visible button); once enabled, the settings panel shows a "Disable developer mode" button and an independent Windows debug window opens (900×720, long text fully wrapped without ellipsis) showing current image info, cache hits, mask HSV, note statistics, FPS and a timestamped live log; closing the debug window exits developer mode, and the normal UI is unaffected
- **Edit mode**: Settings → "Edit", then drag notes to move, drag the bottom-right white dot to scale proportionally, drag the top orange dot to rotate 360° endlessly, click the top-left red dot to delete that note; judgment lines support dragging, top / bottom white-dot thickness resizing, orange-dot rotation and red-dot deletion (infinite length, no length resizing)
- **Green status hints**: bottom hints of every panel wrap automatically and fade out after 2 seconds, never overflowing the border; gray operation hints wrap by width too, and panel height adapts to content (compact when it fits, grows only when hints wrap or a status appears, shrinks back when it disappears)
- **Custom background**: local image (native Windows dialog; png/jpg/bmp/webp), six fit modes (fill / fit / stretch / tile / center / span), color mask (hex input + **brightness / saturation / hue sliders** + default button, two-way sync), real frosted glass (PIL Gaussian blur + brightness/saturation boost, 0.01 intensity precision), six sliders (brightness / saturation / hue / mask opacity / blur strength / background opacity)
  - Hex accepts 6 digits (e.g. `1E90FF`) and 3-digit shorthand (e.g. `abc` → `#AABBCC`); uses physical key codes for uppercase letters and digits, symbols are ignored, so a single press works even with a Chinese IME
  - Clicking the input keeps the current hex; the first key press overwrites it directly; after input or apply, the three sliders sync to the color
  - The "Default" button resets the hex and all three color sliders to the default background color `#000000`
- **Config persistence**: background and mask are saved to `Assets/bg_config.json` and restored on the next launch; if the image is moved away, it silently falls back to pure black

### Resource packs
- Supports PhiPack / respack **ZIP or folder**; one-click sync of sounds, note textures, effects and particles
- Reads `hitFx` grid slicing from `info.yml` (e.g. `[8,8]` = 64 frames)
- Shows "Default" when no pack is imported; switch back anytime

### Window
- 1440×810 (16:9), DPI aware, auto-centered; F11 fullscreen (the logical canvas is scaled proportionally to the desktop resolution without changing display modes; holding F11 no longer auto-repeats, fixing the flicker)
- Three independent floating panels: Settings / Add / Background — hover to show, click to pin; closing (×) plays a back sound
- All buttons, dots and panel borders are anti-aliased; Chinese text uses an explicit Microsoft YaHei TTF and Latin / digits use Saira Bold, mixed at 3× supersampling for crisp rendering

## Run

```bash
pip install pygame pillow
python src/PhigrosNote.py
```

For the first run, prepare the `Assets/` folder next to the script (see the directory structure below).

## Build

```bash
cd src
python -m PyInstaller --noconfirm PhigrosNote.spec
```

The generated exe reads `Assets/` from its own directory (**external assets, not packed into the exe**): on first run, the built-in resources are extracted to the exe directory as `Assets/`, and existing files are never overwritten afterwards. Download, unzip and play — no Python installation required.

## Installer

```bash
python installer/build.py
```

Put the compiled `PhigrosNote.exe` in the repository root first; the output is `PhigrosNote-Setup.exe`. Double-click it to pick any install folder: it installs `PhigrosNote.exe`, `Assets/` (note textures / sounds / hit effects), `scripts/fonts/` (Saira Bold), `README.md` and `CHANGELOG.md`, with optional desktop shortcut and launch-after-install. Reinstalling keeps existing resource packs (`Assets/Packs/`) and background config. Silent install is also supported:

```bash
PhigrosNote-Setup.exe --silent --dir "D://Games//PhigrosNote" [--no-shortcut] [--launch]
```

## Directory structure

```
PhigrosNote/
├─ PhigrosNote.exe          # Built program (portable)
├─ PhigrosNote-Setup.exe    # Graphical installer (pick a folder; installs app / assets / README)
├─ PhigrosNote.zip          # Portable archive: PhigrosNote/PhigrosNote.exe + README.md
├─ CHANGELOG.md             # Release notes for every version
├─ Assets/                  # External assets
│  ├─ Tap.png / TapHL.png   # Normal / simultaneous-hit hint
│  ├─ Drag.png / DragHL.png
│  ├─ Flick.png / FlickHL.png
│  ├─ Hold.png / HoldHL.png
│  ├─ Audio/                # Sound effects
│  ├─ FX/                   # Hit effect atlases
│  ├─ Packs/                # Imported resource packs
│  ├─ bg_config.json        # Background config (generated at runtime)
│  └─ icon.png              # Window icon
├─ scripts/fonts/
│  └─ Saira-Variable.ttf    # Latin / numeric font (Saira Bold)
├─ installer/
│  ├─ setup.py              # Installer UI and logic (supports --silent)
│  ├─ build.py              # Build script: stage release files and package
│  └─ PhigrosNoteSetup.spec # PyInstaller configuration
└─ src/
   ├─ PhigrosNote.py        # Main program
   ├─ test_logic.py         # Logic regression tests (82 cases)
   ├─ test_bug_panel_hover.py
   ├─ PhigrosNote.spec      # PyInstaller configuration
   └─ icon.ico              # exe icon
```

## Shortcuts

| Key | Action |
|---|---|
| F11 | Toggle window / fullscreen |
| Enter (in the hex input) | Apply the color mask (6-digit / 3-digit shorthand) |

## Tests

```bash
cd src
python -m unittest test_logic test_bug_panel_hover -q
```

## Versions & downloads

- Full changelog: [CHANGELOG.md](CHANGELOG.md)
- GitHub Releases: every version ships the portable archive `PhigrosNote.zip` (now including `README.md`); the latest also provides the graphical installer `PhigrosNote-Setup.exe` (choose your install folder): https://github.com/malaxiaolongxi/PhigrosNote/releases
- Latest release: https://github.com/malaxiaolongxi/PhigrosNote/releases/latest

## Assets & credits

- Notes, sounds, effects: official Phigros assets (Pigeon Games); copyright belongs to the original rights holders
- Window / exe / taskbar icon: the phi mark from before Phigros 2.0
- Frosted glass references the open-source `pygame-PIL-Based-Gaussian-Blur` (PIL `ImageFilter.GaussianBlur` + `ImageEnhance`)
- This project is not affiliated with Pigeon Games; for study and exchange only, please do not use commercially
