# PhigrosNote

**Phigros 风格判定键摆盘工具**（Tap/Drag/Flick 双押提示、击打特效、资源包导入）

一个 Phigros 风格的**判定键摆盘与音效演示工具**：在画布上摆放 Tap / Drag / Flick 判定键，同一水平线自动切换为「双押提示」样式，支持拖动、等比缩放、真实判定音效、击打特效、自定义资源包与自定义背景。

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

### 视觉与反馈
- **击打特效**：30 帧特效图集，颜色可选黄 / 蓝 / 随机，层级可切「按键后方 / 按键前方」，可选击打后删除按键（Tap / Drag / Flick 全部生效）
- **开发者模式**：3 秒内连点「添加」面板的数量框 10 次开启（无可见按钮）；开启后设置面板才出现「关闭开发者模式」按钮，并弹出独立 Windows 调试窗口（900×720，长文本完整折行不省略），含当前图信息、缓存命中、蒙版 HSV、按键统计、FPS 与带时间戳的实时日志；关闭调试窗口即退出开发者模式，普通界面不受影响
- **编辑模式**：设置 →「编辑」后，拖按键移动、右下白点等比缩放、顶部橙点 360° 无限旋转、左上红点单独删除该键
- **绿色提示**：各浮窗底部操作提示自动换行、2 秒后淡出，不再超出边框；灰色操作提示同样按宽度折行，浮窗高度按内容自适应（内容放得下就紧凑，提示换行或状态出现时才加高，消失后自动收紧）
- **自定义背景**：本地图片（Windows 原生对话框，支持 png/jpg/bmp/webp）、六种适应模式（填充 / 适应 / 拉伸 / 平铺 / 居中 / 跨区）、颜色蒙版（色号输入 + **亮度 / 饱和度 / 颜色三滑条** + 默认按钮，双向同步）、真毛玻璃（PIL 高斯模糊 + 提亮提饱和，强度精度 0.01）、六个滑块（亮度 / 饱和度 / 颜色 / 蒙版不透明度 / 毛玻璃强度 / 背景不透明度）
  - 色号支持 6 位（如 `1E90FF`）与 3 位简写（如 `abc` → `#AABBCC`）；按物理键码录入大写字母 / 数字，符号不键入，中文输入法下也能一次按下即录入
  - 点击输入框保留当前色号，首次按键直接覆盖；输入 / 应用后三条滑条同步定位
  - 「默认」按钮把色号与三条颜色滑条一并切到默认背景色 `#2693FF`
- **配置持久化**：背景与蒙版写入 `Assets/bg_config.json`，下次启动自动恢复；图片被移走时静默回退纯黑

### 资源包
- 支持 PhiPack / respack 格式的 **ZIP 或文件夹**，一键同步音效、按键贴图、特效、粒子
- 自动读取 `info.yml` 的 `hitFx` 网格切帧（如 `[8,8]` = 64 帧）
- 未导入时显示「默认」，随时可切回

### 窗口
- 1440×810（16:9），DPI 感知、自动居中，F11 全屏
- 三块独立浮窗：设置 / 添加 / 背景，均为悬停浮出 + 点击常驻，关闭（×）播返回音效
- 所有按钮、圆点、面板边框统一抗锯齿渲染，文字用显式微软雅黑 TTF，清晰锐利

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

## 目录结构

```
PhigrosNote/
├─ PhigrosNote.exe          # 已打包程序（便携版）
├─ PhigrosNote.zip          # 便携压缩包：PhigrosNote/PhigrosNote.exe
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
└─ src/
   ├─ PhigrosNote.py        # 主程序
   ├─ test_logic.py         # 逻辑回归测试（65 项）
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
- GitHub Releases（含各版本便携包）：https://github.com/malaxiaolongxi/PhigrosNote/releases
- 最新版直链：https://github.com/malaxiaolongxi/PhigrosNote/releases/latest

## 素材与致谢

- 判定键、音效、特效：Phigros 官方素材（Pigeon Games），版权归原权利人所有
- 窗口 / exe / 任务栏图标：Phigros 2.0 前的 phi 标志
- 毛玻璃效果参考开源实现 `pygame-PIL-Based-Gaussian-Blur`（PIL `ImageFilter.GaussianBlur` + `ImageEnhance`）
- 本项目与 Pigeon Games 无关，仅供学习交流，请勿商用
