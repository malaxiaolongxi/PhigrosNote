# PhigrosNote

一个 Phigros 风格的**判定键摆盘小工具**：在黑色画布上摆放 Tap / Drag / Flick 判定键，同一水平线自动切换为「双押提示」样式，支持拖动、等比缩放、点击音效与击打特效，可导入官方皮肤资源包。

> 仅用于学习、制谱示意、视频封面与整活，非游戏本体。素材版权归 Pigeon Games 所有。

## 功能

- **三种判定键**：Tap / Drag / Flick，单次批量添加 1–10 个，总量不限
- **双押提示**：按键按可见横条中轴判定同一水平线，自动切换带黄边的双押贴图
- **摆放方式**：同一位置 / 随机分布（自动避让重叠）
- **编辑模式**：拖动移动、右下白点斜向等比缩放（0.4×–3×）
- **点击反馈**：按键音效 + 30 帧击打特效，特效可设为黄 / 蓝 / 随机，可切换显示在按键前 / 后
- **点击后删除**：可选打完即移除，方便做连打演示
- **资源包**：支持导入 PhiPack 格式的 ZIP 或文件夹，自动读取 `info.yml` 的 `hitFx` 网格切帧
- **窗口**：1440×810（16:9），DPI 感知、自动居中，F11 全屏

## 运行

```bash
pip install pygame pillow
python src/PhigrosNote.py
```

## 打包

```bash
cd src
python -m PyInstaller --noconfirm PhigrosNote.spec
```

生成的 exe 会读取同目录下的 `Assets/`（外置素材，不打包进 exe）。

## 目录结构

```
PhigrosNote/
├─ PhigrosNote.exe          # 已打包程序
├─ Assets/                  # 外置素材
│  ├─ Tap.png / TapHL.png   # 普通 / 双押提示
│  ├─ Drag.png / DragHL.png
│  ├─ Flick.png / FlickHL.png
│  ├─ Hold.png / HoldHL.png
│  ├─ Audio/                # 音效
│  ├─ FX/                   # 击打特效图集
│  ├─ Packs/                # 导入的资源包
│  └─ icon.png              # 窗口图标
└─ src/
   ├─ PhigrosNote.py        # 主程序
   ├─ test_logic.py         # 逻辑测试（35 项）
   ├─ test_bug_panel_hover.py
   ├─ PhigrosNote.spec      # PyInstaller 配置
   └─ icon.ico              # exe 图标
```

## 测试

```bash
cd src
python -m unittest test_logic test_bug_panel_hover -q
```

## 版本

见 [CHANGELOG.md](CHANGELOG.md)。

## 素材与致谢

- 判定键、音效、特效：Phigros 官方素材（Pigeon Games），资源包格式参考社区 PhiPack
- 图标：Phigros 2.0 前的 phi 标志（金色菱形 4p）
- 本项目与 Pigeon Games 无关，仅供学习交流，请勿商用
