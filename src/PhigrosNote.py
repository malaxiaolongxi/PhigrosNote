"""PhigrosNote - 判定键布局与双押提示小工具 (pygame)"""
from __future__ import annotations

import colorsys
import json
import math
import os
import random
import re
import shutil
import sys
import time
import zipfile

import pygame
import pygame.gfxdraw

try:    # Pillow 用于文字混合渲染（Saira Bold 可变字重轴）与高质量缩放；缺失则优雅降级
    from PIL import Image, ImageDraw, ImageFont
except Exception:
    Image = ImageDraw = ImageFont = None

# ---------- 抗锯齿绘制原语 ----------
# pygame.draw.* 默认不开抗锯齿，放大/小圆点会出现明显锯齿。
# 统一走这里：填充与描边画在同一张 4x 离屏 Surface 上，一次性 smoothscale 缩回。
# 关键：填充和描边必须同图绘制 + 同一次重采样，否则两次缩放的边缘 alpha 对不齐，
# 会出现描边断续/虚边（v0.20 的 bug）。
_AA_FACTOR = 4
_aa_cache: dict = {}


def _aa_round_surf(w: int, h: int, r: int, fill, outline, width: int):
    key = (w, h, r, fill, outline, width)
    surf = _aa_cache.get(key)
    if surf is not None:
        return surf
    S = _AA_FACTOR
    big = pygame.Surface((w * S, h * S), pygame.SRCALPHA)
    br = max(0, min(r * S, (w * S) // 2, (h * S) // 2))
    ow = max(1, width * S)
    if outline is not None and width > 0:
        # 先整块画描边色（外圈），再内缩画填充色（或挖空），描边宽度实打实 ow 像素
        pygame.draw.rect(big, outline, (0, 0, w * S, h * S), border_radius=br)
        inset = pygame.Rect(ow, ow, max(0, w * S - 2 * ow), max(0, h * S - 2 * ow))
        # fill=None 表示只要描边：用全透明色把内部直接擦成空洞（pygame.draw 不混合、直接写像素）
        pygame.draw.rect(big, fill if fill is not None else (0, 0, 0, 0), inset,
                         border_radius=max(0, br - ow))
    elif fill is not None:
        pygame.draw.rect(big, fill, (0, 0, w * S, h * S), border_radius=br)
    surf = pygame.transform.smoothscale(big, (w, h))
    _aa_cache[key] = surf
    return surf


def aa_round_box(screen, fill, outline, rect, radius: int, width: int = 1):
    """抗锯齿圆角矩形：填充 + 描边一次绘制，边缘连续。fill/outline 可单独为 None。"""
    x, y, w, h = [int(v) for v in rect]
    if w <= 0 or h <= 0:
        return
    r = max(0, min(int(radius), w // 2, h // 2))
    screen.blit(_aa_round_surf(w, h, r, fill, outline, width), (x, y))


def aa_round_rect(screen, color, rect, radius: int, width: int = 0):
    """兼容旧调用：width=0 纯填充，否则纯描边。成对调用请改用 aa_round_box。"""
    aa_round_box(screen, color if width <= 0 else None,
                 color if width > 0 else None, rect, radius, width)


def _aa_circle_surf(radius: int, fill, outline, width: int):
    d = radius * 2 + 4
    key = ("circle", d, fill, outline, width)
    surf = _aa_cache.get(key)
    if surf is not None:
        return surf
    S = _AA_FACTOR
    big = pygame.Surface((d * S, d * S), pygame.SRCALPHA)
    c = (d * S) // 2
    r = radius * S
    ow = max(1, width * S)
    if outline is not None and width > 0:
        pygame.draw.circle(big, outline, (c, c), r)
        # fill=None 表示只要圆环：把内部擦成透明空洞
        pygame.draw.circle(big, fill if fill is not None else (0, 0, 0, 0),
                           (c, c), max(0, r - ow))
    elif fill is not None:
        pygame.draw.circle(big, fill, (c, c), r)
    surf = pygame.transform.smoothscale(big, (d, d))
    _aa_cache[key] = surf
    return surf


def aa_circle_box(screen, fill, outline, center, radius: int, width: int = 1):
    """抗锯齿圆：填充 + 描边一次绘制。"""
    radius = max(1, int(radius))
    surf = _aa_circle_surf(radius, fill, outline, width)
    d = surf.get_width()
    screen.blit(surf, (int(center[0]) - d // 2, int(center[1]) - d // 2))


def aa_circle(screen, color, center, radius: int, width: int = 0):
    aa_circle_box(screen, color if width <= 0 else None,
                  color if width > 0 else None, center, radius, width)


def aa_text(screen, font, text, color, center=None, topleft=None):
    """文字保持原生抗锯齿渲染；仅提供统一的对齐入口。"""
    label = font.render(text, True, color)
    if center is not None:
        screen.blit(label, label.get_rect(center=center))
    elif topleft is not None:
        screen.blit(label, topleft)
    return label


# ---------- 常量 / 可调参数 ----------
WINDOW_W, WINDOW_H = 1440, 810   # 16:9，窗口含标题栏后仍完整落在 1080p 屏幕内
BG_COLOR = (0, 0, 0)
KEY_WIDTH = 220                 # 判定键默认显示宽度(px)，高度按原图比例
PHIGROS_NOTE_PX = 989           # 原版 Note 贴图宽度（noteScaleRatio 的基准）
SAME_LINE_TOL = 12              # 同水平线判定容差(px)，以垂直中心为准
MAX_BATCH = 10                  # 单次批量添加上限（总量不限制）
DRAG_REPEAT_INTERVAL = 0.08     # 按住经过 Drag 的重复触发间隔(秒)
FLICK_MOVE_THRESHOLD = 5        # Flick 判定为「滑动」的最小位移(px)，纯点击不触发
FLICK_RESET_PAUSE = 0.12        # 一次滑动结束后停顿多久算「新的一次滑动」(秒)
FLICK_TURN_DOT = -0.5           # 方向反转阈值：夹角 >120° 视为新的一次滑动
MIN_SCALE, MAX_SCALE = 0.4, 3.0 # 缩放范围
ASSET_DIR = "Assets"            # 游戏目录下的素材目录（外置，不打包进 exe）
AUDIO_DIR = os.path.join(ASSET_DIR, "Audio")
PANEL_X, PANEL_Y = 20, 62
PANEL_W, PANEL_H = 310, 580
SETTINGS_BTN = pygame.Rect(20, 16, 90, 34)
ADD_BTN = pygame.Rect(120, 16, 90, 34)
BG_BTN = pygame.Rect(220, 16, 90, 34)
PLAY_AREA = pygame.Rect(340, 90, WINDOW_W - 360, WINDOW_H - 130)
# 随机分布用整窗可用区：PLAY_AREA 只用于“同一位置”居中，随机时左侧也应能落键
RANDOM_AREA = pygame.Rect(8, 80, WINDOW_W - 16, WINDOW_H - 96)
KINDS = ("Tap", "Drag", "Flick")
FILES = {
    # 内置默认素材；导入资源包后由包内同名/官皮命名文件覆盖。
    "Tap":   ("Tap.png",   "TapHL.png"),
    "Drag":  ("Drag.png",  "DragHL.png"),
    "Flick": ("Flick.png", "FlickHL.png"),
    "Hold":  ("Hold.png",  "HoldHL.png"),
}
# 官皮资源包（PhiPack 等 respack 格式）使用的命名。
PACK_FILES = {
    "Tap":   ("click.png", "click_mh.png"),
    "Drag":  ("drag.png",  "drag_mh.png"),
    "Flick": ("flick.png", "flick_mh.png"),
    "Hold":  ("hold.png",  "hold_mh.png"),
}
PACK_AUDIO = {"Tap": "click.ogg", "Drag": "drag.ogg", "Flick": "flick.ogg"}
PACKS_DIR = os.path.join(ASSET_DIR, "Packs")
PACK_CONFIG = os.path.join(ASSET_DIR, "active_pack.txt")
ADD_BTNS = {
    "tap":    pygame.Rect(PANEL_X + 16,  PANEL_Y + 70,  84, 34),
    "drag":   pygame.Rect(PANEL_X + 110, PANEL_Y + 70,  84, 34),
    "flick":  pygame.Rect(PANEL_X + 204, PANEL_Y + 70,  84, 34),
    "minus":  pygame.Rect(PANEL_X + 16,  PANEL_Y + 134, 34, 32),
    "count":  pygame.Rect(PANEL_X + 58,  PANEL_Y + 134, 50, 32),
    "plus":   pygame.Rect(PANEL_X + 116, PANEL_Y + 134, 34, 32),
    "same":   pygame.Rect(PANEL_X + 16,  PANEL_Y + 174, 128, 34),
    "random": pygame.Rect(PANEL_X + 154, PANEL_Y + 174, 138, 34),
    "add":    pygame.Rect(PANEL_X + 16,  PANEL_Y + 222, 130, 38),
    "clear":  pygame.Rect(PANEL_X + 158, PANEL_Y + 222, 134, 38),
    # 判定线：黄 / 蓝 / 白三色选择 + 添加
    "line_yellow": pygame.Rect(PANEL_X + 16,  PANEL_Y + 292, 84, 32),
    "line_blue":   pygame.Rect(PANEL_X + 110, PANEL_Y + 292, 84, 32),
    "line_white":  pygame.Rect(PANEL_X + 204, PANEL_Y + 292, 84, 32),
    "add_line":    pygame.Rect(PANEL_X + 16,  PANEL_Y + 332, 276, 36),
    "close":  pygame.Rect(PANEL_X + PANEL_W - 30, PANEL_Y + 8, 22, 22),
}
ADD_LINE_COLOR_BTNS = (("line_yellow", "黄"), ("line_blue", "蓝"), ("line_white", "白"))
SETTINGS_BTNS = {
    "fx_yellow": pygame.Rect(PANEL_X + 16,  PANEL_Y + 74,  84, 34),
    "fx_blue":   pygame.Rect(PANEL_X + 110, PANEL_Y + 74,  84, 34),
    "fx_random": pygame.Rect(PANEL_X + 204, PANEL_Y + 74,  84, 34),
    "fx_back":   pygame.Rect(PANEL_X + 16,  PANEL_Y + 142, 130, 30),
    "fx_front":  pygame.Rect(PANEL_X + 158, PANEL_Y + 142, 134, 30),
    "del_on":    pygame.Rect(PANEL_X + 16,  PANEL_Y + 210, 130, 30),
    "del_off":   pygame.Rect(PANEL_X + 158, PANEL_Y + 210, 134, 30),
    "edit":      pygame.Rect(PANEL_X + 16,  PANEL_Y + 252, 130, 34),
    "pack":      pygame.Rect(PANEL_X + 16,  PANEL_Y + 300, 194, 34),
    "default":   pygame.Rect(PANEL_X + 216, PANEL_Y + 300, 78, 34),
    "dev_off":   pygame.Rect(PANEL_X + 16, PANEL_Y + 336, 278, 30),
    "close":     pygame.Rect(PANEL_X + PANEL_W - 30, PANEL_Y + 8, 22, 22),
}
# 合并字典，保持旧调用/测试兼容
PANEL_BTNS = {**ADD_BTNS, **SETTINGS_BTNS}

# ---------- 背景面板 ----------
BG_FIT_MODES = ("填充", "适应", "拉伸", "平铺", "居中", "跨区")
# 蒙版默认色 = 程序背景色黑色（h∈[0,360)，s/v∈[0,1]）
DEFAULT_MASK_HSV = (0.0, 0.0, 0.0)
BG_CONFIG_PATH = os.path.join(ASSET_DIR, "bg_config.json")
BG_BTNS = {
    "bg_pick":  pygame.Rect(PANEL_X + 16,  PANEL_Y + 50,  194, 34),
    "bg_clear": pygame.Rect(PANEL_X + 216, PANEL_Y + 50,  78, 34),
    "bg_close": pygame.Rect(PANEL_X + PANEL_W - 30, PANEL_Y + 8, 22, 22),
    "hex_field":  pygame.Rect(PANEL_X + 16,  PANEL_Y + 206, 150, 28),
    "hex_apply":  pygame.Rect(PANEL_X + 172, PANEL_Y + 206, 66, 28),
    "hex_none":   pygame.Rect(PANEL_X + 244, PANEL_Y + 206, 50, 28),
}
for _i, _m in enumerate(BG_FIT_MODES):
    BG_BTNS[f"fit_{_i}"] = pygame.Rect(PANEL_X + 16 + (_i % 3) * 96,
                                       PANEL_Y + 110 + (_i // 3) * 36, 90, 32)

# 数值改用滑块：key -> (轨道矩形, 最小值, 最大值)
# 颜色选择改为「色号 + 亮度/饱和度/颜色」三滑条，移除了原来的 9 个预设色块。
BG_SLIDERS = {
    "mask_bright": (pygame.Rect(PANEL_X + 16, PANEL_Y + 264, 278, 14), 0, 100),
    "mask_sat":    (pygame.Rect(PANEL_X + 16, PANEL_Y + 310, 278, 14), 0, 100),
    "mask_hue":    (pygame.Rect(PANEL_X + 16, PANEL_Y + 356, 278, 14), 0, 359),
    "mask_alpha":  (pygame.Rect(PANEL_X + 16, PANEL_Y + 402, 278, 14), 0, 255),
    "blur":        (pygame.Rect(PANEL_X + 16, PANEL_Y + 448, 278, 14), 0, 24),
    "opacity":     (pygame.Rect(PANEL_X + 16, PANEL_Y + 494, 278, 14), 0, 255),
}
# 三个 HSV 滑条改写的通道下标（mask_hsv = [h, s, v]）与归一化除数
BG_HSV_SLIDERS = {"mask_bright": (2, 100.0), "mask_sat": (1, 100.0),
                  "mask_hue": (0, 1.0)}
BG_SLIDER_LABELS = {"mask_bright": "亮度", "mask_sat": "饱和度", "mask_hue": "颜色",
                    "mask_alpha": "蒙版不透明度", "blur": "毛玻璃强度",
                    "opacity": "背景不透明度"}
BG_SLIDER_UNITS = {"mask_bright": "%", "mask_sat": "%", "mask_hue": "°",
                   "mask_alpha": "", "blur": " px", "opacity": ""}
PANEL_BTNS.update(BG_BTNS)

# 浮窗高度按内容自适应（见 panel_metrics）：内容放得下就紧凑，
# 底部灰色提示需要换行、或绿色状态提示出现时才向下加高，消失后自动收紧。
PANEL_CONTENT_BOTTOM = {"add": 368, "settings": 334, "bg": 508}  # 固定内容底部（相对 PANEL_Y）
PANEL_TIP_TEXT = "F11 全屏 · 拖键移动 / 橙点旋转 / 白点缩放 / 红点删除"
PANEL_TIP_GAP = 8              # 灰色提示与上方内容的间距
PANEL_TIP_LINE_H = 20          # 灰色提示行距
PANEL_STATUS_GAP = 12          # 绿色提示与上方内容的间距
PANEL_PAD_BOTTOM = 12          # 面板底边留白
STATUS_FADE_SEC = 2.0          # 绿色提示显示时长，超时自动消失
STATUS_LINE_H = 18
STATUS_MAX_LINES = 4

# ---------- 视觉主题「黑场玻璃 / Stage Glass」 ----------
# 设计锚点：舞台是黑的、按键是主角；UI 只用低饱和深蓝黑玻璃 + 一条青色状态线，
# 高饱和色彩只留给判定键与击打特效。所有颜色集中在这里，改主题只改这一段。
# 注意：只改界面 chrome，不修改 Assets 里任何 Phigros 原版 Note / 特效素材。
STAGE_BG = (0, 0, 0)                    # 舞台黑（默认背景色，保持不变）
TEXT_PRIMARY = (236, 244, 250)          # 标题 / 数值
TEXT_SECONDARY = (150, 164, 178)        # 分区标签 / 滑块名
TEXT_MUTED = (112, 126, 140)            # 灰色操作提示
TEXT_ON_ACCENT = (6, 18, 26)            # 青底按钮上的深色字
ACCENT = (63, 212, 255)                 # Phigros 青：只用于状态（选中 / 焦点 / 进度）
ACCENT_SOFT = (63, 160, 190)            # 分区短标（降饱和，避免抢状态色）
ACCENT_DEEP = (17, 49, 64)              # 选中态底色（青色 12% 叠在玻璃上）
MINT = (125, 232, 192)                  # 状态提示（成功 / 变更）
DANGER = (224, 92, 84)                  # 危险操作（仅悬停染红 / 删除手柄）
GLASS_FILL = (11, 14, 19, 244)          # 浮窗玻璃底（96% 不透明）
GLASS_FILL_SOLID = (11, 14, 19)         # 同类不透明色（选择器面板）
GLASS_BORDER = (40, 51, 64)             # 玻璃边线
GLASS_RADIUS = 14                       # 浮窗圆角
PANEL_SHADOW = ((10, 26), (6, 44), (3, 64))   # (外扩 px, alpha) 由外到内叠三层软阴影
FIELD_FILL = (14, 19, 26)               # 输入框 / 列表底
FIELD_BORDER = (44, 56, 70)
TRACK_FILL = (22, 29, 38)               # 滑条轨道
TRACK_BORDER = (36, 46, 58)
# 按钮状态表：idle → hover → selected；primary 为唯一实心强调按钮（主操作）
BTN_STYLES = {
    "default": {
        "fill": (20, 27, 35), "hover_fill": (29, 39, 50),
        "border": (42, 54, 68), "hover_border": (68, 98, 122),
        "text": (226, 236, 245), "hover_text": (246, 251, 255), "radius": 7,
    },
    "selected": {
        "fill": ACCENT_DEEP, "hover_fill": (21, 60, 79),
        "border": ACCENT, "hover_border": (110, 225, 255),
        "text": (196, 240, 255), "hover_text": (214, 246, 255), "radius": 7,
    },
    "primary": {
        "fill": (48, 180, 220), "hover_fill": (84, 203, 235),
        "border": (120, 225, 250), "hover_border": (170, 240, 255),
        "text": TEXT_ON_ACCENT, "hover_text": TEXT_ON_ACCENT, "radius": 7,
    },
    "danger": {
        "fill": (20, 27, 35), "hover_fill": (54, 29, 31),
        "border": (42, 54, 68), "hover_border": (150, 74, 70),
        "text": (226, 236, 245), "hover_text": (255, 206, 200), "radius": 7,
    },
    "close": {
        "fill": (18, 24, 31), "hover_fill": (58, 30, 32),
        "border": (42, 54, 68), "hover_border": (150, 74, 70),
        "text": (160, 174, 188), "hover_text": (255, 206, 200), "radius": 11,
    },
}
HANDLE_RING = (14, 18, 24)              # 编辑手柄深色外环（与亮色按键拉开边界）
HANDLE_DELETE = (226, 84, 76)
HANDLE_ROTATE = (255, 198, 94)
HANDLE_RESIZE = (255, 255, 255)
# 判定线：照搬 Phigros 原版 —— 纯色实心长条（line.png 4000×5 白条），平头无圆角、无发光；
# 颜色取原版 FC/AP 指示色：黄 #FEFFA9 / 蓝 #A2EEFF / 白 #FFFFFF。
LINE_COLORS = {"黄": (254, 255, 169), "蓝": (162, 238, 255), "白": (255, 255, 255)}
LINE_COLOR_NAMES = ("黄", "蓝", "白")
LINE_DEFAULT_COLOR = "白"
# 原版判定线宽约 2.96 倍屏宽（4000/1350），粗约 0.75% 屏高。
# 现在判定线默认无限长（长度远大于窗口对角线，任意旋转都穿出画面），只保留粗细可调。
LINE_LENGTH = 100000                    # 判定线长度（像素）：视觉上无限长，绘制时裁剪到窗口
LINE_DEFAULT_H = 6
LINE_MIN_THICK, LINE_MAX_THICK = 2, 64
LINE_HANDLE_R = 6                       # 判定线手柄实心半径（绘制外环 +2，热区 +4）
LINE_HANDLE_MARGIN = 14                 # 手柄被夹在窗口内的最小边距（超长线旋转后仍可操作）
LINE_GIZMO_OFFSET = 96                  # 删除 / 旋转手柄沿判定线方向距线中心的距离


def enable_dpi_awareness():
    """让窗口按物理像素创建。

    未声明 DPI 感知时，Windows 会把 1440x810 的逻辑窗口按 125% 放大成
    1800x1012（含边框 1820x1161），比 1080p 屏幕还高，标题栏被顶到屏幕外，
    导致窗口无法拖动。必须在 pygame.init() 之前调用。
    """
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)   # PER_MONITOR_AWARE
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def set_app_user_model_id():
    """给进程一个独立 AppUserModelID。

    不设置时，任务栏按钮可能沿用 Python/宿主程序的图标并与其合并；设置后
    任务栏固定使用本 exe 内嵌图标，与标题栏、文件夹图标保持一致。
    """
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "PigeonGames.PhigrosNote")
    except Exception:
        pass


def set_window_icon():
    """窗口/任务栏图标：读取 Assets/icon.png（phi 2.0 标志），缺失则保持默认。"""
    try:
        icon = pygame.image.load(resource_path(os.path.join(ASSET_DIR, "icon.png")))
        pygame.display.set_icon(icon)
    except Exception:
        pass


def center_window():
    """把窗口居中到主屏工作区，保证顶部标题栏始终在屏幕内、可拖动。"""
    try:
        import ctypes
        from ctypes import wintypes
        hwnd = pygame.display.get_wm_info().get("window")
        if not hwnd:
            return
        u = ctypes.windll.user32
        rect = wintypes.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(rect))
        w, h = rect.right - rect.left, rect.bottom - rect.top
        work = wintypes.RECT()
        # SPI_GETWORKAREA：排除任务栏的可用桌面区域
        u.SystemParametersInfoW(0x0030, 0, ctypes.byref(work), 0)
        avail_w = work.right - work.left
        avail_h = work.bottom - work.top
        x = work.left + max(0, (avail_w - w) // 2)
        y = work.top + max(0, (avail_h - h) // 2)
        u.SetWindowPos(hwnd, 0, x, y, 0, 0, 0x0001 | 0x0004)  # NOSIZE | NOZORDER
    except Exception:
        pass


def game_dir() -> str:
    """游戏目录：exe 所在目录；源码运行时取 src 的上一级。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_path(rel: str) -> str:
    """素材路径：统一读 exe 同目录（首次运行时由 ensure_assets 释放）。"""
    return os.path.join(game_dir(), rel)


def ensure_assets():
    """首次运行时把内置素材释放到 exe 同目录的 Assets/。

    exe 只作为「素材模板」，运行后所有资源都从外部 Assets 读取，
    方便替换贴图、音效，或导入资源包。已存在的文件不覆盖。
    """
    if not getattr(sys, "frozen", False):
        return
    base = getattr(sys, "_MEIPASS", None)
    if not base:
        return
    src = os.path.join(base, ASSET_DIR)
    if not os.path.isdir(src):
        return
    dst = os.path.join(game_dir(), ASSET_DIR)
    try:
        for root, _dirs, files in os.walk(src):
            rel = os.path.relpath(root, src)
            target_dir = dst if rel == "." else os.path.join(dst, rel)
            os.makedirs(target_dir, exist_ok=True)
            for name in files:
                target = os.path.join(target_dir, name)
                if not os.path.exists(target):
                    shutil.copy2(os.path.join(root, name), target)
    except OSError:
        pass


def active_pack_dir() -> str | None:
    """返回当前启用的资源包目录；未导入或记录失效时返回 None。"""
    try:
        with open(resource_path(PACK_CONFIG), encoding="utf-8") as f:
            name = f.read().strip()
    except OSError:
        return None
    if not name:
        return None
    path = resource_path(os.path.join(PACKS_DIR, name))
    return path if os.path.isdir(path) else None


def active_pack_name() -> str:
    path = active_pack_dir()
    return os.path.basename(path) if path else "默认"


def _pack_has_notes(folder: str) -> bool:
    names = {n for group in PACK_FILES.values() for n in group}
    return any(os.path.isfile(os.path.join(folder, n)) for n in names)


def import_resource_pack(src: str) -> str:
    """导入 ZIP 或文件夹资源包到 Assets/Packs 并设为当前使用。"""
    src = os.path.abspath(src)
    if not os.path.exists(src):
        return "资源包不存在"
    base = os.path.basename(src.rstrip(os.sep))
    name = os.path.splitext(base)[0] if os.path.isfile(src) else base
    dest = resource_path(os.path.join(PACKS_DIR, name))
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest, exist_ok=True)
    if os.path.isfile(src) and src.lower().endswith(".zip"):
        with zipfile.ZipFile(src) as zf:
            for member in zf.namelist():
                parts = member.replace("\\", "/").split("/")
                if member.startswith("/") or ".." in parts:
                    continue
                zf.extract(member, dest)
        entries = os.listdir(dest)
        if len(entries) == 1:
            inner = os.path.join(dest, entries[0])
            if os.path.isdir(inner) and _pack_has_notes(inner):
                for item in os.listdir(inner):
                    shutil.move(os.path.join(inner, item), os.path.join(dest, item))
                os.rmdir(inner)
    else:
        shutil.copytree(src, dest, dirs_exist_ok=True)
    if not _pack_has_notes(dest):
        shutil.rmtree(dest, ignore_errors=True)
        return "资源包内未找到音符贴图"
    with open(resource_path(PACK_CONFIG), "w", encoding="utf-8") as f:
        f.write(name)
    return f"已导入资源包：{name}"


def clear_resource_pack() -> str:
    """停用资源包，恢复 Assets 根目录的内置素材。"""
    path = resource_path(PACK_CONFIG)
    if os.path.isfile(path):
        os.remove(path)
    return "已恢复默认素材"


def _dialog_owner():
    try:
        return pygame.display.get_wm_info().get("window", 0) or 0
    except Exception:
        return 0


def _choose_folder_native(title: str) -> str:
    """Windows 原生文件夹选择框（SHBrowseForFolderW），不依赖 tkinter。"""
    import ctypes
    from ctypes import wintypes

    class BROWSEINFOW(ctypes.Structure):
        _fields_ = [
            ("hwndOwner", wintypes.HWND),
            ("pidlRoot", wintypes.LPVOID),
            ("pszDisplayName", wintypes.LPWSTR),
            ("lpszTitle", wintypes.LPCWSTR),
            ("ulFlags", wintypes.UINT),
            ("lpfn", wintypes.LPVOID),
            ("lParam", wintypes.LPARAM),
            ("iImage", ctypes.c_int),
        ]

    shell = ctypes.windll.shell32
    ole = ctypes.windll.ole32
    shell.SHBrowseForFolderW.restype = ctypes.c_void_p
    shell.SHGetPathFromIDListW.argtypes = [ctypes.c_void_p, wintypes.LPWSTR]
    shell.SHGetPathFromIDListW.restype = wintypes.BOOL
    ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    ole.CoTaskMemFree.restype = None

    display = ctypes.create_unicode_buffer(260)
    bi = BROWSEINFOW()
    bi.hwndOwner = _dialog_owner()
    bi.pszDisplayName = ctypes.cast(display, wintypes.LPWSTR)
    bi.lpszTitle = title
    bi.ulFlags = 0x00000040 | 0x00000001   # NEWDIALOGSTYLE | RETURNONLYFSDIRS
    pidl = shell.SHBrowseForFolderW(ctypes.byref(bi))
    if not pidl:
        return ""
    path = ctypes.create_unicode_buffer(1024)
    shell.SHGetPathFromIDListW(pidl, path)
    ole.CoTaskMemFree(pidl)
    return path.value


def _choose_zip_native(title: str) -> str:
    """Windows 原生打开文件框（GetOpenFileNameW），仅 ZIP。"""
    import ctypes
    from ctypes import wintypes

    class OPENFILENAMEW(ctypes.Structure):
        _fields_ = [
            ("lStructSize", wintypes.DWORD),
            ("hwndOwner", wintypes.HWND),
            ("hInstance", wintypes.HINSTANCE),
            ("lpstrFilter", wintypes.LPCWSTR),
            ("lpstrCustomFilter", wintypes.LPWSTR),
            ("nMaxCustFilter", wintypes.DWORD),
            ("nFilterIndex", wintypes.DWORD),
            ("lpstrFile", wintypes.LPWSTR),
            ("nMaxFile", wintypes.DWORD),
            ("lpstrFileTitle", wintypes.LPWSTR),
            ("nMaxFileTitle", wintypes.DWORD),
            ("lpstrInitialDir", wintypes.LPCWSTR),
            ("lpstrTitle", wintypes.LPCWSTR),
            ("Flags", wintypes.DWORD),
            ("nFileOffset", wintypes.WORD),
            ("nFileExtension", wintypes.WORD),
            ("lpstrDefExt", wintypes.LPCWSTR),
            ("lCustData", wintypes.LPARAM),
            ("lpfnHook", wintypes.LPVOID),
            ("lpTemplateName", wintypes.LPCWSTR),
            ("pvReserved", wintypes.LPVOID),
            ("dwReserved", wintypes.DWORD),
            ("FlagsEx", wintypes.DWORD),
        ]

    buf = ctypes.create_unicode_buffer(1024)
    ofn = OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
    ofn.hwndOwner = _dialog_owner()
    ofn.lpstrFilter = "资源包 ZIP (*.zip)\0*.zip\0\0"
    ofn.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
    ofn.nMaxFile = len(buf)
    ofn.lpstrTitle = title
    ofn.Flags = 0x00000008 | 0x00000004 | 0x00080000 | 0x00001000  # PATHMUSTEXIST|HIDEREADONLY|EXPLORER|FILEMUSTEXIST
    ofn.lpstrDefExt = "zip"
    ok = ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(ofn))
    return buf.value if ok else ""


IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif")


def _choose_image_native(title: str = "选择背景图片") -> str:
    """Windows 原生打开文件框，只列图片格式。"""
    import ctypes
    from ctypes import wintypes

    class OPENFILENAMEW(ctypes.Structure):
        _fields_ = [
            ("lStructSize", wintypes.DWORD),
            ("hwndOwner", wintypes.HWND),
            ("hInstance", wintypes.HINSTANCE),
            ("lpstrFilter", wintypes.LPCWSTR),
            ("lpstrCustomFilter", wintypes.LPWSTR),
            ("nMaxCustFilter", wintypes.DWORD),
            ("nFilterIndex", wintypes.DWORD),
            ("lpstrFile", wintypes.LPWSTR),
            ("nMaxFile", wintypes.DWORD),
            ("lpstrFileTitle", wintypes.LPWSTR),
            ("nMaxFileTitle", wintypes.DWORD),
            ("lpstrInitialDir", wintypes.LPCWSTR),
            ("lpstrTitle", wintypes.LPCWSTR),
            ("Flags", wintypes.DWORD),
            ("nFileOffset", wintypes.WORD),
            ("nFileExtension", wintypes.WORD),
            ("lpstrDefExt", wintypes.LPCWSTR),
            ("lCustData", wintypes.LPARAM),
            ("lpfnHook", wintypes.LPVOID),
            ("lpTemplateName", wintypes.LPCWSTR),
            ("pvReserved", wintypes.LPVOID),
            ("dwReserved", wintypes.DWORD),
            ("FlagsEx", wintypes.DWORD),
        ]

    buf = ctypes.create_unicode_buffer(1024)
    ofn = OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
    ofn.hwndOwner = _dialog_owner()
    ofn.lpstrFilter = ("图片 (*.png;*.jpg;*.jpeg;*.bmp;*.webp)\0"
                       "*.png;*.jpg;*.jpeg;*.bmp;*.webp\0\0")
    ofn.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
    ofn.nMaxFile = len(buf)
    ofn.lpstrTitle = title
    ofn.Flags = 0x00000008 | 0x00000004 | 0x00080000 | 0x00001000
    ofn.lpstrDefExt = "png"
    ok = ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(ofn))
    return buf.value if ok else ""


# ---------- 自定义背景：适应模式 / 蒙版 / 毛玻璃 / 透明度 ----------
def default_bg_config() -> dict:
    """背景配置默认值：无图片、填充、无蒙版、无毛玻璃、完全不透明。"""
    return {"path": "", "fit": "填充", "mask": None,
            "mask_hsv": list(DEFAULT_MASK_HSV), "mask_alpha": 110,
            "blur": 0, "opacity": 255}


def rgb_to_hsv(mask) -> list:
    """RGB(0-255) -> HSV：[h(0-360), s(0-1), v(0-1)]。"""
    h, s, v = colorsys.rgb_to_hsv(mask[0] / 255.0, mask[1] / 255.0, mask[2] / 255.0)
    return [h * 360.0, s, v]


def hsv_to_rgb(hsv) -> list:
    """HSV -> RGB(0-255)；h 可为任意值（取模），s/v 夹在 [0,1]。"""
    h, s, v = hsv
    r, g, b = colorsys.hsv_to_rgb((h % 360) / 360.0,
                                  max(0.0, min(1.0, s)),
                                  max(0.0, min(1.0, v)))
    return [int(round(r * 255)), int(round(g * 255)), int(round(b * 255))]


def valid_mask_hsv(value) -> bool:
    return (isinstance(value, (list, tuple)) and len(value) == 3
            and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                    for v in value))


def cfg_mask_hsv(cfg: dict) -> list:
    """取当前蒙版 HSV：优先存档值，旧配置/无蒙版时从 RGB 或默认值推导。"""
    hsv = cfg.get("mask_hsv")
    if valid_mask_hsv(hsv):
        return [float(hsv[0]) % 360, max(0.0, min(1.0, float(hsv[1]))),
                max(0.0, min(1.0, float(hsv[2])))]
    m = cfg.get("mask")
    return rgb_to_hsv(m) if m else list(DEFAULT_MASK_HSV)


def apply_mask_hsv(cfg: dict, key: str, value):
    """某个 HSV 滑条变动：改一个通道 -> 同步 RGB 蒙版，使滑条与色号双向一致。"""
    if key not in BG_HSV_SLIDERS:
        cfg[key] = value
        return
    idx, div = BG_HSV_SLIDERS[key]
    hsv = cfg_mask_hsv(cfg)
    hsv[idx] = float(value) / div
    if idx:                       # s / v 归一化到 [0,1]
        hsv[idx] = max(0.0, min(1.0, hsv[idx]))
    cfg["mask_hsv"] = hsv
    cfg["mask"] = hsv_to_rgb(hsv)


def load_bg_config() -> dict:
    cfg = default_bg_config()
    try:
        with open(BG_CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            cfg.update({k: data[k] for k in cfg if k in data})
        if cfg.get("fit") not in BG_FIT_MODES:
            cfg["fit"] = "填充"
        if cfg.get("path") and not os.path.isfile(cfg["path"]):
            cfg["path"] = ""          # 图片被移动/删除时静默回退
        m = cfg.get("mask")
        if not (isinstance(m, list) and len(m) == 3):
            cfg["mask"] = None
        else:
            cfg["mask"] = [int(v) & 255 for v in m]
        # mask_hsv 与 mask 保持一致：无蒙版时保留色相供滑条用；有蒙版但
        # HSV 损坏/缺失时从 RGB 反推，保证旧存档升级后滑条位置正确。
        hsv = cfg.get("mask_hsv")
        if not valid_mask_hsv(hsv):
            cfg["mask_hsv"] = rgb_to_hsv(m) if cfg["mask"] else list(DEFAULT_MASK_HSV)
    except Exception:
        pass
    return cfg


def save_bg_config(cfg: dict):
    try:
        os.makedirs(ASSET_DIR, exist_ok=True)
        with open(BG_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def _fit_cover(img, size):
    """填充：等比放大到铺满，超出部分居中裁掉。"""
    sw, sh = size
    iw, ih = img.get_size()
    scale = max(sw / iw, sh / ih)
    scaled = pygame.transform.smoothscale(img, (max(1, round(iw * scale)),
                                                max(1, round(ih * scale))))
    out = pygame.Surface(size).convert()
    out.blit(scaled, ((sw - scaled.get_width()) // 2, (sh - scaled.get_height()) // 2))
    return out


def _fit_contain(img, size):
    """适应：等比缩到完整可见，留黑边。"""
    sw, sh = size
    iw, ih = img.get_size()
    scale = min(sw / iw, sh / ih)
    scaled = pygame.transform.smoothscale(img, (max(1, round(iw * scale)),
                                                max(1, round(ih * scale))))
    out = pygame.Surface(size).convert()
    out.fill(BG_COLOR)
    out.blit(scaled, ((sw - scaled.get_width()) // 2, (sh - scaled.get_height()) // 2))
    return out


def _fit_tile(img, size, centered: bool):
    """平铺：按原始尺寸重复；centered=True 时图样从中心起算（跨区）。"""
    sw, sh = size
    out = pygame.Surface(size).convert()
    out.fill(BG_COLOR)
    iw, ih = img.get_size()
    ox = (sw - iw) // 2 % iw if centered else 0
    oy = (sh - ih) // 2 % ih if centered else 0
    y = oy - ih
    while y < sh:
        x = ox - iw
        while x < sw:
            out.blit(img, (x, y))
            x += iw
        y += ih
    return out


def fit_background(img, size, fit: str):
    """按适应模式把图片铺到窗口尺寸，返回不透明 Surface。"""
    sw, sh = size
    if fit == "拉伸":
        return pygame.transform.smoothscale(img, (max(1, sw), max(1, sh)))
    if fit == "填充":
        return _fit_cover(img, size)
    if fit == "适应":
        return _fit_contain(img, size)
    if fit == "平铺":
        return _fit_tile(img, size, centered=False)
    if fit == "跨区":
        return _fit_tile(img, size, centered=True)
    # 居中：原始尺寸，不缩放
    out = pygame.Surface(size).convert()
    out.fill(BG_COLOR)
    out.blit(img, ((sw - img.get_width()) // 2, (sh - img.get_height()) // 2))
    return out


def blur_surface(surf, strength):
    """真毛玻璃（frosted glass）：PIL 高斯模糊 + 提亮 + 提饱和。

    性能：整屏 1440x810 直接做高斯卷积要 ~135ms，拖动滑块会卡死。
    这里先降采样到 1/3，在小图上做高斯（半径同比缩放），再放大回来，
    耗时降到 ~15ms，且降采样本身增强磨砂感，视觉更接近参考图。
    strength 支持浮点，实现顺滑过渡（界面仍显示整数）。
    """
    if strength <= 0:
        return surf
    try:
        from PIL import Image, ImageFilter, ImageEnhance
        size = surf.get_size()
        S = 3                                   # 降采样倍率
        small_size = (max(1, size[0] // S), max(1, size[1] // S))
        small = pygame.transform.smoothscale(surf, small_size)
        raw = pygame.image.tostring(small, "RGBA")
        img = Image.frombytes("RGBA", small_size, raw)
        radius = max(0.2, float(strength) / S)  # 半径同比缩放，PIL 支持浮点半径
        img = img.filter(ImageFilter.GaussianBlur(radius=radius))
        img = ImageEnhance.Brightness(img).enhance(1.06)
        img = ImageEnhance.Color(img).enhance(1.28)
        out_small = pygame.image.fromstring(img.tobytes(), small_size, "RGBA")
        return pygame.transform.smoothscale(out_small, size)
    except Exception:
        factor = 1 + int(strength)
        small = pygame.transform.smoothscale(
            surf, (max(1, surf.get_width() // factor), max(1, surf.get_height() // factor)))
        return pygame.transform.smoothscale(small, surf.get_size())

_BG_CACHE: dict = {"key": None, "surf": None}
_DEV_IMAGE_SIZE: dict = {"path": None, "size": None}


def dev_image_size(path: str):
    """调试用原图尺寸：按路径缓存，只读图片头，不每帧读盘。"""
    if not path:
        return None
    if _DEV_IMAGE_SIZE.get("path") == path:
        return _DEV_IMAGE_SIZE.get("size")
    size = None
    try:
        from PIL import Image
        with Image.open(path) as im:
            size = tuple(im.size)
    except Exception:
        try:
            size = tuple(pygame.image.load(path).get_size())
        except Exception:
            size = None
    _DEV_IMAGE_SIZE.update(path=path, size=size)
    return size


def background_surface(cfg: dict, size, cache: dict | None = None):
    """按配置生成背景图（不含蒙版与整体透明度），带缓存避免每帧重算。"""
    cache = _BG_CACHE if cache is None else cache
    path = cfg.get("path") or ""
    if not path:
        return None
    key = (path, cfg.get("fit"), round(float(cfg.get("blur", 0)), 3), tuple(size))
    if cache.get("key") == key and cache.get("surf") is not None:
        return cache["surf"]
    try:
        img = pygame.image.load(path)
        img = img.convert() if pygame.display.get_surface() else img
    except Exception:
        return None
    surf = fit_background(img, size, cfg.get("fit", "填充"))
    surf = blur_surface(surf, float(cfg.get("blur", 0)))
    cache["key"], cache["surf"] = key, surf
    return surf


def draw_background(screen, state: dict, cache: dict | None = None):
    """绘制背景：图片层（可调不透明度）→ 颜色蒙版层。"""
    screen.fill(BG_COLOR)
    cfg = state.get("bg") or default_bg_config()
    surf = background_surface(cfg, screen.get_size(), cache)
    if surf is not None:
        surf.set_alpha(max(0, min(255, int(cfg.get("opacity", 255)))))
        screen.blit(surf, (0, 0))
        surf.set_alpha(255)
    mask = cfg.get("mask")
    if mask:
        alpha = max(0, min(255, int(cfg.get("mask_alpha", 110))))
        overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        overlay.fill((int(mask[0]), int(mask[1]), int(mask[2]), alpha))
        screen.blit(overlay, (0, 0))


def choose_resource_pack_path() -> str:
    """一次入口支持 ZIP 文件和文件夹；取消时返回空串。"""
    try:
        path = _choose_folder_native("选择资源包文件夹（取消后可改选 ZIP）")
        if not path:
            path = _choose_zip_native("选择资源包 ZIP")
        return path or ""
    except Exception:
        return ""


# ---------- 资源包选择窗口（同时列出文件夹与 ZIP） ----------
PICKER_W, PICKER_H = 780, 540
PICKER_ROW_H = 32
PICKER_LIST_TOP = 86          # 相对面板顶部
PICKER_LIST_BOTTOM = 66       # 距面板底部


def _picker_entries(path: str):
    """列出目录下的子文件夹与 zip 压缩包。"""
    items = []
    try:
        with os.scandir(path) as it:
            for e in it:
                if e.name.startswith("."):
                    continue
                try:
                    if e.is_dir():
                        items.append((e.name, True, e.path))
                    elif e.name.lower().endswith(".zip"):
                        items.append((e.name, False, e.path))
                except OSError:
                    continue
    except OSError:
        pass
    items.sort(key=lambda x: (not x[1], x[0].lower()))
    return items


def open_pack_picker(start: str | None = None) -> dict:
    """打开资源包选择器，默认定位到桌面。"""
    if not start:
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        start = desktop if os.path.isdir(desktop) else os.path.expanduser("~")
    start = os.path.abspath(start)
    return {"path": start, "entries": _picker_entries(start),
            "sel": -1, "scroll": 0, "last_click": (None, 0.0), "error": ""}


def picker_rect() -> pygame.Rect:
    return pygame.Rect((WINDOW_W - PICKER_W) // 2, (WINDOW_H - PICKER_H) // 2,
                       PICKER_W, PICKER_H)


def picker_buttons() -> dict:
    r = picker_rect()
    by = r.bottom - 50
    return {
        "up":     pygame.Rect(r.left + 16, by, 88, 32),
        "folder": pygame.Rect(r.left + 112, by, 168, 32),
        "zip":    pygame.Rect(r.left + 288, by, 168, 32),
        "cancel": pygame.Rect(r.right - 104, by, 88, 32),
    }


def picker_visible_rows() -> int:
    return max(1, (PICKER_H - PICKER_LIST_TOP - PICKER_LIST_BOTTOM) // PICKER_ROW_H)


def draw_pack_picker(screen: pygame.Surface, fonts: dict, picker: dict, mouse):
    """绘制资源包选择窗口：路径栏 + 文件夹/ZIP 列表 + 操作按钮（黑场玻璃主题）。"""
    shade = pygame.Surface((WINDOW_W, WINDOW_H), pygame.SRCALPHA)
    shade.fill((0, 0, 0, 170))
    screen.blit(shade, (0, 0))

    r = picker_rect()
    draw_panel_shadow(screen, r, GLASS_RADIUS + 2)
    aa_round_box(screen, (11, 14, 19, 250), GLASS_BORDER, r, GLASS_RADIUS + 2)
    aa_round_box(screen, ACCENT_SOFT, None,
                 pygame.Rect(r.left + 8, r.top + 18, 3, 16), 2)
    title = fonts["title"].render("选择资源包", True, TEXT_PRIMARY)
    screen.blit(title, (r.left + 18, r.top + 11))

    # 路径（过长从左侧截断，保留末尾目录名）
    path_font = fonts["small"]
    text = picker["path"]
    while text and path_font.size(text)[0] > PICKER_W - 150:
        text = "…" + text[4:]
    screen.blit(path_font.render(text, True, (124, 206, 235)),
                (r.left + 18, r.top + 46))

    btns = picker_buttons()
    draw_button(screen, btns["up"], "↑ 上级", fonts["small"],
                hover=btns["up"].collidepoint(mouse))

    list_rect = pygame.Rect(r.left + 12, r.top + PICKER_LIST_TOP,
                            PICKER_W - 24,
                            PICKER_H - PICKER_LIST_TOP - PICKER_LIST_BOTTOM)
    aa_round_box(screen, (7, 10, 14), (32, 42, 54), list_rect, 8)

    entries = picker["entries"]
    rows = picker_visible_rows()
    scroll = picker["scroll"]
    if not entries:
        empty = fonts["small"].render("（此目录没有子文件夹或 .zip 压缩包）", True, TEXT_MUTED)
        screen.blit(empty, (list_rect.left + 14, list_rect.top + 14))
    for i in range(scroll, min(len(entries), scroll + rows)):
        name, is_dir, _ = entries[i]
        row = pygame.Rect(list_rect.left + 4, list_rect.top + 4 + (i - scroll) * PICKER_ROW_H,
                          list_rect.width - 8, PICKER_ROW_H - 4)
        if i == picker["sel"]:
            aa_round_box(screen, ACCENT_DEEP, ACCENT, row, 5)
            aa_round_box(screen, ACCENT, None,
                         pygame.Rect(row.left + 2, row.centery - 7, 3, 14), 2)
        elif row.collidepoint(mouse):
            aa_round_box(screen, (22, 29, 38), (44, 58, 74), row, 5)
        tag = "[文件夹]" if is_dir else "[压缩包]"
        tag_color = (243, 196, 110) if is_dir else MINT
        screen.blit(fonts["small"].render(tag, True, tag_color),
                    (row.left + 12, row.centery - 9))
        label = name
        max_w = row.width - 104
        while label and fonts["label"].size(label)[0] > max_w:
            label = label[:-2] + "…" if len(label) > 4 else label[:-1]
        screen.blit(fonts["label"].render(label, True, TEXT_PRIMARY),
                    (row.left + 90, row.centery - 11))

    # 滚动条：条目超出可视行数时在右侧画细滚动条
    total = len(entries)
    if total > rows:
        bar = pygame.Rect(list_rect.right - 8, list_rect.top + 6, 4,
                          list_rect.height - 12)
        aa_round_box(screen, (28, 36, 46), None, bar, 2)
        thumb_h = max(24, int(bar.height * rows / float(total)))
        top = bar.top + int((bar.height - thumb_h) * scroll / float(max(1, total - rows)))
        aa_round_box(screen, ACCENT_SOFT, None,
                     pygame.Rect(bar.x, top, 4, thumb_h), 2)

    has_zip_sel = 0 <= picker["sel"] < len(entries) and not entries[picker["sel"]][1]
    draw_button(screen, btns["folder"], "导入当前文件夹", fonts["small"], kind="primary",
                hover=btns["folder"].collidepoint(mouse))
    draw_button(screen, btns["zip"], "导入选中压缩包", fonts["small"],
                selected=has_zip_sel, hover=btns["zip"].collidepoint(mouse))
    draw_button(screen, btns["cancel"], "取消", fonts["small"],
                hover=btns["cancel"].collidepoint(mouse))

    hint = picker.get("error") or "单击文件夹进入 · 单击 ZIP 选中，双击直接导入"
    screen.blit(fonts["small"].render(hint, True, TEXT_MUTED),
                (r.left + 18, r.bottom - 78))


def handle_pack_picker_event(state: dict, event, mouse, sounds, resources) -> bool:
    """处理选择窗口的鼠标/滚轮/键盘；返回是否消费该事件。"""
    picker = state.get("picker")
    if not picker:
        return False
    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
        state["picker"] = None
        play_sound(sounds, "back")
        return True
    if event.type == pygame.MOUSEWHEEL:
        total = len(picker["entries"])
        picker["scroll"] = max(0, min(max(0, total - picker_visible_rows()),
                                     picker["scroll"] - event.y))
        return True
    if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
        return False

    r = picker_rect()
    if not r.collidepoint(mouse):
        return True  # 点击窗口外，吞掉事件避免误触底层
    btns = picker_buttons()

    def do_import(path: str):
        state["status"] = import_resource_pack(path)
        state["pack_name"] = active_pack_name()
        reload_resources(resources)
        state["picker"] = None
        play_sound(sounds, "click")

    if btns["cancel"].collidepoint(mouse):
        state["picker"] = None
        play_sound(sounds, "back")
        return True
    if btns["up"].collidepoint(mouse):
        parent = os.path.dirname(picker["path"])
        if parent and parent != picker["path"]:
            picker.update(open_pack_picker(parent))
        play_sound(sounds, "click")
        return True
    if btns["folder"].collidepoint(mouse):
        do_import(picker["path"])
        return True
    if btns["zip"].collidepoint(mouse):
        sel = picker["sel"]
        if 0 <= sel < len(picker["entries"]) and not picker["entries"][sel][1]:
            do_import(picker["entries"][sel][2])
        else:
            picker["error"] = "请先在列表里选中一个 .zip 压缩包"
        play_sound(sounds, "click")
        return True

    # 列表点击
    list_rect = pygame.Rect(r.left + 12, r.top + PICKER_LIST_TOP,
                            PICKER_W - 24,
                            PICKER_H - PICKER_LIST_TOP - PICKER_LIST_BOTTOM)
    if list_rect.collidepoint(mouse):
        idx = picker["scroll"] + (mouse[1] - list_rect.top - 2) // PICKER_ROW_H
        if 0 <= idx < len(picker["entries"]):
            name, is_dir, full = picker["entries"][idx]
            picker["sel"] = idx
            picker["error"] = ""
            now = time.monotonic()
            last_idx, last_t = picker["last_click"]
            picker["last_click"] = (idx, now)
            if is_dir:
                picker.update(open_pack_picker(full))
                play_sound(sounds, "click")
            elif last_idx == idx and now - last_t < 0.4:
                do_import(full)
            else:
                play_sound(sounds, "click")
        return True
    return True


def reload_resources(resources: dict | None):
    """原地替换资源字典，保持 main 中已有引用有效。"""
    if not isinstance(resources, dict):
        return
    for key, loader in (("assets", load_assets), ("sounds", load_sounds), ("fx", load_hit_fx)):
        fresh = loader()
        target = resources.get(key)
        if isinstance(target, dict):
            target.clear()
            target.update(fresh)
            resources[key] = target
        else:
            resources[key] = fresh


def asset_file(kind: str, hint: bool, pack: str | None) -> str:
    if pack:
        for name in (PACK_FILES[kind][int(hint)], FILES[kind][int(hint)]):
            path = os.path.join(pack, name)
            if os.path.isfile(path):
                return path
    return resource_path(os.path.join(ASSET_DIR, FILES[kind][int(hint)]))


# 原始分辨率贴图缓存：缩放手柄把按键放大到 660px 时，从 220px 的图再放大会糊。
# 保留原图，绘制时按目标宽度从原图一次性高质量缩放。
# 每次 load_assets 都会清空并重建，避免恢复默认/切换资源包后残留旧包原图被继续选用。
_RAW_ASSETS: dict = {}
_ASSET_VERSION = 0      # 每次 load_assets 递增；让按键贴图缓存随素材切换失效


def hq_scale(surf: pygame.Surface, size) -> pygame.Surface:
    """高质量缩放：PIL LANCZOS 保细节，失败退回 pygame.smoothscale。"""
    if surf.get_size() == tuple(size):
        return surf
    try:
        from PIL import Image
        raw = pygame.image.tostring(surf, "RGBA")
        img = Image.frombytes("RGBA", surf.get_size(), raw)
        img = img.resize(tuple(size), Image.LANCZOS)
        out = pygame.image.fromstring(img.tobytes(), size, "RGBA")
        return out.convert_alpha() if pygame.display.get_surface() else out
    except Exception:
        return pygame.transform.smoothscale(surf, size)


def rotate_hq(surf: pygame.Surface, deg: int) -> pygame.Surface:
    """高质量旋转：90° 整数倍无损直转，其余角度先超采样再旋转缩回（抗锯齿）。

    pygame.transform.rotate 是最近邻采样，非 90° 倍数旋转后边缘会出现锯齿台阶；
    rotozoom 只平滑 RGB 不平滑 alpha，透明边缘仍会硬切。这里用 smoothscale 放大
    ss 倍后旋转再缩回，alpha 与颜色一起被平均，边缘平滑。
    """
    deg = int(deg) % 360
    if deg == 0:
        return surf
    if deg % 90 == 0:
        return pygame.transform.rotate(surf, deg)
    w, h = surf.get_size()
    ss = 3 if w <= 320 else 2          # 小图 3× 超采样几乎无开销，大图 2× 控制耗时
    big = pygame.transform.smoothscale(surf, (w * ss, h * ss))
    rot = pygame.transform.rotate(big, deg)
    size = (max(1, int(round(rot.get_width() / ss))),
            max(1, int(round(rot.get_height() / ss))))
    return pygame.transform.smoothscale(rot, size)


def load_assets(pack: str | None = None) -> dict:
    """返回 kind -> (正常图, 双押图, 统一命中框高度)。两图顶部对齐。"""
    global _ASSET_VERSION
    pack = active_pack_dir() if pack is None else pack
    # 清空旧原图：否则换包/恢复默认后 draw 仍会挑到残留资源包里更宽的原图
    _RAW_ASSETS.clear()
    _ASSET_VERSION += 1
    out = {}
    for kind in KINDS:
        normal = pygame.image.load(asset_file(kind, False, pack)).convert_alpha()
        hint_surf = pygame.image.load(asset_file(kind, True, pack)).convert_alpha()
        _RAW_ASSETS[(pack, kind, False)] = normal
        _RAW_ASSETS[(pack, kind, True)] = hint_surf

        def scaled(surf):
            h = max(1, round(surf.get_height() * KEY_WIDTH / surf.get_width()))
            return hq_scale(surf, (KEY_WIDTH, h))

        ns, hs = scaled(normal), scaled(hint_surf)
        out[kind] = (ns, hs, max(ns.get_height(), hs.get_height()))
    return out


AUDIO_FILES = {
    "Tap": "tap.wav", "Drag": "Drag.wav", "Flick": "Flick.wav",
    "enter": "进入.wav", "exit": "退出.wav", "click": "点击.wav", "back": "返回.wav",
}

# 击打特效：交接包原版参数（30帧 256px 贴图，500ms 生命周期，黄/蓝两套着色）
FX_DIR = os.path.join(ASSET_DIR, "FX")
FX_RAW_FILE = "phigros_hitfx_raw.png"
FX_FRAME_SIZE = 256
FX_FRAME_COUNT = 30
FX_DURATION = 500
# 特效尺寸来自原版实机视频的像素测量（判定线右端同为 x=2153，缩放基准一致）：
#   视频中 Tap 音符是「带箭头的横条」，圆形是击打特效的关键帧，勿混淆。
#   最大档首帧：横条音符宽 247px（x=976..1223），爆闪框峰值 347px。
#   => 特效框 / 按键横条 = 347 / 247 ≈ 1.405，特效严格按这个比例跟随按键宽度。
FX_NOTE_RATIO = 347.0 / 247.0     # ≈ 1.405，原版实测特效框/横条比例


def effect_scale_for(note_width: float) -> float:
    """按原版实测比例，把横条宽度换算成特效帧绘制倍数。"""
    return (FX_NOTE_RATIO * float(note_width)) / FX_FRAME_SIZE


FX_SCALE = effect_scale_for(KEY_WIDTH)   # 默认按键 220px 时的特效倍数（约 1.234）
FX_TINTS = {"黄": (255, 236, 160, 225), "蓝": (180, 225, 255, 235)}
FX_PARTICLE_COLORS = {"黄": (255, 236, 160), "蓝": (180, 225, 255)}
FX_PARTICLE_COUNTS = {"黄": 4, "蓝": 3}
FX_COLORS = ("黄", "蓝", "随机")
# 资源包特效/粒子配置（随包切换，导入后立即生效）
FX_PACK_OPTIONS = {"hide_particles": False}


def _pack_fx_options(pack: str | None) -> dict:
    """读取 info.yml 中与特效/粒子相关的开关。"""
    hide = False
    if pack:
        info = os.path.join(pack, "info.yml")
        if os.path.isfile(info):
            try:
                with open(info, encoding="utf-8") as f:
                    for line in f:
                        s = line.strip()
                        if s.startswith("hideParticles:"):
                            hide = "true" in s.lower()
            except Exception:
                pass
    return {"hide_particles": hide}
FX_RANDOM_YELLOW_P = 0.68               # 复刻 HTML 成品的随机分布


def load_sounds(pack: str | None = None) -> dict:
    """加载音效；无音频设备时静默降级，不让程序崩。资源包音效优先。"""
    try:
        pygame.mixer.init()
    except Exception:
        return {}
    pack = active_pack_dir() if pack is None else pack
    out = {}
    for key, filename in AUDIO_FILES.items():
        try:
            out[key] = pygame.mixer.Sound(resource_path(os.path.join(AUDIO_DIR, filename)))
        except Exception:
            pass
    if pack:
        for key, filename in PACK_AUDIO.items():
            path = os.path.join(pack, filename)
            if os.path.isfile(path):
                try:
                    out[key] = pygame.mixer.Sound(path)
                except Exception:
                    pass
    return out


def play_sound(sounds: dict | None, key: str):
    if not sounds:
        return
    sound = sounds.get(key)
    if sound is not None:
        sound.play()


def _pack_hitfx_grid(pack: str | None):
    """读取官皮 info.yml 里的 hitFx: [cols, rows] 网格声明。

    官方资源包的特效图集未必是 256px 单格（例如 8000x8000 按 8x8 切），
    硬按 256 切会把整帧切空，导致点击看不到特效。
    """
    if not pack:
        return None
    path = os.path.join(pack, "info.yml")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip().startswith("hitFx:"):
                    nums = re.findall(r"\d+", line.split(":", 1)[1])
                    if len(nums) >= 2:
                        cols, rows = int(nums[0]), int(nums[1])
                        if cols > 0 and rows > 0:
                            return cols, rows
    except Exception:
        pass
    return None


def load_hit_fx(pack: str | None = None) -> dict:
    """切分特效图集并按黄/蓝着色。

    优先按资源包 info.yml 的 hitFx 网格切；没有声明时退回 256px 等分网格。
    每帧统一缩放到 FX_FRAME_SIZE，后续按按键宽度缩放绘制。
    """
    pack = active_pack_dir() if pack is None else pack
    pack_fx = os.path.join(pack, "hit_fx.png") if pack else ""
    use_pack = bool(pack_fx and os.path.isfile(pack_fx))
    path = pack_fx if use_pack else resource_path(os.path.join(FX_DIR, FX_RAW_FILE))
    raw = pygame.image.load(path).convert_alpha()
    global FX_PACK_OPTIONS
    FX_PACK_OPTIONS = _pack_fx_options(pack if use_pack else None)
    size = FX_FRAME_SIZE
    grid = _pack_hitfx_grid(pack) if use_pack else None
    if grid:
        cols, rows = grid
    else:
        cols = max(1, raw.get_width() // size)
        rows = max(1, raw.get_height() // size)
    fw = max(1, raw.get_width() // cols)
    fh = max(1, raw.get_height() // rows)
    count = max(1, cols * rows)
    out = {}
    for color, tint in FX_TINTS.items():
        frames = []
        for i in range(count):
            rect = (i % cols * fw, i // cols * fh, fw, fh)
            frame = raw.subsurface(rect).copy()
            if (fw, fh) != (size, size):
                frame = pygame.transform.smoothscale(frame, (size, size))
            frame.fill(tint, special_flags=pygame.BLEND_RGBA_MULT)  # 逐通道乘色 + 原版透明度
            frames.append(frame)
        out[color] = frames
    return out


class HitEffect:
    def __init__(self, x: float, y: float, color: str, rng, scale: float = FX_SCALE):
        self.x, self.y = x, y
        self.color = color
        self.scale = scale          # 特效绘制倍数，随被点击按键当前宽度变化
        self.start = pygame.time.get_ticks()
        self.duration = FX_DURATION
        self.rand = [(rng.uniform(185, 265), rng.uniform(0, 2 * math.pi))
                     for _ in range(FX_PARTICLE_COUNTS[color])]


_CONTENT_CENTER_CACHE: dict[int, float] = {}


def _content_center_ratio(surf: pygame.Surface) -> float:
    """贴图可见内容（非透明像素）垂直中心占高度的比例。

    不少资源包的贴图带透明留白，直接取几何中点会偏离真正的横条中轴。
    """
    key = id(surf)
    ratio = _CONTENT_CENTER_CACHE.get(key)
    if ratio is None:
        try:
            rects = pygame.mask.from_surface(surf).get_bounding_rects()
            if rects:
                bb = rects[0]
                for r in rects[1:]:
                    bb = bb.union(r)
                ratio = bb.centery / float(surf.get_height())
            else:
                ratio = 0.5
        except Exception:
            ratio = 0.5
        _CONTENT_CENTER_CACHE[key] = ratio
    return ratio


def note_visual_center(note, assets: dict | None = None, kind_hint: bool | None = None):
    """按键「可见横条」的垂直中心（图片内容的中轴）。

    贴图按宽度等比缩放后顶部对齐绘制在 rect.y，且图内常有透明留白，rect.centery
    并不等于按键图形中心。这里按真实绘制的贴图尺寸 + 可见内容比例求中心，
    特效与双押判定都以它为准。
    """
    x = note.rect.centerx
    if not assets or note.kind not in assets:
        return (x, float(note.rect.centery))
    hint = note.hint if kind_hint is None else kind_hint
    base = assets[note.kind][1 if hint else 0]
    draw_h = max(1, int(round(base.get_height() * note.rect.width
                              / float(base.get_width()))))
    return (x, note.rect.y + draw_h * _content_center_ratio(base))


def spawn_hit_effect(state: dict, mouse: tuple[int, int], effects: list, rng=None,
                     note=None, assets: dict | None = None):
    """点击按键时生成特效：固定在可见横条正中，按原版比例随按键宽度缩放。"""
    rng = rng or random
    setting = state.get("fx_color", "随机")
    color = setting if setting in FX_TINTS else (
        "黄" if rng.random() < FX_RANDOM_YELLOW_P else "蓝")
    if note is not None:
        # 特效从按键可见横条正中爆出，与鼠标点在按键哪个位置无关
        x, y = note_visual_center(note, assets)
        scale = effect_scale_for(note.rect.width)
    else:
        x, y = mouse
        scale = FX_SCALE
    effects.append(HitEffect(x, y, color, rng, scale))
    return color


_PARTICLE_CACHE = {}


def _particle_surface(color: tuple[int, int, int], alpha: int, side: int) -> pygame.Surface:
    key = (color, alpha, side)
    surf = _PARTICLE_CACHE.get(key)
    if surf is None:
        surf = pygame.Surface((side, side), pygame.SRCALPHA)
        surf.fill(color + (alpha,))
        _PARTICLE_CACHE[key] = surf
    return surf


def effect_progress(fx: HitEffect, now: int) -> float:
    return min(1.0, max(0.0, (now - fx.start) / float(fx.duration)))


_FX_SCALE_CACHE: dict = {}


def draw_effects(screen: pygame.Surface, effects: list, fx_frames: dict, now: int):
    """绘制 30 帧爆闪 + 径向扩散方块；所有尺寸按该次点击的按键宽度缩放。"""
    for fx in effects:
        t = effect_progress(fx, now)
        scale = getattr(fx, "scale", FX_SCALE)
        frames = fx_frames.get(fx.color, [])
        if frames:
            frame = frames[min(len(frames) - 1, int(t * len(frames)))]
            side = max(1, int(round(FX_FRAME_SIZE * scale)))
            if frame.get_width() != side:
                ck = (fx.color, id(frame), side)
                scaled = _FX_SCALE_CACHE.get(ck)
                if scaled is None:
                    scaled = hq_scale(frame, (side, side))  # LANCZOS 保边缘锐利
                    if len(_FX_SCALE_CACHE) > 64:
                        _FX_SCALE_CACHE.clear()
                    _FX_SCALE_CACHE[ck] = scaled
                frame = scaled
            screen.blit(frame, (int(fx.x - side / 2), int(fx.y - side / 2)))
        alpha = int(round(255 * (1 - t)) / 8) * 8
        if alpha <= 0 or FX_PACK_OPTIONS.get("hide_particles"):
            continue
        r3 = 30 * (((0.2078 * t - 1.6524) * t + 1.6399) * t + 0.4988)
        side = max(1, int(round(r3 * scale)))
        spread = 9 * t / (8 * t + 1) * scale
        surf = _particle_surface(FX_PARTICLE_COLORS[fx.color], alpha, side)
        for dist, angle in fx.rand:
            x = fx.x + dist * spread * math.cos(angle) - side / 2
            y = fx.y + dist * spread * math.sin(angle) - side / 2
            screen.blit(surf, (int(x), int(y)))


SAIRA_REL = os.path.join("scripts", "fonts", "Saira-Variable.ttf")
# Saira Bold 能覆盖的字符：ASCII 可见字符 + 度数 / 乘号 / 间隔点 / 破折号 / 省略号；其余走雅黑
_SAIRA_CHARS = frozenset(chr(c) for c in range(32, 127)) | frozenset("°×·–—…")


def _find_saira_path() -> str | None:
    """Saira 可变字体：源码运行取仓库 scripts/fonts，冻结后取 exe 目录 / 打包内置副本。"""
    for base in (game_dir(), getattr(sys, "_MEIPASS", "") or ""):
        if base:
            p = os.path.join(base, SAIRA_REL)
            if os.path.isfile(p):
                return p
    return None


class SmoothFont:
    """超采样混合字体代理：中文用微软雅黑、拉丁字母与数字用 Saira Bold。

    - 3× 字号渲染再 smoothscale 缩回，消除 13~22px 中文笔画的锯齿台阶。
    - 拉丁字符（ASCII / ° × · – — …）整段交给 Saira Bold：可变字体默认实例是 Thin，
      必须用 Pillow 的 set_variation_by_name("Bold") 选中 Bold 轴；中文仍用雅黑，
      中英混排时两套字体按同一基线拼接。
    - 同（文本, 颜色）缓存渲染结果，界面文字基本静态，每帧只是一次 blit。
    """

    def __init__(self, cjk_path: str | None, size: int, ss: int = 3):
        self.size_px = int(size)
        self.ss = max(1, int(ss))
        self._hi_px = int(round(self.size_px * self.ss))
        self._ratio = self._hi_px / float(self.size_px)
        self._cache: dict = {}
        self._size_cache: dict = {}
        self._cjk = None
        self._latin = None
        self._pg_hi = None
        if ImageFont is not None and cjk_path and os.path.exists(cjk_path):
            try:
                self._cjk = ImageFont.truetype(cjk_path, self._hi_px)
                saira = _find_saira_path()
                if saira:
                    f = ImageFont.truetype(saira, self._hi_px)
                    try:
                        f.set_variation_by_name("Bold")      # 可变字体轴：Bold(700)
                    except Exception:
                        try:
                            f.set_variation_by_axes([700])
                        except Exception:
                            pass
                    self._latin = f
            except Exception:
                self._cjk = None
        if self._cjk is None:                                # 兜底：pygame 自带字体 3× 渲染
            self._pg_hi = self._load_pg(cjk_path, self._hi_px)

    @staticmethod
    def _load_pg(path, size):
        if path and os.path.exists(path):
            try:
                return pygame.font.Font(path, size)
            except Exception:
                pass
        try:
            f = pygame.font.SysFont("Microsoft YaHei", size)
            if f:
                return f
        except Exception:
            pass
        return pygame.font.Font(None, size)

    def _pick(self, ch: str):
        if self._latin is not None and ch in _SAIRA_CHARS:
            return self._latin
        return self._cjk

    def _layout(self, text: str):
        """把文本切成 拉丁(Saira Bold) / 中文(雅黑) 段，返回 (runs, 总宽, 升部, 降部)（3× 像素）。"""
        runs: list = []
        for ch in text:
            f = self._pick(ch)
            if runs and runs[-1][1] is f:
                runs[-1][0].append(ch)
            else:
                runs.append(([ch], f))
        asc = desc = 0
        for _, f in runs:
            a, d = f.getmetrics()
            asc, desc = max(asc, a), max(desc, d)
        if not runs:
            asc, desc = self._cjk.getmetrics()
        total_w = 0.0
        laid = []
        for chars, f in runs:
            s = "".join(chars)
            laid.append((s, f, total_w))
            total_w += f.getlength(s)
        return laid, total_w, asc, desc

    def _dims_from_layout(self, total_w: float, asc: int, desc: int) -> tuple[int, int]:
        w_hi = max(1, int(math.ceil(total_w)) + 1)
        h_hi = max(1, asc + desc)
        return (max(1, int(round(w_hi / self._ratio))),
                max(1, int(round(h_hi / self._ratio))))

    def _dims(self, text: str) -> tuple[int, int]:
        dims = self._size_cache.get(text)
        if dims is None:
            if self._cjk is None:
                hi_w, hi_h = self._pg_hi.size(text or " ")
                dims = (max(1, int(round(hi_w / self._ratio))),
                        max(1, int(round(hi_h / self._ratio))))
            else:
                _, total_w, asc, desc = self._layout(text)
                dims = self._dims_from_layout(total_w, asc, desc)
            if len(self._size_cache) >= 2000:
                self._size_cache.clear()
            self._size_cache[text] = dims
        return dims

    def render(self, text, antialias=True, color=(255, 255, 255)):
        ckey = tuple(color) if not isinstance(color, int) else (color,)
        key = (text, ckey)
        surf = self._cache.get(key)
        if surf is not None:
            return surf
        if self._cjk is None:
            # 兜底路径：pygame 3× 渲染 + smoothscale（无 Saira / 无 Pillow 时）
            hi = self._pg_hi.render(text or " ", True, color)
            surf = (pygame.transform.smoothscale(hi, self._dims(text))
                    if hi.get_width() > 0 and hi.get_height() > 0
                    else pygame.Surface(self._dims(text), pygame.SRCALPHA))
        else:
            runs, total_w, asc, desc = self._layout(text)
            w_s, h_s = self._dims_from_layout(total_w, asc, desc)
            self._size_cache[text] = (w_s, h_s)
            w_hi = max(1, int(math.ceil(total_w)) + 1)
            h_hi = max(1, asc + desc)
            img = Image.new("RGBA", (w_hi, h_hi), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            fill = tuple(color) + (255,) if len(color) == 3 else tuple(color)
            for s, f, x in runs:
                draw.text((x, asc), s, font=f, fill=fill, anchor="ls")
            hi = pygame.image.fromstring(img.tobytes(), img.size, "RGBA")
            surf = pygame.transform.smoothscale(hi, (w_s, h_s))
        if len(self._cache) >= 600:
            self._cache.clear()
        self._cache[key] = surf
        return surf

    def size(self, text: str) -> tuple[int, int]:
        return self._dims(text)

    def get_height(self) -> int:
        return self.size("测")[1]

    def get_linesize(self) -> int:
        if self._cjk is not None:
            a, d = self._cjk.getmetrics()
            return max(1, int(round((a + d) / self._ratio)))
        return max(1, int(round(self._pg_hi.get_linesize() / self._ratio)))

    def get_ascent(self) -> int:
        if self._cjk is not None:
            return int(round(self._cjk.getmetrics()[0] / self._ratio))
        return int(round(self._pg_hi.get_ascent() / self._ratio))

    def get_descent(self) -> int:
        if self._cjk is not None:
            return int(round(self._cjk.getmetrics()[1] / self._ratio))
        return int(round(self._pg_hi.get_descent() / self._ratio))


def make_fonts() -> dict:
    """显式 TTF：中文雅黑（标题粗体）+ 拉丁 Saira Bold（scripts/fonts/Saira-Variable.ttf）。
    3× 超采样渲染，中英混排共用基线；不用 SysFont 按名称匹配（避免退化到点阵）。"""
    fonts_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    regular = None
    for fname in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf"):
        p = os.path.join(fonts_dir, fname)
        if os.path.exists(p):
            regular = p
            break
    bold = os.path.join(fonts_dir, "msyhbd.ttc")
    if not os.path.exists(bold):
        bold = regular

    def f(size):
        return SmoothFont(regular, size, 3)

    def fb(size):
        return SmoothFont(bold, size, 3)

    # 字号：标题 22 粗体 / 控件 19 / 正文 16 / 分区标签 13（弱化层级，突出内容）
    return {"title": fb(22), "label": f(19), "small": f(16), "tiny": f(13)}


def find_note_at(mouse: tuple[int, int], notes: list[NoteKey]) -> NoteKey | None:
    for note in reversed(notes):
        if note.rect.collidepoint(mouse):
            return note
    return None


# ---------- 全屏与画面缩放 ----------
_FULLSCREEN = {"on": False, "view": (1.0, 0.0, 0.0)}   # 是否全屏 + (scale, offset_x, offset_y)


def is_fullscreen() -> bool:
    return bool(_FULLSCREEN["on"])


def _desktop_size() -> tuple[int, int]:
    """主屏物理分辨率（DPI 感知下为真实像素），用于全屏时按桌面分辨率创建窗口。"""
    try:
        import ctypes
        w = ctypes.windll.user32.GetSystemMetrics(0)
        h = ctypes.windll.user32.GetSystemMetrics(1)
        if w > 0 and h > 0:
            return int(w), int(h)
    except Exception:
        pass
    try:
        sizes = pygame.display.get_desktop_sizes()
        if sizes:
            return int(sizes[0][0]), int(sizes[0][1])
    except Exception:
        pass
    info = pygame.display.Info()
    return info.current_w, info.current_h


def compute_view(win_w: int, win_h: int,
                 logical_w: int = WINDOW_W,
                 logical_h: int = WINDOW_H) -> tuple[float, float, float]:
    """逻辑画面在窗口中的等比缩放与居中偏移：(scale, offset_x, offset_y)。"""
    scale = min(win_w / float(logical_w), win_h / float(logical_h))
    ox = (win_w - logical_w * scale) / 2.0
    oy = (win_h - logical_h * scale) / 2.0
    return scale, ox, oy


def screen_to_logical(pos: tuple[float, float],
                      view: tuple[float, float, float] | None = None) -> tuple[int, int]:
    """窗口坐标 -> 1440×810 逻辑坐标（全屏等比缩放时让鼠标与画面保持对齐）。"""
    scale, ox, oy = view if view is not None else _FULLSCREEN["view"]
    return (int(round((pos[0] - ox) / scale)), int(round((pos[1] - oy) / scale)))


def toggle_fullscreen(force: bool | None = None) -> bool:
    """切换窗口 / 全屏；全屏按桌面分辨率创建、逻辑画面等比缩放，不切换显示器模式。"""
    want = (not _FULLSCREEN["on"]) if force is None else bool(force)
    if want == _FULLSCREEN["on"]:
        return want
    try:
        if want:
            pygame.display.set_mode(_desktop_size(), pygame.FULLSCREEN)
        else:
            pygame.display.set_mode((WINDOW_W, WINDOW_H))
    except pygame.error:
        try:
            pygame.display.toggle_fullscreen()
        except pygame.error:
            return _FULLSCREEN["on"]
    _FULLSCREEN["on"] = want
    pygame.display.set_caption("PhigrosNote")
    set_window_icon()
    if not want:
        center_window()
    surf = pygame.display.get_surface()
    win_w, win_h = surf.get_size() if surf is not None else (WINDOW_W, WINDOW_H)
    view = (1.0, 0.0, 0.0) if not want else compute_view(win_w, win_h)
    if want and win_w == WINDOW_W and win_h == WINDOW_H:
        view = (1.0, 0.0, 0.0)
    _FULLSCREEN["view"] = view
    return want


_SCALE_BUF: dict = {}


def present(screen: pygame.Surface, scene: pygame.Surface,
            view: tuple[float, float, float] | None = None):
    """把 1440×810 逻辑画面呈现到实际窗口表面（全屏时等比缩放并加黑边居中）。"""
    win_w, win_h = screen.get_size()
    if win_w == WINDOW_W and win_h == WINDOW_H:
        screen.blit(scene, (0, 0))
        return
    scale, ox, oy = view if view is not None else compute_view(win_w, win_h)
    if ox > 0.5 or oy > 0.5:
        screen.fill((0, 0, 0))
    sw = max(1, int(round(WINDOW_W * scale)))
    sh = max(1, int(round(WINDOW_H * scale)))
    dest = _SCALE_BUF.get((sw, sh))
    if dest is None:
        _SCALE_BUF.clear()
        dest = pygame.Surface((sw, sh))
        _SCALE_BUF[(sw, sh)] = dest
    pygame.transform.smoothscale(scene, (sw, sh), dest)
    screen.blit(dest, (int(round(ox)), int(round(oy))))


def handle_f11_event(state: dict, event) -> bool:
    """F11 按下 / 松开：按住期间忽略系统按键重复，避免全屏反复切换闪动。"""
    if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
        if not state.get("f11_down"):
            state["f11_down"] = True
            toggle_fullscreen()
        return True
    if event.type == pygame.KEYUP and event.key == pygame.K_F11:
        state["f11_down"] = False
        return True
    return False


def handle_keydown(key: int) -> bool:
    """F11 切换窗口/全屏；返回是否处理。不设置置顶，保持普通窗口共存行为。"""
    if key == pygame.K_F11:
        toggle_fullscreen()
        return True
    return False


_MEASURE_FONTS: dict | None = None


def measure_fonts() -> dict:
    """高度测量用字体缓存（与界面同字号），不依赖窗口是否已创建。"""
    global _MEASURE_FONTS
    if _MEASURE_FONTS is None:
        if not pygame.font.get_init():
            pygame.font.init()
        _MEASURE_FONTS = make_fonts()
    return _MEASURE_FONTS


def status_visible(state: dict | None, now: float | None = None) -> bool:
    """绿色提示当前是否仍在显示（设置后 2 秒内）。"""
    if not state or not state.get("status"):
        return False
    now = time.monotonic() if now is None else now
    return now - state.get("status_at", now) <= STATUS_FADE_SEC


def panel_metrics(name: str, state: dict | None = None,
                  now: float | None = None) -> dict:
    """按当前内容计算浮窗布局：提示折行、状态行数，以及所需的最小高度。

    高度只在显示不下时才增加，而不是固定预留一大块：
      固定内容底部 + 底边留白 = 基础高度（「关闭开发者模式」按钮仅开启时计入）
      设置面板灰色提示按面板宽度折行，每多一行加高一行
      绿色状态提示可见时按折行数追加；2 秒后消失，面板随之收紧
    """
    state = state or {}
    now = time.monotonic() if now is None else now
    small = measure_fonts()["small"]
    max_w = PANEL_W - 32

    y = PANEL_CONTENT_BOTTOM.get(name, PANEL_H)
    if name == "settings" and state.get("dev_mode"):
        # 关闭开发者模式时不显示该按钮，面板也不为它留空
        y = max(y, SETTINGS_BTNS["dev_off"].bottom - PANEL_Y)

    tip_y, tip_lines = None, []
    if name == "settings":
        tip_y = y + PANEL_TIP_GAP
        tip_lines = wrap_text_lines(PANEL_TIP_TEXT, small, max_w, STATUS_MAX_LINES)
        y = tip_y + len(tip_lines) * PANEL_TIP_LINE_H

    status_y = y + PANEL_STATUS_GAP
    status_lines: list[str] = []
    if status_visible(state, now):
        status_lines = wrap_text_lines(state["status"], small, max_w, STATUS_MAX_LINES)
        text_h = small.size("测")[1]
        bottom = status_y + (len(status_lines) - 1) * STATUS_LINE_H + text_h
    else:
        bottom = y
    return {
        "height": int(bottom + PANEL_PAD_BOTTOM),
        "tip_y": tip_y, "tip_lines": tip_lines,
        "status_y": status_y, "status_lines": status_lines,
    }


def get_panel_rect(name: str | None = None, state: dict | None = None,
                   now: float | None = None) -> pygame.Rect:
    """面板矩形：高度按内容自适应；不传 state 时返回紧凑的基础高度。"""
    name = name or "settings"
    h = panel_metrics(name, state, now)["height"]
    return pygame.Rect(PANEL_X, PANEL_Y, PANEL_W, h)


def visible_panel(state: dict, mouse: tuple[int, int], now: float) -> str | None:
    """返回当前应显示的面板名：'add' / 'settings' / None。

    钉住优先；其次悬停对应顶部按钮；最后是浮出后的宽限窗口（需鼠标仍在面板内）。
    """
    pinned = state.get("panel")
    if pinned:
        return pinned
    if state.get("pinned"):
        return state.get("hover_panel") or "settings"
    if SETTINGS_BTN.collidepoint(mouse):
        return "settings"
    if ADD_BTN.collidepoint(mouse):
        return "add"
    if BG_BTN.collidepoint(mouse):
        return "bg"
    if now < state.get("hide_at", 0):
        return state.get("hover_panel") or "settings"
    return None


def is_panel_visible(state: dict, mouse: tuple[int, int], now: float) -> bool:
    return visible_panel(state, mouse, now) is not None


_NOTE_UID = 0          # 单调递增的唯一 id，避免 Python 复用 id() 造成判定状态串键


class NoteKey:
    def __init__(self, kind: str, rect: pygame.Rect):
        global _NOTE_UID
        _NOTE_UID += 1
        self.uid = _NOTE_UID
        self.kind = kind
        self.rect = rect
        self.hint = False
        self.rotation = 0.0        # 编辑模式旋转角度（度），可无限累加
        self._draw_key = None
        self._draw_surf = None
        self._rot_key = None
        self._rot_surf = None

    def draw(self, screen: pygame.Surface, assets: dict, edit_mode: bool = False):
        base = assets[self.kind][1] if self.hint else assets[self.kind][0]
        w = max(1, self.rect.width)
        # 优先从原始分辨率贴图缩放（放大时不糊）；找不到则退回已缩放的 base
        raw = None
        for (pack, kind, hint), surf in _RAW_ASSETS.items():
            if kind == self.kind and hint == self.hint and surf.get_width() > base.get_width():
                if raw is None or surf.get_width() > raw.get_width():
                    raw = surf
        src = raw if raw is not None else base
        size = (w, max(1, int(round(src.get_height() * w / float(src.get_width())))))
        # 素材版本进缓存键：切换资源包/恢复默认后即使尺寸相同也会重算贴图
        key = (self.kind, self.hint, size, src.get_width(), _ASSET_VERSION)
        if key != self._draw_key:
            self._draw_surf = hq_scale(src, size)
            self._draw_key = key
        surf = self._draw_surf
        # 旋转：整度缓存，绕图中心旋转后居中贴回；用插值旋转避免边缘锯齿台阶
        if self.rotation:
            deg = int(round(self.rotation)) % 360
            if self._rot_key != (key, deg):
                self._rot_surf = rotate_hq(surf, deg)
                self._rot_key = (key, deg)
            surf = self._rot_surf
        center = (self.rect.x + size[0] / 2.0, self.rect.y + size[1] / 2.0)
        screen.blit(surf, (int(round(center[0] - surf.get_width() / 2.0)),
                           int(round(center[1] - surf.get_height() / 2.0))))
        if edit_mode:
            # 左上红：删除；顶部中：旋转；右下白：缩放。深色外环 2px 让手柄与亮色按键拉开边界
            r = handle_radius(self)
            m = r + 3
            dx, dy = int(self.rect.left + m), int(self.rect.top + m)
            aa_circle_box(screen, HANDLE_DELETE, HANDLE_RING, (dx, dy), r + 2, 2)
            cx0 = int((self.rect.left + self.rect.right) / 2)
            cy0 = int(self.rect.top + m)
            aa_circle_box(screen, HANDLE_ROTATE, HANDLE_RING, (cx0, cy0), r + 2, 2)
            rx, ry = int(self.rect.right - m), int(self.rect.bottom - m)
            aa_circle_box(screen, HANDLE_RESIZE, HANDLE_RING, (rx, ry), r + 2, 2)


def handle_radius(note: NoteKey) -> int:
    """手柄半径随按键缩放变化，并夹在可点击范围内。"""
    ratio = note.rect.width / float(KEY_WIDTH)
    return max(4, min(14, int(round(6 * ratio))))


def resize_handle(note: NoteKey) -> pygame.Rect:
    """手柄热区与绘制出的白点完全对齐。"""
    m = handle_radius(note) + 3
    cx, cy = note.rect.right - m, note.rect.bottom - m
    return pygame.Rect(cx - m, cy - m, 2 * m, 2 * m)


def delete_handle(note: NoteKey) -> pygame.Rect:
    """左上红色 × 手柄：编辑模式下点击删除该键。"""
    m = handle_radius(note) + 3
    return pygame.Rect(note.rect.left, note.rect.top, 2 * m, 2 * m)


def rotate_handle(note: NoteKey) -> pygame.Rect:
    """顶部中间橙色 ⟳ 手柄：拖动可无限旋转。"""
    m = handle_radius(note) + 3
    cx = int((note.rect.left + note.rect.right) / 2)
    return pygame.Rect(cx - m, note.rect.top, 2 * m, 2 * m)


def rotated_surface_size(note: NoteKey) -> tuple[int, int]:
    """旋转后图片的实际尺寸（用于居中计算）。"""
    surf = note._rot_surf if note._rot_key is not None else note._draw_surf
    return surf.get_size() if surf is not None else (note.rect.width, note.rect.height)


def note_center(note: NoteKey) -> tuple[float, float]:
    """按键视觉中心：以 rect 为准，旋转绕此点进行。"""
    return (note.rect.x + note.rect.width / 2.0,
            note.rect.y + note.rect.height / 2.0)


# ---------- 判定线 ----------
class JudgeLine:
    """可独立编辑的判定线：颜色 + 粗细 + 旋转角（逆时针为正）；长度无限长。"""

    def __init__(self, rect: pygame.Rect, color: str = LINE_DEFAULT_COLOR):
        global _NOTE_UID
        _NOTE_UID += 1
        self.uid = _NOTE_UID
        src = pygame.Rect(rect)
        cx, cy = src.center
        self.rect = pygame.Rect(0, 0, LINE_LENGTH, max(1, src.height))
        self.rect.center = (cx, cy)
        self.color = color if color in LINE_COLORS else LINE_DEFAULT_COLOR
        self.rotation = 0.0

    def draw(self, screen: pygame.Surface):
        """无限长判定线：按旋转后的粗条多边形裁剪到窗口再绘制，任意角度都贯穿屏幕。"""
        col = LINE_COLORS.get(self.color, LINE_COLORS[LINE_DEFAULT_COLOR])
        cx, cy = line_center(self)
        half_w = LINE_LENGTH / 2.0
        half_h = max(1, self.rect.height) / 2.0
        corners = []
        for lx, ly in ((-half_w, -half_h), (half_w, -half_h),
                       (half_w, half_h), (-half_w, half_h)):
            dx, dy = _line_vec_to_screen(lx, ly, self.rotation)
            corners.append((cx + dx, cy + dy))
        sw, sh = screen.get_size()
        poly = _clip_polygon_to_rect(corners, (0.0, 0.0, float(sw), float(sh)))
        if len(poly) < 3:
            return
        pts = [(int(round(x)), int(round(y))) for x, y in poly]
        try:
            pygame.gfxdraw.filled_polygon(screen, pts, col)
            pygame.gfxdraw.aapolygon(screen, pts, col)
        except (pygame.error, ValueError):
            pygame.draw.polygon(screen, col, pts)


def _clip_polygon_to_rect(points, rect) -> list[tuple[float, float]]:
    """Sutherland–Hodgman：把凸多边形裁剪到矩形 (x0, y0, x1, y1) 内。"""
    x0, y0, x1, y1 = rect

    def clip(poly, inside, intersect):
        if not poly:
            return []
        out = []
        prev = poly[-1]
        prev_in = inside(prev)
        for cur in poly:
            cur_in = inside(cur)
            if cur_in:
                if not prev_in:
                    out.append(intersect(prev, cur))
                out.append(cur)
            elif prev_in:
                out.append(intersect(prev, cur))
            prev, prev_in = cur, cur_in
        return out

    def ix(x):
        def f(a, b):
            dx = b[0] - a[0]
            if abs(dx) < 1e-9:
                return (x, a[1])
            t = (x - a[0]) / dx
            return (x, a[1] + (b[1] - a[1]) * t)
        return f

    def iy(y):
        def f(a, b):
            dy = b[1] - a[1]
            if abs(dy) < 1e-9:
                return (a[0], y)
            t = (y - a[1]) / dy
            return (a[0] + (b[0] - a[0]) * t, y)
        return f

    poly: list[tuple[float, float]] = list(points)
    poly = clip(poly, lambda p: p[0] >= x0, ix(x0))
    poly = clip(poly, lambda p: p[0] <= x1, ix(x1))
    poly = clip(poly, lambda p: p[1] >= y0, iy(y0))
    poly = clip(poly, lambda p: p[1] <= y1, iy(y1))
    return poly


def line_center(line: JudgeLine) -> tuple[float, float]:
    return (line.rect.x + line.rect.width / 2.0,
            line.rect.y + line.rect.height / 2.0)


def _line_vec_to_screen(vx: float, vy: float, rotation: float) -> tuple[float, float]:
    """局部向量 -> 屏幕向量（与 pygame.transform.rotate 同向：正角视觉逆时针）。"""
    rad = math.radians(rotation)
    c, s = math.cos(rad), math.sin(rad)
    return (vx * c + vy * s, -vx * s + vy * c)


def _line_vec_to_local(vx: float, vy: float, rotation: float) -> tuple[float, float]:
    """屏幕向量 -> 局部向量（上一函数的逆变换）。"""
    rad = math.radians(rotation)
    c, s = math.cos(rad), math.sin(rad)
    return (vx * c - vy * s, vx * s + vy * c)


def line_local_point(line: JudgeLine, mouse: tuple[int, int]) -> tuple[float, float]:
    cx, cy = line_center(line)
    return _line_vec_to_local(mouse[0] - cx, mouse[1] - cy, line.rotation)


def line_hit(line: JudgeLine, mouse: tuple[int, int], pad: int = 4) -> bool:
    """点是否落在（旋转后的）无限长判定线上；细线上下额外放宽到 10px 便于拖动。"""
    _lx, ly = line_local_point(line, mouse)
    half_h = max(line.rect.height / 2.0 + pad, 10.0)
    return abs(ly) <= half_h


def line_handle_centers(line: JudgeLine) -> dict[str, tuple[float, float]]:
    """四个手柄的屏幕坐标：上/下调粗细，橙点旋转，红点删除（随线一起旋转）。

    判定线无限长，左右端点不可见，因此删除 / 旋转手柄放在线中心两侧固定偏移处。
    """
    h = line.rect.height
    cx, cy = line_center(line)
    r = LINE_HANDLE_R
    m = r + 5
    local = {
        "top": (0.0, -h / 2.0 - m),
        "bottom": (0.0, h / 2.0 + m),
        "delete": (-float(LINE_GIZMO_OFFSET), -h / 2.0 - m),
        "rotate": (float(LINE_GIZMO_OFFSET), -h / 2.0 - m),
    }
    raw = {}
    for name, (lx, ly) in local.items():
        dx, dy = _line_vec_to_screen(lx, ly, line.rotation)
        raw[name] = (cx + dx, cy + dy)
    # 线中心靠近窗口边缘时整组手柄平移回窗口内（保持相对位置），
    # 避免逐个夹边后手柄叠在一起导致点不到。
    xs = [p[0] for p in raw.values()]
    ys = [p[1] for p in raw.values()]
    margin = LINE_HANDLE_MARGIN
    sx = 0.0
    if min(xs) < margin:
        sx = margin - min(xs)
    elif max(xs) > WINDOW_W - margin:
        sx = (WINDOW_W - margin) - max(xs)
    sy = 0.0
    if min(ys) < margin:
        sy = margin - min(ys)
    elif max(ys) > WINDOW_H - margin:
        sy = (WINDOW_H - margin) - max(ys)
    return {name: (x + sx, y + sy) for name, (x, y) in raw.items()}


LINE_HANDLE_ORDER = ("delete", "rotate", "top", "bottom")


def line_handle_at(line: JudgeLine, mouse: tuple[int, int]) -> str | None:
    """返回命中的手柄名；删除 / 旋转优先于上下缩放，避免细线处互相遮挡。"""
    hit_r = LINE_HANDLE_R + 4
    centers = line_handle_centers(line)
    for name in LINE_HANDLE_ORDER:
        hx, hy = centers[name]
        if (mouse[0] - hx) ** 2 + (mouse[1] - hy) ** 2 <= hit_r * hit_r:
            return name
    return None


def resize_line_rect(start_rect: pygame.Rect, rotation: float, handle: str,
                     start_mouse: tuple[int, int], mouse: tuple[int, int]) -> pygame.Rect:
    """上下调整判定线粗细（长度恒为无限长），对侧边锚定不动；左右方向不响应。

    鼠标位移先换算到判定线局部坐标：旋转后的线也沿垂直自身方向变粗 / 变细。
    """
    if handle not in ("top", "bottom"):
        return start_rect.copy()
    _dlx, dly = _line_vec_to_local(mouse[0] - start_mouse[0],
                                   mouse[1] - start_mouse[1], rotation)
    h0 = start_rect.height
    cx, cy = float(start_rect.centerx), float(start_rect.centery)
    h = h0
    if handle == "bottom":
        h = max(LINE_MIN_THICK, min(LINE_MAX_THICK, int(round(h0 + dly))))
        sx, sy = _line_vec_to_screen(0.0, (h - h0) / 2.0, rotation)
        cx, cy = cx + sx, cy + sy
    elif handle == "top":
        h = max(LINE_MIN_THICK, min(LINE_MAX_THICK, int(round(h0 - dly))))
        sx, sy = _line_vec_to_screen(0.0, (h0 - h) / 2.0, rotation)
        cx, cy = cx + sx, cy + sy
    return pygame.Rect(int(round(cx - LINE_LENGTH / 2.0)),
                       int(round(cy - h / 2.0)), LINE_LENGTH, h)


def clamp_line_rect(rect: pygame.Rect, rotation: float = 0.0) -> pygame.Rect:
    """把判定线中心夹在窗口内：无限长线只要中心在窗口内，任意角度都会穿过窗口。"""
    out = rect.copy()
    out.width = LINE_LENGTH
    cx = min(max(rect.centerx, 0), WINDOW_W)
    cy = min(max(rect.centery, 0), WINDOW_H)
    out.center = (int(round(cx)), int(round(cy)))
    return out


def default_line_rect(index: int = 0) -> pygame.Rect:
    """新判定线默认放在游玩区底部附近（Phigros 判定线位置），无限长，多条轻微错开。"""
    r = pygame.Rect(0, 0, LINE_LENGTH, LINE_DEFAULT_H)
    r.center = (WINDOW_W // 2, PLAY_AREA.bottom - 110 + 24 * (index % 5))
    return clamp_line_rect(r, 0.0)


def add_line(lines: list[JudgeLine], color: str = LINE_DEFAULT_COLOR) -> tuple[JudgeLine, str]:
    """添加一条判定线：默认白，可指定 黄 / 蓝 / 白。"""
    line = JudgeLine(default_line_rect(len(lines)), color)
    lines.append(line)
    return line, f"已添加{line.color}色判定线 · 当前共 {len(lines)} 条"


def rotation_from_drag(start_rotation: float, start_angle: float, cur_angle: float) -> float:
    """旋转手柄拖动结果：角度增量取最短弧，并取反以匹配 pygame 逆时针为正的旋转方向。"""
    delta = cur_angle - start_angle
    while delta > 180:
        delta -= 360
    while delta < -180:
        delta += 360
    return start_rotation - delta


def draw_line_handles(screen: pygame.Surface, line: JudgeLine):
    """编辑模式手柄：上下白点调粗细、橙点旋转、红点删除。"""
    centers = line_handle_centers(line)
    r = LINE_HANDLE_R + 2
    for name, color in (("top", HANDLE_RESIZE), ("bottom", HANDLE_RESIZE),
                        ("rotate", HANDLE_ROTATE), ("delete", HANDLE_DELETE)):
        hx, hy = centers[name]
        aa_circle_box(screen, color, HANDLE_RING, (int(round(hx)), int(round(hy))), r, 2)


def random_note_rect(kind: str, assets: dict, rng: random.Random,
                     occupied: list[pygame.Rect], attempts: int = 400) -> pygame.Rect:
    """随机放置：优先无重叠(带6px间距)；空间不足时允许重叠。"""
    w, h = KEY_WIDTH, assets[kind][2]
    x0 = max(0, RANDOM_AREA.x)
    y0 = max(0, RANDOM_AREA.y)
    x1 = max(x0, min(WINDOW_W, RANDOM_AREA.right) - w)
    y1 = max(y0, min(WINDOW_H, RANDOM_AREA.bottom) - h)
    best, best_overlap = None, None
    for _ in range(attempts):
        r = pygame.Rect(rng.randint(x0, x1), rng.randint(y0, y1), w, h)
        pad = r.inflate(12, 12)
        if all(not pad.colliderect(o) for o in occupied):
            return r
        # 试满仍无空位：挑与已有键重叠最少的采样点，避免新键全堆在同一处
        overlap = 0
        for o in occupied:
            c = pad.clip(o)
            overlap += c.width * c.height
        if best_overlap is None or overlap < best_overlap:
            best, best_overlap = r, overlap
    return best


def add_notes(notes: list[NoteKey], kind: str, count: int, mode: str,
              assets: dict, rng: random.Random | None = None) -> tuple[list[NoteKey], str]:
    """添加按键：单次上限 MAX_BATCH(10)，总量不限，mode = same | random。"""
    rng = rng or random.Random()
    n = max(1, min(MAX_BATCH, int(count)))
    added = []
    occupied = [k.rect for k in notes]
    if mode == "same":
        base = pygame.Rect(0, 0, KEY_WIDTH, assets[kind][2])
        base.center = PLAY_AREA.center
        for _ in range(n):
            r = base.copy()
            added.append(NoteKey(kind, r))
            occupied.append(r)
    else:
        for _ in range(n):
            r = random_note_rect(kind, assets, rng, occupied)
            added.append(NoteKey(kind, r))
            occupied.append(r)
    notes.extend(added)
    msg = f"已添加 {n} 个 {kind} · 当前共 {len(notes)} 个"
    return added, msg


def mark_hint_states(notes: list[NoteKey], tol: int = SAME_LINE_TOL,
                     assets: dict | None = None) -> list[bool]:
    """同一水平线的按键使用双押图。

    以「可见横条」的垂直中心为基准，而不是 rect.centery —— rect 高度包含双押
    提示的黄边区域，直接用它会让不同高度的按键误判/漏判。传入 assets 时按实际
    绘制的横条中心比较；未传时退回 rect 中心（兼容旧调用）。
    """
    centers = [note_visual_center(n, assets, kind_hint=False)[1] if assets
               else n.rect.centery for n in notes]
    flags = []
    for i, c in enumerate(centers):
        hit = any(i != j and abs(c - centers[j]) <= tol for j in range(len(notes)))
        flags.append(hit)
        notes[i].hint = hit
    return flags


def scaled_from_drag(start_rect: pygame.Rect, start_mouse: tuple[int, int],
                     mouse: tuple[int, int]) -> pygame.Rect:
    """右下角手柄斜向拖动 -> 等比缩放。"""
    dx = mouse[0] - start_mouse[0]
    dy = mouse[1] - start_mouse[1]
    scale = 1.0 + (dx + dy) / float(start_rect.w + start_rect.h)
    scale = min(MAX_SCALE, max(MIN_SCALE, scale))
    w = max(60, int(round(start_rect.w * scale)))
    h = max(18, int(round(start_rect.h * scale)))
    return pygame.Rect(start_rect.x, start_rect.y, w, h)


def is_hand_cursor(mouse: tuple[int, int], notes: list[NoteKey],
                   panel_visible: bool, edit_mode: bool = False,
                   lines: list[JudgeLine] | None = None) -> bool:
    """悬停界面或编辑模式下的按键 / 判定线 -> 手型光标。"""
    rects = [SETTINGS_BTN]
    if panel_visible:
        rects.extend(PANEL_BTNS.values())
    if edit_mode:
        rects.extend(n.rect for n in notes)
        if any(line_hit(line, mouse) or line_handle_at(line, mouse) for line in lines or []):
            return True
    return any(r.collidepoint(mouse) for r in rects)


def _btn_colors(kind: str, selected: bool, hover: bool) -> tuple:
    """按钮三态取色：selected 优先，其次 hover，否则静息。"""
    style = BTN_STYLES.get(kind, BTN_STYLES["default"])
    if selected:
        st = BTN_STYLES["selected"]
        if hover:
            return st["hover_fill"], st["hover_border"], st["hover_text"]
        return st["fill"], st["border"], st["text"]
    if hover:
        return style["hover_fill"], style["hover_border"], style["hover_text"]
    return style["fill"], style["border"], style["text"]


def draw_button(screen: pygame.Surface, rect: pygame.Rect, text: str,
                font: pygame.font.Font, selected: bool = False, hover: bool = False,
                kind: str = "default"):
    """主题按钮：静息深色 / 悬停提亮 / 选中青色描边；kind=primary 为实心主操作，
    danger 悬停染红，close 为圆形关闭钮。"""
    style = BTN_STYLES.get(kind, BTN_STYLES["default"])
    fill, border, color = _btn_colors(kind, selected, hover)
    radius = style["radius"]
    if kind == "close":
        radius = min(radius, rect.height // 2)
    aa_round_box(screen, fill, border, rect, radius)
    if kind == "primary":       # 主操作顶部一条柔和高光，避免实心块发闷
        screen.fill((188, 236, 252),
                    pygame.Rect(rect.x + radius, rect.y + 1, rect.w - 2 * radius, 1))
    aa_text(screen, font, text, color, center=rect.center)


TAB_ICON_W = 16


def _draw_tab_icon(screen, kind: str, center: tuple[int, int], color, inner):
    """顶栏标签的 16px 矢量小图标：三条滑杆（设置）/ 加号（添加）/ 相框（背景）。"""
    cx, cy = center
    if kind == "gear":      # 设置：三条滑杆 + 旋钮
        for yy, kx in ((-5, -2), (0, 3), (5, -1)):
            aa_round_box(screen, color, None, pygame.Rect(cx - 7, cy + yy - 1, 14, 2), 1)
            aa_circle(screen, inner, (cx + kx, cy + yy), 3)
            aa_circle(screen, color, (cx + kx, cy + yy), 2)
    elif kind == "plus":    # 添加：粗细一致的加号
        aa_round_box(screen, color, None, pygame.Rect(cx - 6, cy - 2, 12, 4), 2)
        aa_round_box(screen, color, None, pygame.Rect(cx - 2, cy - 6, 4, 12), 2)
    else:   # 背景：圆角相框 + 太阳点（1px 细边，留出内空）
        aa_round_box(screen, None, color, pygame.Rect(cx - 8, cy - 6, 16, 13), 3, 1)
        aa_circle(screen, color, (cx - 4, cy - 2), 2)


def draw_tab_button(screen: pygame.Surface, rect: pygame.Rect, text: str, icon: str,
                    font: pygame.font.Font, active: bool = False, hover: bool = False):
    """顶栏标签：图标 + 文字；所属浮窗打开时处于激活态（青色描边）。"""
    fill, border, color = _btn_colors("default", active, hover)
    aa_round_box(screen, fill, border, rect, 8)
    label = font.render(text, True, color)
    total = TAB_ICON_W + 6 + label.get_width()
    x0 = rect.centerx - total // 2
    _draw_tab_icon(screen, icon, (x0 + TAB_ICON_W // 2, rect.centery), color, fill)
    screen.blit(label, (x0 + TAB_ICON_W + 6, rect.centery - label.get_height() // 2))


def draw_panel_shadow(screen: pygame.Surface, panel: pygame.Rect,
                      radius: int = GLASS_RADIUS):
    """三层柔和投影：让玻璃与背景图拉开层次，叠在纯黑上几乎不可见。"""
    for grow, alpha in PANEL_SHADOW:
        r = panel.inflate(grow * 2, grow * 2).move(0, 3 + grow // 2)
        aa_round_box(screen, (0, 0, 0, alpha), None, r, radius + grow)


def draw_panel_frame(screen: pygame.Surface, panel: pygame.Rect, fonts: dict,
                     title: str, mouse: tuple[int, int],
                     close_rect: pygame.Rect | None = None):
    """浮窗外框：投影 + 深色玻璃 + 边线 + 青色标题短标 + 粗体标题 + 圆形关闭钮。"""
    draw_panel_shadow(screen, panel)
    aa_round_box(screen, GLASS_FILL, GLASS_BORDER, panel, GLASS_RADIUS)
    aa_round_box(screen, ACCENT_SOFT, None,
                 pygame.Rect(panel.x + 7, panel.y + 16, 3, 15), 2)
    screen.blit(fonts["title"].render(title, True, TEXT_PRIMARY),
                (panel.x + 16, panel.y + 9))
    if close_rect is not None:
        draw_button(screen, close_rect, "×", fonts["small"],
                    hover=close_rect.collidepoint(mouse), kind="close")


def draw_section_label(screen: pygame.Surface, fonts: dict, text: str, x: int, y: int):
    """分区小标签：13px 冷灰 + 左侧 3px 青灰短标，弱化层级不与数值抢视线。"""
    label = fonts["tiny"].render(text, True, TEXT_SECONDARY)
    bar = pygame.Rect(x - 10, y + max(0, (label.get_height() - 10) // 2), 3, 10)
    aa_round_box(screen, ACCENT_SOFT, None, bar, 2)
    screen.blit(label, (x, y))


def marquee_offset(total_w: int, view_w: int, now: float,
                   speed: float = 46.0, pause: float = 1.3) -> float:
    """跑马灯位移：滚到末尾停一会，再滚回开头，两端都有停顿。

    total_w <= view_w 时返回 0（不滚动）。
    """
    span = total_w - view_w
    if span <= 0:
        return 0.0
    travel = span / speed
    cycle = 2.0 * (travel + pause)
    t = now % cycle
    if t < travel:                       # 向右滚动
        return t * speed
    if t < travel + pause:               # 到末尾，停一会
        return float(span)
    if t < 2 * travel + pause:           # 滚回开头
        return span - (t - travel - pause) * speed
    return 0.0                            # 回到开头，停一会


def draw_marquee_button(screen: pygame.Surface, rect: pygame.Rect, text: str,
                        font: pygame.font.Font, hover: bool = False,
                        now: float | None = None, kind: str = "default"):
    """按钮文字超宽时横向滚动（裁剪在按钮内），未超宽则居中。"""
    style = BTN_STYLES.get(kind, BTN_STYLES["default"])
    fill, border, color = _btn_colors(kind, False, hover)
    aa_round_box(screen, fill, border, rect, style["radius"])
    label = font.render(text, True, color)
    inner = rect.inflate(-14, 0)
    if label.get_width() <= inner.width:
        screen.blit(label, label.get_rect(center=rect.center))
        return
    now = time.monotonic() if now is None else now
    offset = marquee_offset(label.get_width(), inner.width, now)
    prev_clip = screen.get_clip()
    screen.set_clip(inner)
    screen.blit(label, (inner.left - offset, rect.centery - label.get_height() // 2))
    screen.set_clip(prev_clip)


DEV_LOG_MAX = 200


def dev_log(state: dict, text: str, level: str = "INFO"):
    """向开发者模式实时日志追加一条带时间戳的记录（环形缓冲）。"""
    log = state.setdefault("dev_log", [])
    stamp = time.strftime("%H:%M:%S")
    log.append(f"[{stamp}] {level} {text}")
    if len(log) > DEV_LOG_MAX:
        del log[:len(log) - DEV_LOG_MAX]


def wrap_text_lines(text: str, font, max_w: int, max_lines: int = 4) -> list[str]:
    """按像素宽度把文本折行（中英文混排均可），用于浮窗底部提示。

    与走马灯相反：这里把长提示完整换行显示，超出 max_lines 时才用末行省略号。
    """
    if not text:
        return []
    lines: list[str] = []
    cur = ""
    for ch in str(text):
        trial = cur + ch
        if cur and font.size(trial)[0] > max_w:
            lines.append(cur)
            cur = ch
        else:
            cur = trial
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and font.size(last + "…")[0] > max_w:
            last = last[:-1]
        lines[-1] = last + "…"
    return lines


def draw_status_text(screen, fonts, state: dict, panel: pygame.Rect,
                     y: int, now: float | None = None):
    """浮窗底部绿色提示：按面板宽度换行，显示 2 秒后自动消失。"""
    now = time.monotonic() if now is None else now
    if "status_at" not in state:      # 直接调用绘制（测试/预览）时默认立即显示
        state["status_at"] = now
    if not state.get("status") or now - state.get("status_at", 0.0) > STATUS_FADE_SEC:
        return
    font = fonts["small"]
    lines = wrap_text_lines(state["status"], font, panel.width - 32, STATUS_MAX_LINES)
    for i, line in enumerate(lines):
        screen.blit(font.render(line, True, MINT),
                    (panel.x + 16, y + i * STATUS_LINE_H))


class DevWindow:
    """独立 Windows 调试窗口（SDL2 多窗口）：比主窗口浮层更宽，含实时日志。

    仅开发者模式开启时创建；窗口标题栏 × 关闭时自动关闭开发者模式。
    """

    WIDTH, HEIGHT = 900, 720

    def __init__(self, font):
        from pygame._sdl2.video import Window, Renderer, Texture
        self._Texture = Texture
        self.window = Window(title="PhigrosNote · 开发者调试", size=(self.WIDTH, self.HEIGHT))
        self.renderer = Renderer(self.window)
        self.font = font
        self.line_h = 19
        self.pad = 10
        self.cache: dict[tuple, object] = {}

    def _texture(self, text: str, color):
        key = (text, color)
        tex = self.cache.get(key)
        if tex is None:
            surf = self.font.render(text, True, color)
            tex = self._Texture.from_surface(self.renderer, surf)
            self.cache[key] = tex
        return tex

    def update(self, lines: list[tuple[str, tuple]]):
        r = self.renderer
        r.draw_color = (12, 12, 16, 255)
        r.clear()
        y = self.pad
        for text, color in lines:
            # 每行按窗口宽度折行，保证长路径/日志完整可见（无省略号）
            for piece in wrap_text_lines(text, self.font, self.WIDTH - 2 * self.pad,
                                         max_lines=6):
                tex = self._texture(piece, color)
                r.blit(tex, pygame.Rect(self.pad, y, tex.width, tex.height))
                y += self.line_h
        r.present()

    def wants_close(self, event) -> bool:
        return (event.type == pygame.WINDOWCLOSE
                and getattr(event, "window", None) is self.window)

    def destroy(self):
        try:
            for tex in self.cache.values():
                tex.destroy()
            self.cache.clear()
            self.renderer = None
            self.window.destroy()
        except Exception:
            pass


def dev_window_lines(state: dict, notes: list, mouse: tuple[int, int],
                     effects: list | None) -> list[tuple[str, tuple]]:
    """构造独立调试窗口的显示行：状态信息 + 实时日志。"""
    cfg = state.get("bg") or default_bg_config()
    path = cfg.get("path") or ""
    orig = dev_image_size(path)
    surf = background_surface(cfg, (WINDOW_W, WINDOW_H))
    cache_key = _BG_CACHE.get("key")
    cached = bool(path) and bool(cache_key) and cache_key[0] == path
    counts = {k: sum(1 for n in notes if n.kind == k) for k in KINDS}
    hints = sum(1 for n in notes if n.hint)
    orig_s = f"{orig[0]}x{orig[1]}" if orig else "-"
    fit_s = f"{surf.get_width()}x{surf.get_height()}" if surf else "-"
    gold = (255, 190, 80)
    normal = (205, 210, 215)
    lines = [
        ("DEV · 实时调试（关闭此窗口即退出开发者模式）", gold),
        (f"FPS {state.get('fps', 0):.0f}   鼠标 {mouse[0]},{mouse[1]}   "
         f"窗口 {WINDOW_W}x{WINDOW_H}", normal),
        (f"当前图：{os.path.basename(path) or '无'}", normal),
        (f"路径：{path or '-'}", normal),
        (f"原图：{orig_s}  适配：{fit_s}  适应：{cfg.get('fit')}", normal),
        (f"缓存：{'命中' if cached else '未命中'}  毛玻璃：{cfg.get('blur')}  "
         f"蒙版：{format_hex(cfg.get('mask'))}", normal),
        (f"蒙版α：{cfg.get('mask_alpha')}  背景α：{cfg.get('opacity')}  "
         f"HSV：{[round(v, 1) for v in cfg_mask_hsv(cfg)]}", normal),
        (f"按键：{len(notes)}  Tap {counts.get('Tap', 0)} / Drag {counts.get('Drag', 0)}"
         f" / Flick {counts.get('Flick', 0)}  双押 {hints}", normal),
        (f"添加：{state.get('kind')} x{state.get('count')} {state.get('mode')}  "
         f"编辑：{'是' if state.get('edit_mode') else '否'}", normal),
        (f"资源包：{state.get('pack_name', '默认')}  特效：{state.get('fx_color')}"
         f"/{state.get('fx_layer')}  活跃 {len(effects or [])}", normal),
        (f"判定 armed {len(state.get('flick_armed', set()))} / "
         f"seg {len(state.get('flick_seg', {}))} / drag {len(state.get('drag_last', {}))}  "
         f"删除：{state.get('delete_on_click')}", normal),
        ("── 实时日志 ──", gold),
    ]
    log = state.get("dev_log", [])
    for line in log[-14:]:
        lines.append((line, normal))
    return lines


def draw_dev_panel(screen: pygame.Surface, fonts: dict, state: dict,
                   notes: list, mouse: tuple[int, int], effects: list | None = None):
    """开发者模式调试面板：仅在开关打开时由主循环调用，关闭时零开销。"""
    cfg = state.get("bg") or default_bg_config()
    path = cfg.get("path") or ""
    orig = dev_image_size(path)
    surf = background_surface(cfg, screen.get_size())
    cache_key = _BG_CACHE.get("key")
    cached = bool(path) and bool(cache_key) and cache_key[0] == path
    counts = {k: sum(1 for n in notes if n.kind == k) for k in KINDS}
    hints = sum(1 for n in notes if n.hint)
    orig_s = f"{orig[0]}x{orig[1]}" if orig else "-"
    fit_s = f"{surf.get_width()}x{surf.get_height()}" if surf else "-"
    lines = [
        ("DEV · 调试信息", (255, 190, 80)),
        (f"FPS {state.get('fps', 0):.0f}   鼠标 {mouse[0]},{mouse[1]}   "
         f"窗口 {screen.get_width()}x{screen.get_height()}", None),
        (f"当前图：{os.path.basename(path) or '无'}", None),
        (f"路径：{path or '-'}", None),
        (f"原图：{orig_s}  适配：{fit_s}  适应：{cfg.get('fit')}", None),
        (f"缓存：{'命中' if cached else '未命中'}  毛玻璃：{cfg.get('blur')}  "
         f"蒙版：{format_hex(cfg.get('mask'))}", None),
        (f"蒙版α：{cfg.get('mask_alpha')}  背景α：{cfg.get('opacity')}  "
         f"HSV：{[round(v, 1) for v in cfg_mask_hsv(cfg)]}", None),
        (f"按键：{len(notes)}  Tap {counts.get('Tap', 0)} / Drag {counts.get('Drag', 0)}"
         f" / Flick {counts.get('Flick', 0)}  双押 {hints}", None),
        (f"添加：{state.get('kind')} x{state.get('count')} {state.get('mode')}  "
         f"编辑：{'是' if state.get('edit_mode') else '否'}", None),
        (f"资源包：{state.get('pack_name', '默认')}  特效：{state.get('fx_color')}"
         f"/{state.get('fx_layer')}  活跃 {len(effects or [])}", None),
        (f"判定 armed {len(state.get('flick_armed', set()))} / "
         f"seg {len(state.get('flick_seg', {}))} / drag {len(state.get('drag_last', {}))}  "
         f"删除：{state.get('delete_on_click')}", None),
        ("连点数量框 10 次可关闭开发者模式", (150, 150, 160)),
    ]
    pad, lh = 10, 17
    w, h = 420, len(lines) * lh + pad * 2
    x, y = screen.get_width() - w - 12, screen.get_height() - h - 12
    overlay = pygame.Surface((w, h), pygame.SRCALPHA)
    overlay.fill((8, 8, 12, 225))
    pygame.draw.rect(overlay, (255, 190, 80, 180), overlay.get_rect(), 1)
    screen.blit(overlay, (x, y))
    for i, (text, color) in enumerate(lines):
        t = fonts["small"].render(_dev_text(text, fonts["small"], w - 2 * pad),
                                  True, color or (210, 210, 215))
        screen.blit(t, (x + pad, y + pad + i * lh))


def draw_scene(screen: pygame.Surface, notes: list[NoteKey], assets: dict,
               fonts: dict, state: dict, mouse: tuple[int, int], panel_visible: bool,
               effects: list | None = None, fx_frames: dict | None = None,
               lines: list[JudgeLine] | None = None):
    draw_background(screen, state)
    edit_mode = state.get("edit_mode", False)
    # 判定线画在按键下层（音符落在判定线上方），编辑手柄同样垫在按键之下
    for line in lines or []:
        line.draw(screen)
    if edit_mode:
        for line in lines or []:
            draw_line_handles(screen, line)
    fx_behind = state.get("fx_layer", "后方") == "后方"
    if fx_behind and effects and fx_frames:
        draw_effects(screen, effects, fx_frames, pygame.time.get_ticks())
    for note in notes:
        note.draw(screen, assets, edit_mode=edit_mode)
    if not fx_behind and effects and fx_frames:
        draw_effects(screen, effects, fx_frames, pygame.time.get_ticks())

    # 顶栏三枚标签：图标 + 文字；当前打开的浮窗对应高亮（否则全为静息态）
    shown = state.get("panel_name") if panel_visible else None
    if panel_visible and not shown:
        shown = "settings"
    draw_tab_button(screen, SETTINGS_BTN, "设置", "gear", fonts["label"],
                    active=shown == "settings", hover=SETTINGS_BTN.collidepoint(mouse))
    draw_tab_button(screen, ADD_BTN, "添加", "plus", fonts["label"],
                    active=shown == "add", hover=ADD_BTN.collidepoint(mouse))
    draw_tab_button(screen, BG_BTN, "背景", "image", fonts["label"],
                    active=shown == "bg", hover=BG_BTN.collidepoint(mouse))
    picker = state.get("picker")
    if picker:
        draw_pack_picker(screen, fonts, picker, mouse)
        return
    name = state.get("panel_name")
    if name is None:
        if not panel_visible:
            return
        name = "settings"
    if name == "add":
        draw_add_panel(screen, fonts, state, mouse)
    elif name == "bg":
        draw_bg_panel(screen, fonts, state, mouse)
    else:
        draw_settings_panel(screen, fonts, state, mouse)


def draw_add_panel(screen, fonts, state, mouse):
    """独立的「添加」浮窗：判定键（类型 / 数量 / 分布）与判定线（颜色 / 添加）。"""
    metrics = panel_metrics("add", state)
    panel = get_panel_rect("add", state)
    draw_panel_frame(screen, panel, fonts, "添加", mouse, ADD_BTNS["close"])

    draw_section_label(screen, fonts, "判定键", PANEL_X + 16, PANEL_Y + 46)
    for key, kind in (("tap", "Tap"), ("drag", "Drag"), ("flick", "Flick")):
        draw_button(screen, ADD_BTNS[key], kind, fonts["label"],
                    selected=state["kind"] == kind, hover=ADD_BTNS[key].collidepoint(mouse))
    draw_section_label(screen, fonts, "数量", PANEL_X + 16, PANEL_Y + 112)
    draw_button(screen, ADD_BTNS["minus"], "−", fonts["label"],
                hover=ADD_BTNS["minus"].collidepoint(mouse))
    aa_round_box(screen, FIELD_FILL, FIELD_BORDER, ADD_BTNS["count"], 6)
    cnt = fonts["label"].render(str(state["count"]), True, TEXT_PRIMARY)
    screen.blit(cnt, cnt.get_rect(center=ADD_BTNS["count"].center))
    draw_button(screen, ADD_BTNS["plus"], "+", fonts["label"],
                hover=ADD_BTNS["plus"].collidepoint(mouse))
    draw_button(screen, ADD_BTNS["same"], "同一位置", fonts["label"],
                selected=state["mode"] == "same", hover=ADD_BTNS["same"].collidepoint(mouse))
    draw_button(screen, ADD_BTNS["random"], "随机分布", fonts["label"],
                selected=state["mode"] == "random", hover=ADD_BTNS["random"].collidepoint(mouse))
    draw_button(screen, ADD_BTNS["add"], "添加", fonts["label"], kind="primary",
                hover=ADD_BTNS["add"].collidepoint(mouse))
    draw_button(screen, ADD_BTNS["clear"], "清空", fonts["label"], kind="danger",
                hover=ADD_BTNS["clear"].collidepoint(mouse))

    draw_section_label(screen, fonts, "判定线", PANEL_X + 16, PANEL_Y + 270)
    for key, label in ADD_LINE_COLOR_BTNS:
        draw_button(screen, ADD_BTNS[key], label, fonts["label"],
                    selected=state.get("line_color", LINE_DEFAULT_COLOR) == label,
                    hover=ADD_BTNS[key].collidepoint(mouse))
    draw_button(screen, ADD_BTNS["add_line"], "添加判定线", fonts["label"],
                hover=ADD_BTNS["add_line"].collidepoint(mouse))
    draw_status_text(screen, fonts, state, panel, PANEL_Y + metrics["status_y"])


def draw_settings_panel(screen, fonts, state, mouse):
    """设置浮窗：特效色、层级、点击删除、编辑、资源包。"""
    metrics = panel_metrics("settings", state)
    panel = get_panel_rect("settings", state)
    draw_panel_frame(screen, panel, fonts, "设置", mouse, SETTINGS_BTNS["close"])
    if state.get("dev_mode"):          # 关闭时完全不显示，普通界面无感知
        dev = fonts["small"].render("开发者模式：开启", True, (255, 190, 80))
        screen.blit(dev, (PANEL_X + 80, PANEL_Y + 14))
        draw_button(screen, SETTINGS_BTNS["dev_off"], "关闭开发者模式", fonts["small"],
                    kind="danger", hover=SETTINGS_BTNS["dev_off"].collidepoint(mouse))

    draw_section_label(screen, fonts, "击打特效色", PANEL_X + 16, PANEL_Y + 50)
    for key, label in (("fx_yellow", "黄"), ("fx_blue", "蓝"), ("fx_random", "随机")):
        draw_button(screen, SETTINGS_BTNS[key], label, fonts["label"],
                    selected=state.get("fx_color", "随机") == label,
                    hover=SETTINGS_BTNS[key].collidepoint(mouse))
    draw_section_label(screen, fonts, "特效层级", PANEL_X + 16, PANEL_Y + 118)
    draw_button(screen, SETTINGS_BTNS["fx_back"], "按键后方", fonts["small"],
                selected=state.get("fx_layer", "后方") == "后方",
                hover=SETTINGS_BTNS["fx_back"].collidepoint(mouse))
    draw_button(screen, SETTINGS_BTNS["fx_front"], "按键前方", fonts["small"],
                selected=state.get("fx_layer", "后方") == "前方",
                hover=SETTINGS_BTNS["fx_front"].collidepoint(mouse))
    draw_section_label(screen, fonts, "点击后删除按键", PANEL_X + 16, PANEL_Y + 186)
    draw_button(screen, SETTINGS_BTNS["del_on"], "开启", fonts["small"],
                selected=state.get("delete_on_click", False),
                hover=SETTINGS_BTNS["del_on"].collidepoint(mouse))
    draw_button(screen, SETTINGS_BTNS["del_off"], "关闭", fonts["small"],
                selected=not state.get("delete_on_click", False),
                hover=SETTINGS_BTNS["del_off"].collidepoint(mouse))
    draw_button(screen, SETTINGS_BTNS["edit"],
                "编辑" if not state.get("edit_mode", False) else "退出编辑",
                fonts["label"], selected=state.get("edit_mode", False),
                hover=SETTINGS_BTNS["edit"].collidepoint(mouse))
    pack_name = state.get("pack_name", "默认")
    draw_marquee_button(screen, SETTINGS_BTNS["pack"], f"导入资源包 [{pack_name}]",
                        fonts["small"], hover=SETTINGS_BTNS["pack"].collidepoint(mouse))
    draw_button(screen, SETTINGS_BTNS["default"], "默认", fonts["small"],
                hover=SETTINGS_BTNS["default"].collidepoint(mouse))
    # 底部灰色操作提示：按面板宽度折行，不再溢出面板右边；面板高度随之加高
    for i, line in enumerate(metrics["tip_lines"]):
        tip = fonts["small"].render(line, True, TEXT_MUTED)
        screen.blit(tip, (PANEL_X + 16, PANEL_Y + metrics["tip_y"] + i * PANEL_TIP_LINE_H))
    draw_status_text(screen, fonts, state, panel, PANEL_Y + metrics["status_y"])


def format_hex(mask) -> str:
    """蒙版颜色 -> '#RRGGBB'；无蒙版返回空串。"""
    if not mask:
        return ""
    return "#{:02X}{:02X}{:02X}".format(*[int(v) & 255 for v in mask])


# 键盘按键 -> 十六进制字符。中文输入法合成期间 event.unicode 为空，
# 只有物理键码稳定可用，因此以 event.key 为主映射，保证一次按下即录入。
_HEX_KEY_CHARS = {}
for _n in range(10):
    _HEX_KEY_CHARS[getattr(pygame, f"K_{_n}")] = str(_n)
    _HEX_KEY_CHARS[getattr(pygame, f"K_KP{_n}")] = str(_n)   # 小键盘数字
for _c in "abcdef":
    _HEX_KEY_CHARS[getattr(pygame, f"K_{_c}")] = _c.upper()


def hex_char_from_key(event) -> str:
    """优先按物理键码取大写十六进制字符；非十六进制/符号一律返回空串。

    这样中文输入法合成态、大小写状态、Shift 都不会漏掉首次按键，
    且符号键（如 #）不会被键入输入框。
    """
    ch = _HEX_KEY_CHARS.get(getattr(event, "key", None))
    if ch:
        return ch
    # 兜底：键码没映射上时只接受合法的单个十六进制字符，并强制大写
    uni = (getattr(event, "unicode", "") or "").strip()
    return uni.upper() if len(uni) == 1 and uni in "0123456789abcdefABCDEF" else ""


# 输入法锁定：编辑色号时停掉 SDL 文本输入（IME 合成会吞掉字母键，
# 且按下中文标点后会把后续按键都变成 TEXTEDITING 导致完全没有输入），
# 让每个按键都直接产生 KEYDOWN + 物理键码；退出编辑时恢复。
# 注意：文本输入 API 在 pygame 2 位于 pygame.key（不是 pygame.event），
# 以前写错入口被 except 静默吞掉，导致 IME 从未真正关闭。
_IME_LOCK_ACTIVE = False


def set_hex_ime_lock(lock: bool):
    """色号输入框获得焦点时关闭中文输入法合成，失焦时恢复。"""
    global _IME_LOCK_ACTIVE
    if lock == _IME_LOCK_ACTIVE:
        return
    stop = getattr(pygame.key, "stop_text_input", None)
    start = getattr(pygame.key, "start_text_input", None)
    try:
        if stop is not None:
            stop() if lock else start()
        else:
            # 兼容极老版本：文本输入 API 曾经挂在 pygame.event 下
            pygame.event.stop_text_input() if lock else pygame.event.start_text_input()
        _IME_LOCK_ACTIVE = lock
    except Exception:
        # API 不可用时保持原状，后续真实按键仍走物理键码 / TEXTINPUT 兜底
        pass


def apply_hex_mask(state: dict, cfg: dict, sounds: dict | None = None) -> bool:
    """把输入框里的 6 位色号应用为蒙版颜色；格式不对只提示不改动。"""
    raw = (state.get("hex_edit") or "").strip().lstrip("#").strip()
    if len(raw) == 3:               # 允许 #abc 这类 3 位简写，展开为 aabbcc
        raw = "".join(c * 2 for c in raw)
    if len(raw) == 6:
        try:
            rgb = [int(raw[i:i + 2], 16) for i in (0, 2, 4)]
        except ValueError:
            rgb = None
        if rgb is not None:
            cfg["mask"] = rgb
            cfg["mask_hsv"] = rgb_to_hsv(rgb)  # 色号与三滑条双向同步
            state["hex_edit"] = None
            state["status"] = f"蒙版色号：{format_hex(rgb)}"
            save_bg_config(cfg)
            play_sound(sounds, "click")
            return True
    state["status"] = "色号格式错误，需要 6 位十六进制，如 1E90FF"
    play_sound(sounds, "back")
    return False


def hex_append_char(state: dict, ch: str) -> bool:
    """把一个大写十六进制字符录入色号输入框；返回是否有变化。

    首次按键（hex_replace）覆盖保留的旧色号；之后追加，最多 6 位。
    小写一律转大写显示。
    """
    ch = (ch or "").upper()
    if len(ch) != 1 or ch not in "0123456789ABCDEF":
        return False
    current = state.get("hex_edit") or ""
    if state.get("hex_replace"):         # 首次按键覆盖保留的旧色号
        state["hex_edit"] = ch
        state["hex_replace"] = False
        return True
    digits = current[1:] if current.startswith("#") else current
    if len(digits) < 6:
        state["hex_edit"] = current + ch
        return True
    return False


def handle_hex_text(state: dict, text: str) -> bool:
    """TEXTINPUT 兜底：输入法仍把按键合成提交时，只挑其中十六进制字符录入。

    截断 / 过滤掉中文标点、全角字符等，统一转大写，避免一次合成提交丢失整串输入。
    """
    if state.get("hex_edit") is None:
        return False
    for c in (text or ""):
        if c in "0123456789abcdefABCDEF":
            hex_append_char(state, c)
    return True


def handle_hex_key(state: dict, event, cfg: dict, sounds: dict | None = None) -> bool:
    """色号输入框键盘处理：按物理键码录入大写 0-9/A-F，符号不键入。

    - 一次按下即录入，不依赖 event.unicode（中文输入法合成期为空）。
    - 点击输入框保留原色号；首次按键覆盖整串，等价于“选中后直接改”。
    - 退格 / 回车 / Esc 的键码始终有效。
    """
    if state.get("hex_edit") is None:
        return False
    if event.type != pygame.KEYDOWN:
        return False
    if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
        apply_hex_mask(state, cfg, sounds)
        return True
    if event.key == pygame.K_ESCAPE:
        set_hex_ime_lock(False)
        state["hex_edit"] = None
        state["status"] = "已取消色号输入"
        play_sound(sounds, "back")
        return True
    if event.key == pygame.K_BACKSPACE:
        state["hex_edit"] = state["hex_edit"][:-1]
        return True
    ch = hex_char_from_key(event)
    if not ch:
        return True          # 符号 / 其他键不键入，同时吞掉避免触发全局快捷键
    hex_append_char(state, ch)
    return True


def bg_slider_value(key: str, x: int):
    """把鼠标横坐标换算成滑块数值（自动夹在范围内）。

    blur 用浮点（精度 0.01，再往后精确一位）实现顺滑过渡；其余为整数。
    """
    rect, lo, hi = BG_SLIDERS[key]
    t = (x - rect.x) / max(1, rect.w)
    val = lo + max(0.0, min(1.0, t)) * (hi - lo)
    if key == "blur":
        return round(val, 2)
    return int(round(val))


def _slider_display(key: str, value) -> str:
    """滑块数值的界面文本：blur 显示两位小数，其余整数。"""
    if key == "blur":
        return f"{float(value):.2f}"
    return str(int(value))


def draw_slider(screen, fonts, key: str, value: int, mouse):
    """画一条滑块：冷灰标签 + 亮色数值 + 细轨道 + 青色进度 + 圆钮。"""
    rect, lo, hi = BG_SLIDERS[key]
    label = fonts["small"].render(BG_SLIDER_LABELS[key], True, TEXT_SECONDARY)
    screen.blit(label, (rect.x, rect.y - 22))
    val = fonts["small"].render(f"{_slider_display(key, value)}{BG_SLIDER_UNITS[key]}", True, TEXT_PRIMARY)
    screen.blit(val, (rect.right - val.get_width(), rect.y - 22))
    hover = rect.inflate(0, 22).collidepoint(mouse)
    track = pygame.Rect(rect.x, rect.y + 4, rect.w, 6)
    aa_round_box(screen, TRACK_FILL, TRACK_BORDER, track, 3)
    t = (float(value) - lo) / max(1, hi - lo)
    fill_w = int(rect.w * t)
    if fill_w > 0:
        aa_round_box(screen, ACCENT, None,
                     pygame.Rect(rect.x, rect.y + 4, max(6, fill_w), 6), 3)
    knob_x = rect.x + fill_w
    cy = rect.y + 7
    if hover:              # 悬停时加一圈青色光晕环，指示可拖动
        aa_circle_box(screen, None, ACCENT, (knob_x, cy), 11, 2)
    aa_circle_box(screen, (240, 247, 252), HANDLE_RING, (knob_x, cy), 9 if hover else 8, 2)


def draw_bg_panel(screen, fonts, state, mouse):
    """背景浮窗：图片、适应模式、蒙版颜色（色号 + 亮度/饱和度/颜色）、三条数值滑块。"""
    cfg = state.setdefault("bg", default_bg_config())
    metrics = panel_metrics("bg", state)
    panel = get_panel_rect("bg", state)
    draw_panel_frame(screen, panel, fonts, "背景", mouse, BG_BTNS["bg_close"])

    name = os.path.basename(cfg.get("path") or "") or "未选择图片"
    draw_marquee_button(screen, BG_BTNS["bg_pick"], f"选择图片 [{name}]",
                        fonts["small"], hover=BG_BTNS["bg_pick"].collidepoint(mouse))
    draw_button(screen, BG_BTNS["bg_clear"], "清除", fonts["small"], kind="danger",
                hover=BG_BTNS["bg_clear"].collidepoint(mouse))

    draw_section_label(screen, fonts, "适应模式", PANEL_X + 16, PANEL_Y + 92)
    for i, mode in enumerate(BG_FIT_MODES):
        draw_button(screen, BG_BTNS[f"fit_{i}"], mode, fonts["label"],
                    selected=cfg.get("fit", "填充") == mode,
                    hover=BG_BTNS[f"fit_{i}"].collidepoint(mouse))

    draw_section_label(screen, fonts, "蒙版颜色（色号 / 下方三滑条）", PANEL_X + 16, PANEL_Y + 182)
    # 当前颜色预览块：无蒙版时画深灰，避免误导用户以为还有蒙版
    preview = pygame.Rect(PANEL_X + 245, PANEL_Y + 182, 49, 20)
    hsv = cfg_mask_hsv(cfg)
    no_mask = cfg.get("mask") is None
    preview_rgb = (26, 33, 42) if no_mask else tuple(hsv_to_rgb(hsv))
    aa_round_box(screen, preview_rgb, (74, 92, 110), preview, 5, 1)

    hex_text = state.get("hex_edit")
    color_hex = format_hex(cfg.get("mask"))
    digits = (hex_text or "").lstrip("#") if hex_text is not None else color_hex.lstrip("#")
    shown = "#" + digits if digits else "#------"      # 无蒙版/空输入时显示占位，避免孤零零一个 #
    field = BG_BTNS["hex_field"]
    aa_round_box(screen, FIELD_FILL,
                 ACCENT if hex_text is not None else FIELD_BORDER,
                 field, 6, 2 if hex_text is not None else 1)
    t = fonts["label"].render(shown, True, TEXT_PRIMARY if digits else TEXT_MUTED)
    screen.blit(t, (field.x + 8, field.y + 5))
    if hex_text is not None and (pygame.time.get_ticks() // 500) % 2 == 0:
        # 光标宽度按真实输入计算：空输入时停在 # 之后，不按占位符宽度跑偏
        caret_x = field.x + 8 + fonts["label"].size("#" + digits)[0] + 1
        pygame.draw.line(screen, ACCENT, (caret_x, field.y + 6),
                         (caret_x, field.y + field.height - 6), 1)
    draw_button(screen, BG_BTNS["hex_apply"], "应用", fonts["small"],
                hover=BG_BTNS["hex_apply"].collidepoint(mouse))
    draw_button(screen, BG_BTNS["hex_none"], "默认", fonts["small"],
                hover=BG_BTNS["hex_none"].collidepoint(mouse))

    # 亮度 / 饱和度 / 颜色 三滑条取自 mask_hsv；无蒙版时仍显示当前色相供调节
    for key in ("mask_bright", "mask_sat", "mask_hue"):
        idx, div = BG_HSV_SLIDERS[key]
        draw_slider(screen, fonts, key, hsv[idx] * div, mouse)
    for key in ("mask_alpha", "blur", "opacity"):
        draw_slider(screen, fonts, key, cfg.get(key, 0), mouse)

    draw_status_text(screen, fonts, state, panel, PANEL_Y + metrics["status_y"])


def handle_bg_click(state: dict, mouse: tuple[int, int],
                    sounds: dict | None = None) -> bool:
    """背景浮窗点击：点滑块开始拖动，其余改动立即写盘。"""
    cfg = state.setdefault("bg", default_bg_config())

    def commit(status: str, sound: str = "click"):
        state["status"] = status
        save_bg_config(cfg)
        play_sound(sounds, sound)

    for key, (rect, lo, hi) in BG_SLIDERS.items():
        if rect.inflate(0, 24).collidepoint(mouse):
            state["bg_slider"] = key
            val = bg_slider_value(key, mouse[0])
            apply_mask_hsv(cfg, key, val)
            state["bg_slider_value"] = val
            state["hex_edit"] = None   # 退出色号编辑态，输入框显示最新蒙版色号
            state["status"] = f"{BG_SLIDER_LABELS[key]}：{_slider_display(key, val)}"
            play_sound(sounds, "click")
            return True
    if BG_BTNS["bg_pick"].collidepoint(mouse):
        path = _choose_image_native()
        if path:
            try:
                probe = pygame.image.load(path)
                cfg["path"] = path
                cfg["fit"] = cfg.get("fit") or "填充"
                commit(f"背景已设置：{os.path.basename(path)}"
                       f"（{probe.get_width()}×{probe.get_height()}）")
            except Exception:
                state["status"] = "该文件无法作为图片读取"
                play_sound(sounds, "back")
        else:
            state["status"] = "已取消选择图片"
            play_sound(sounds, "back")
        return True
    if BG_BTNS["bg_clear"].collidepoint(mouse):
        cfg["path"] = ""
        commit("已清除背景图片", "back")
        return True
    for i, mode in enumerate(BG_FIT_MODES):
        if BG_BTNS[f"fit_{i}"].collidepoint(mouse):
            cfg["fit"] = mode
            commit(f"适应模式：{mode}")
            return True
    if BG_BTNS["hex_field"].collidepoint(mouse):
        # 保留当前色号不清空；首次按键直接覆盖整串（hex_replace）
        state["hex_edit"] = format_hex(cfg.get("mask")).lstrip("#")
        state["hex_replace"] = True
        set_hex_ime_lock(True)
        state["status"] = "输入色号：直接键入覆盖（0-9/A-F），回车应用"
        play_sound(sounds, "click")
        return True
    if BG_BTNS["hex_apply"].collidepoint(mouse):
        apply_hex_mask(state, cfg, sounds)
        return True
    if BG_BTNS["hex_none"].collidepoint(mouse):
        # “默认”= 应用默认背景色（不再是空蒙版 ∅），色号与三条滑条都指向它
        cfg["mask"] = hsv_to_rgb(DEFAULT_MASK_HSV)
        cfg["mask_hsv"] = list(DEFAULT_MASK_HSV)
        state["hex_edit"] = None
        commit(f"蒙版：默认背景色 {format_hex(cfg['mask'])}")
        return True
    if BG_BTNS["bg_close"].collidepoint(mouse):
        state["hex_edit"] = None
        state["bg_slider"] = None
        state["panel"] = None
        state["pinned"] = False
        state["hide_at"] = 0
        play_sound(sounds, "back")
        return True
    return False


def handle_panel_click(state: dict, mouse: tuple[int, int], notes: list,
                       assets: dict, rng: random.Random,
                       sounds: dict | None = None, resources: dict | None = None,
                       lines: list | None = None) -> bool:
    """按当前显示的面板分派点击。"""
    name = state.get("panel_name") or state.get("panel") or "settings"
    if name == "add":
        return handle_add_click(state, mouse, notes, assets, rng, sounds, lines)
    if name == "bg":
        return handle_bg_click(state, mouse, sounds)
    return handle_settings_panel_click(state, mouse, sounds, resources)


def handle_add_click(state: dict, mouse: tuple[int, int], notes: list,
                     assets: dict, rng: random.Random,
                     sounds: dict | None = None,
                     lines: list | None = None) -> bool:
    """添加浮窗：判定键（类型 / 数量 / 分布 / 添加 / 清空）与判定线（颜色 / 添加）。"""
    if lines is None:
        lines = state.setdefault("lines", [])
    for key, kind in (("tap", "Tap"), ("drag", "Drag"), ("flick", "Flick")):
        if ADD_BTNS[key].collidepoint(mouse):
            state["kind"] = kind
            play_sound(sounds, "click")
            return True
    if ADD_BTNS["minus"].collidepoint(mouse):
        state["count"] = max(1, state["count"] - 1)
        play_sound(sounds, "click")
        return True
    if ADD_BTNS["plus"].collidepoint(mouse):
        state["count"] = min(MAX_BATCH, state["count"] + 1)
        play_sound(sounds, "click")
        return True
    if ADD_BTNS["count"].collidepoint(mouse):
        # 隐藏开关：3 秒内连点数量框 10 次切换开发者模式，不新增可见按钮
        now = time.monotonic()
        if now - state.get("dev_tap_at", 0.0) > 3.0:
            state["dev_taps"] = 0
        state["dev_tap_at"] = now
        state["dev_taps"] = state.get("dev_taps", 0) + 1
        if state["dev_taps"] >= 10:
            state["dev_taps"] = 0
            state["dev_mode"] = not state.get("dev_mode", False)
            state["status"] = f"开发者模式：{'开启' if state['dev_mode'] else '关闭'}"
            dev_log(state, state["status"], "DEV")
            play_sound(sounds, "click")
        return True
    if ADD_BTNS["same"].collidepoint(mouse):
        state["mode"] = "same"
        play_sound(sounds, "click")
        return True
    if ADD_BTNS["random"].collidepoint(mouse):
        state["mode"] = "random"
        play_sound(sounds, "click")
        return True
    if ADD_BTNS["add"].collidepoint(mouse):
        _, state["status"] = add_notes(notes, state["kind"], state["count"],
                                       state["mode"], assets, rng)
        state["pinned"] = True
        state["panel"] = "add"
        play_sound(sounds, "click")
        return True
    if ADD_BTNS["clear"].collidepoint(mouse):
        notes.clear()
        lines.clear()
        state["status"] = "已清空 · 0 个按键 · 0 条判定线"
        play_sound(sounds, "back")
        return True
    for key, label in ADD_LINE_COLOR_BTNS:
        if ADD_BTNS[key].collidepoint(mouse):
            state["line_color"] = label
            play_sound(sounds, "click")
            return True
    if ADD_BTNS["add_line"].collidepoint(mouse):
        _, state["status"] = add_line(lines, state.get("line_color", LINE_DEFAULT_COLOR))
        state["pinned"] = True
        state["panel"] = "add"
        play_sound(sounds, "click")
        return True
    if ADD_BTNS["close"].collidepoint(mouse):
        state["panel"] = None
        state["pinned"] = False
        state["hide_at"] = 0
        play_sound(sounds, "back")
        return True
    return False


def handle_settings_panel_click(state: dict, mouse: tuple[int, int],
                                sounds: dict | None = None,
                                resources: dict | None = None) -> bool:
    """设置浮窗：特效色 / 层级 / 删除 / 编辑 / 资源包。"""
    if state.get("dev_mode") and SETTINGS_BTNS["dev_off"].collidepoint(mouse):
        state["dev_mode"] = False
        dev_log(state, "开发者模式：关闭")
        state["status"] = "开发者模式：已关闭"
        play_sound(sounds, "back")
        return True
    if SETTINGS_BTNS["pack"].collidepoint(mouse):
        path = _choose_zip_native("选择资源包（仅 .zip）")
        if path:
            state["status"] = import_resource_pack(path)
            state["pack_name"] = active_pack_name()
            reload_resources(resources)
        else:
            state["status"] = "已取消导入"
        play_sound(sounds, "click")
        return True
    if SETTINGS_BTNS["default"].collidepoint(mouse):
        state["status"] = clear_resource_pack()
        state["pack_name"] = "默认"
        reload_resources(resources)
        play_sound(sounds, "back")
        return True
    for key, color in (("fx_yellow", "黄"), ("fx_blue", "蓝"), ("fx_random", "随机")):
        if SETTINGS_BTNS[key].collidepoint(mouse):
            state["fx_color"] = color
            state["status"] = f"击打特效色：{color}"
            play_sound(sounds, "click")
            return True
    if SETTINGS_BTNS["fx_back"].collidepoint(mouse):
        state["fx_layer"] = "后方"
        state["status"] = "特效层级：按键后方"
        play_sound(sounds, "click")
        return True
    if SETTINGS_BTNS["fx_front"].collidepoint(mouse):
        state["fx_layer"] = "前方"
        state["status"] = "特效层级：按键前方"
        play_sound(sounds, "click")
        return True
    if SETTINGS_BTNS["del_on"].collidepoint(mouse):
        state["delete_on_click"] = True
        state["status"] = "点击按键后：删除该按键"
        play_sound(sounds, "click")
        return True
    if SETTINGS_BTNS["del_off"].collidepoint(mouse):
        state["delete_on_click"] = False
        state["status"] = "点击按键后：保留该按键"
        play_sound(sounds, "click")
        return True
    if SETTINGS_BTNS["edit"].collidepoint(mouse):
        entering = not state.get("edit_mode", False)
        state["edit_mode"] = entering
        state["status"] = ("编辑模式：拖动按键/判定线移动 · 拖白点缩放（判定线左右加长 / 上下变粗）"
                           if entering else "已退出编辑模式")
        play_sound(sounds, "click" if entering else "back")
        return True
    if SETTINGS_BTNS["close"].collidepoint(mouse):
        state["panel"] = None
        state["pinned"] = False
        state["hide_at"] = 0
        play_sound(sounds, "back")
        return True
    return False



def handle_top_button(state: dict, name: str, sounds: dict | None):
    """点击顶部「设置」/「添加」：固定对应面板，始终播放进入音效。

    退出音效只由面板上的 × 触发，避免第二次点击同一按钮就变成「退出」。
    """
    state["panel"] = name
    state["pinned"] = True
    state["hover_panel"] = name
    state["panel_name"] = name
    state["hex_edit"] = None
    play_sound(sounds, "enter")


def _cleanup_note_state(state: dict, note: NoteKey):
    """按键移除后清理所有以 uid 为键的判定状态，防止残留/串键。"""
    uid = note.uid
    state.setdefault("flick_armed", set()).discard(uid)
    state.setdefault("flick_fired", set()).discard(uid)
    state.get("drag_last", {}).pop(uid, None)
    state.get("flick_seg", {}).pop(uid, None)


def handle_note_click(state: dict, notes: list[NoteKey],
                       mouse: tuple[int, int], sounds: dict | None,
                       effects: list | None = None, rng=None,
                       assets: dict | None = None) -> bool:
    """点击按键：非编辑模式播放音效并生成特效；编辑模式只接管拖动/缩放，不发声不出特效。

    state["delete_on_click"] 为真时，打完的按键从列表移除（特效保留）。
    """
    for note in reversed(notes):
        if state["edit_mode"]:
            if delete_handle(note).collidepoint(mouse):
                notes.remove(note)
                _cleanup_note_state(state, note)
                state["status"] = f"已删除 {note.kind} · 当前共 {len(notes)} 个"
                play_sound(sounds, "back")
                return True
            if rotate_handle(note).collidepoint(mouse):
                cx, cy = note_center(note)
                state["rotate"] = (note, math.degrees(math.atan2(
                    mouse[1] - cy, mouse[0] - cx)), note.rotation)
                return True
            if resize_handle(note).collidepoint(mouse):
                state["resize"] = (note, note.rect.copy(), mouse)
                return True
            if note.rect.collidepoint(mouse):
                state["drag"] = (note, (mouse[0] - note.rect.x, mouse[1] - note.rect.y))
                return True
        elif note.rect.collidepoint(mouse):
            # 按下就落在 Flick 上：记为已瞄准，之后划出按键外也照样算滑动
            if note.kind == "Flick":
                state.setdefault("flick_armed", set()).add(note.uid)
            # Tap 只在点击时触发一次；Drag/Flick 由按住逻辑 handle_hold_notes 处理
            if note.kind != "Tap":
                return False
            play_sound(sounds, note.kind)
            if effects is not None:
                spawn_hit_effect(state, mouse, effects, rng, note, assets)
            if state.get("delete_on_click", False):
                notes.remove(note)
                _cleanup_note_state(state, note)
                state["status"] = f"已击打并移除 {note.kind} · 当前共 {len(notes)} 个"
            return True
    return False


def handle_line_click(state: dict, lines: list[JudgeLine], mouse: tuple[int, int],
                      sounds: dict | None = None) -> bool:
    """编辑模式下的判定线交互：删除 / 旋转 / 粗细缩放 / 拖动；非编辑模式不响应。

    每根线的手柄都随自身旋转，命中优先级：删除 → 旋转 → 上下缩放 → 线身拖动。
    """
    if not state.get("edit_mode"):
        return False
    for line in reversed(lines):
        handle = line_handle_at(line, mouse)
        if handle == "delete":
            lines.remove(line)
            state["status"] = f"已删除判定线 · 当前共 {len(lines)} 条"
            play_sound(sounds, "back")
            return True
        if handle == "rotate":
            cx, cy = line_center(line)
            state["line_rotate"] = (line, math.degrees(math.atan2(
                mouse[1] - cy, mouse[0] - cx)), line.rotation)
            return True
        if handle in ("top", "bottom"):
            state["line_resize"] = (line, handle, line.rect.copy(), line.rotation, mouse)
            return True
        if line_hit(line, mouse):
            cx, cy = line_center(line)
            state["line_drag"] = (line, mouse[0] - cx, mouse[1] - cy)
            return True
    return False


def handle_hold_notes(state: dict, notes: list[NoteKey], mouse: tuple[int, int],
                      sounds: dict | None, effects: list | None = None, rng=None,
                      assets: dict | None = None):
    """鼠标按住时的滑动判定。

    Drag：只要按住且指针在按键上就持续触发（按 DRAG_REPEAT_INTERVAL 限频）。
    Flick：一次按下可以滑动多次——每完成一次滑动（累计路程 ≥ 阈值）触发一次；
           停住 FLICK_RESET_PAUSE 或反向划动视为新的一次滑动，无需重新按下。
    Tap 不在此处理，必须点击才触发。

    注意：last_mouse 必须是「上一帧」的坐标（由主循环在调用本函数之后更新），
    否则位移恒为 0，滑动永远判不出来。位移按「累计路程」而不是单帧位移，
    慢速拖动也能累积到阈值；按下时落在 Flick 上的按键会被 arm，
    快速划出按键外也能照常触发。
    """
    if state.get("edit_mode"):
        return
    now = time.monotonic()
    prev = state.get("last_mouse")
    if prev is None:
        prev = mouse
    dx, dy = mouse[0] - prev[0], mouse[1] - prev[1]
    dist = (dx * dx + dy * dy) ** 0.5
    state["press_path"] = state.get("press_path", 0.0) + dist
    armed = state.setdefault("flick_armed", set())
    segs = state.setdefault("flick_seg", {})
    to_remove = []          # 不在遍历中改列表，触发后统一移除
    for note in notes:
        if note.kind == "Drag":
            if not note.rect.collidepoint(mouse):
                continue
            last = state.setdefault("drag_last", {}).get(note.uid, 0.0)
            if now - last >= DRAG_REPEAT_INTERVAL:
                state["drag_last"][note.uid] = now
                play_sound(sounds, "Drag")
                if effects is not None:
                    spawn_hit_effect(state, mouse, effects, rng, note, assets)
                if state.get("delete_on_click", False):
                    to_remove.append(note)
        elif note.kind == "Flick":
            # 指针当前在按键上，或按下时就落在这个按键上（划出去也算）
            if not (note.rect.collidepoint(mouse) or note.uid in armed):
                continue
            seg = segs.setdefault(note.uid, {"path": 0.0, "dx": 0.0, "dy": 0.0,
                                             "t": now, "fired": False})
            if dist <= 0.01:
                # 指针停住：停顿够久就结算，下一次滑动重新计数
                if now - seg["t"] >= FLICK_RESET_PAUSE:
                    seg["path"], seg["fired"] = 0.0, False
                continue
            if seg["fired"]:
                # 反向划动视为新的一次滑动（夹角 >120°）
                plen = (seg["dx"] ** 2 + seg["dy"] ** 2) ** 0.5
                if plen > 0 and (seg["dx"] * dx + seg["dy"] * dy) / (plen * dist) <= FLICK_TURN_DOT:
                    seg["path"], seg["fired"] = 0.0, False
            seg["path"] += dist
            seg["dx"], seg["dy"], seg["t"] = dx, dy, now
            if seg["path"] >= FLICK_MOVE_THRESHOLD and not seg["fired"]:
                seg["fired"] = True
                state.setdefault("flick_fired", set()).add(note.uid)
                play_sound(sounds, "Flick")
                if effects is not None:
                    spawn_hit_effect(state, mouse, effects, rng, note, assets)
                if state.get("delete_on_click", False):
                    to_remove.append(note)

    if to_remove:
        for note in to_remove:
            if note in notes:
                notes.remove(note)
            nid = note.uid
            state.get("drag_last", {}).pop(nid, None)
            segs.pop(nid, None)
            armed.discard(nid)
            state.get("flick_fired", set()).discard(nid)
        kinds = "、".join(sorted({n.kind for n in to_remove}))
        state["status"] = f"已击打并移除 {kinds} · 当前共 {len(notes)} 个"


def main():
    enable_dpi_awareness()
    set_app_user_model_id()
    ensure_assets()
    os.environ.setdefault("SDL_VIDEO_CENTERED", "1")   # 窗口居中，标题栏始终可见
    pygame.init()
    pygame.display.set_mode((WINDOW_W, WINDOW_H))
    pygame.display.set_caption("PhigrosNote")
    set_window_icon()
    center_window()
    # 不开启系统按键连发：按住 F11 时连发的 KEYDOWN 会让全屏反复切换闪动；
    # 色号输入框仅 6 位，逐次按键即可，无需连发。
    pygame.key.set_repeat(0)
    assets = load_assets()
    fonts = make_fonts()
    sounds = load_sounds()
    fx_frames = load_hit_fx()
    resources = {"assets": assets, "sounds": sounds, "fx": fx_frames}
    notes: list[NoteKey] = []
    lines: list[JudgeLine] = []
    effects: list[HitEffect] = []
    state = {"kind": "Tap", "count": 1, "mode": "random", "pinned": False,
             "hide_at": 0.0, "status": "0 个按键 · 悬停设置开始添加",
             "fx_color": "随机", "fx_layer": "后方", "delete_on_click": False,
             "edit_mode": False, "pack_name": active_pack_name(),
             "line_color": LINE_DEFAULT_COLOR,
             "drag": None, "resize": None, "rotate": None, "cursor": None,
             "line_drag": None, "line_resize": None, "line_rotate": None,
             "mouse_down": False, "flick_fired": set(), "flick_armed": set(),
             "press_path": 0.0, "drag_last": {}, "flick_seg": {},
             "dev_mode": False, "dev_taps": 0, "dev_tap_at": 0.0, "fps": 0.0,
             "bg": load_bg_config()}
    rng = random.Random()
    clock = pygame.time.Clock()
    scene = pygame.Surface((WINDOW_W, WINDOW_H))   # 固定 1440×810 逻辑画面，全屏时等比缩放呈现
    _FULLSCREEN["on"] = False
    _FULLSCREEN["view"] = (1.0, 0.0, 0.0)
    dev_win: DevWindow | None = None
    running = True
    while running:
        mouse = screen_to_logical(pygame.mouse.get_pos())
        now = time.monotonic()
        # 绿色提示每次变化重新开始 2 秒计时（与面板是否可见无关）
        if state.get("status") != state.get("_last_status"):
            state["_last_status"] = state.get("status")
            state["status_at"] = now
            if state.get("dev_mode") and state.get("status"):
                dev_log(state, state["status"])
        # IME 锁定与色号编辑态同步：任何路径退出编辑（应用/取消/切面板/拖滑块）
        # 都会自动恢复输入法，不必在每个分支重复处理。
        set_hex_ime_lock(state.get("hex_edit") is not None)
        # 按下状态由事件驱动维护，不依赖帧首 get_pressed() 采样：
        # 快速连点时两次事件可能落在同一帧，轮询会漏掉状态翻转导致 Flick 无反应。
        pressed = state.get("mouse_down", False)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
                continue
            if dev_win is not None and dev_win.wants_close(event):
                state["dev_mode"] = False
                dev_log(state, "调试窗口关闭 → 开发者模式关闭")
                continue
            if dev_win is not None and getattr(event, "window", None) is dev_win.window:
                continue   # 调试窗口自身的鼠标/键盘事件不作用于主界面
            if state.get("picker") and handle_pack_picker_event(
                    state, event, mouse, sounds, resources):
                continue
            if event.type == pygame.KEYDOWN:
                if state.get("hex_edit") is not None and (
                        state.get("panel_name") == "bg" or state.get("panel") == "bg"):
                    if handle_hex_key(state, event, state["bg"], sounds):
                        continue
                if handle_f11_event(state, event):
                    # 切换全屏时丢掉进行中的拖动状态，避免坐标体系变化后残留
                    state["drag"] = state["resize"] = state["rotate"] = None
                    state["line_drag"] = state["line_resize"] = state["line_rotate"] = None
                    state["mouse_down"] = False
                    state["bg_slider"] = None
                    pressed = False
                    continue
                handle_keydown(event.key)
            elif event.type == pygame.KEYUP:
                handle_f11_event(state, event)
                continue
            elif event.type == pygame.TEXTINPUT:
                # 输入法仍把按键合成成文本提交（如切换输入法/锁定失效）时兜底：
                # 从提交文本中筛出十六进制字符录入，避免整串输入被吞
                if state.get("hex_edit") is not None and (
                        state.get("panel_name") == "bg" or state.get("panel") == "bg"):
                    handle_hex_text(state, getattr(event, "text", ""))
                    continue
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                mouse = screen_to_logical(event.pos)   # 事件坐标（全屏时映射回逻辑画面 1440×810）
                pressed = True
                # 每次按下都从事件层重置判定状态，保证连点/快速点击都有反应
                state["flick_fired"] = set()
                state["flick_armed"] = set()
                state["drag_last"] = {}
                state["press_path"] = 0.0
                state["flick_seg"] = {}
                state["last_mouse"] = mouse
                state["mouse_down"] = True
                panel_visible = is_panel_visible(state, mouse, now)
                if SETTINGS_BTN.collidepoint(mouse):
                    handle_top_button(state, "settings", sounds)
                elif ADD_BTN.collidepoint(mouse):
                    handle_top_button(state, "add", sounds)
                elif BG_BTN.collidepoint(mouse):
                    handle_top_button(state, "bg", sounds)
                elif panel_visible and handle_panel_click(state, mouse, notes, assets, rng, sounds,
                                                          resources, lines):
                    pass
                elif handle_note_click(state, notes, mouse, sounds, effects, rng, assets):
                    pass
                elif handle_line_click(state, lines, mouse, sounds):
                    pass
            elif event.type == pygame.MOUSEMOTION and state.get("bg_slider"):
                # 事件驱动跟手：用事件自带坐标，避免帧首 get_pos() 慢一拍
                key = state["bg_slider"]
                cfg = state.setdefault("bg", default_bg_config())
                val = bg_slider_value(key, screen_to_logical(event.pos)[0])
                apply_mask_hsv(cfg, key, val)
                state["bg_slider_value"] = val
                state["hex_edit"] = None   # 拖动中同样刷新输入框色号
                state["status"] = f"{BG_SLIDER_LABELS[key]}：{_slider_display(key, val)}"
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                pressed = False
                state["mouse_down"] = False
                state["drag"] = None
                state["resize"] = None
                state["rotate"] = None
                if state.get("line_rotate"):      # 松手后把旋转过的线收回窗口内
                    rotated = state["line_rotate"][0]
                    rotated.rect = clamp_line_rect(rotated.rect, rotated.rotation)
                state["line_drag"] = None
                state["line_resize"] = None
                state["line_rotate"] = None
                if state.get("bg_slider"):
                    # 松手即落盘并释放，不依赖下一帧的 get_pressed() 采样
                    state["bg_slider"] = None
                    save_bg_config(state.setdefault("bg", default_bg_config()))

        # 按住判定：无论在哪按下，按住移动经过 Drag 持续触发、Flick 滑动触发（每次按下一次）
        if state.get("f11_down") and not pygame.key.get_pressed()[pygame.K_F11]:
            state["f11_down"] = False   # 窗口重建可能丢失 KEYUP：物理键已松开时复位
        if pressed:
            handle_hold_notes(state, notes, mouse, sounds, effects, rng, assets)
        # 必须在判定之后更新，否则位移恒为 0，Flick 永远判不出滑动
        state["last_mouse"] = mouse

        bounds = pygame.Rect(0, 0, WINDOW_W, WINDOW_H)
        if state["drag"]:
            note, (ox, oy) = state["drag"]
            note.rect.x = mouse[0] - ox
            note.rect.y = mouse[1] - oy
            note.rect.clamp_ip(bounds)
        if state["resize"]:
            note, start_rect, start_mouse = state["resize"]
            note.rect = scaled_from_drag(start_rect, start_mouse, mouse).clamp(bounds)
        if state.get("rotate"):
            note, start_angle, start_rotation = state["rotate"]
            cx, cy = note_center(note)
            cur = math.degrees(math.atan2(mouse[1] - cy, mouse[0] - cx))
            note.rotation = rotation_from_drag(start_rotation, start_angle, cur)
        # 判定线：拖动线身 / 四向缩放（左右加长、上下变粗）/ 旋转
        if state.get("line_drag"):
            line, ox, oy = state["line_drag"]
            target = line.rect.copy()
            target.center = (int(round(mouse[0] - ox)), int(round(mouse[1] - oy)))
            line.rect = clamp_line_rect(target, line.rotation)
        if state.get("line_resize"):
            line, handle, start_rect, start_rot, start_mouse = state["line_resize"]
            line.rect = clamp_line_rect(
                resize_line_rect(start_rect, start_rot, handle, start_mouse, mouse), start_rot)
        if state.get("line_rotate"):
            line, start_angle, start_rotation = state["line_rotate"]
            cx, cy = line_center(line)
            cur = math.degrees(math.atan2(mouse[1] - cy, mouse[0] - cx))
            line.rotation = rotation_from_drag(start_rotation, start_angle, cur) % 360

        mark_hint_states(notes, assets=assets)
        now_ticks = pygame.time.get_ticks()
        effects[:] = [fx for fx in effects if effect_progress(fx, now_ticks) < 1.0]

        hover_settings = SETTINGS_BTN.collidepoint(mouse)
        hover_add = ADD_BTN.collidepoint(mouse)
        hover_bg = BG_BTN.collidepoint(mouse)
        if hover_settings:
            state["hover_panel"] = "settings"
        elif hover_add:
            state["hover_panel"] = "add"
        elif hover_bg:
            state["hover_panel"] = "bg"
        panel_name = visible_panel(state, mouse, now)
        state["panel_name"] = panel_name
        # 顶部按钮与面板之间有一段空隙，一并算进悬浮区，避免鼠标移过去时面板消失
        bridge = pygame.Rect(PANEL_X, 16, PANEL_W, PANEL_Y + 60)
        if panel_name and (hover_settings or hover_add or hover_bg
                           or bridge.collidepoint(mouse)
                           or get_panel_rect(panel_name, state, now).collidepoint(mouse)):
            state["hide_at"] = now + 0.25
        panel_visible = panel_name is not None

        want_cursor = pygame.SYSTEM_CURSOR_HAND if is_hand_cursor(
            mouse, notes, panel_visible, state["edit_mode"], lines) else pygame.SYSTEM_CURSOR_ARROW
        if want_cursor != state["cursor"]:
            pygame.mouse.set_cursor(want_cursor)
            state["cursor"] = want_cursor

        draw_scene(scene, notes, assets, fonts, state, mouse, panel_visible,
                   effects, fx_frames, lines)
        state["fps"] = clock.get_fps()
        if state.get("dev_mode"):
            if dev_win is None:
                try:
                    dev_win = DevWindow(fonts["small"])
                    dev_log(state, "调试窗口已打开", "WIN")
                except Exception as exc:
                    state["dev_mode"] = False
                    state["status"] = f"调试窗口创建失败：{exc}"
            else:
                dev_win.update(dev_window_lines(state, notes, mouse, effects))
        elif dev_win is not None:
            dev_win.destroy()
            dev_win = None
        screen = pygame.display.get_surface()
        if screen is not None:
            present(screen, scene, _FULLSCREEN["view"] if _FULLSCREEN["on"] else None)
        pygame.display.flip()
        clock.tick(60)
    if dev_win is not None:
        dev_win.destroy()
    pygame.quit()


def capture_mode(path: str):
    """用于自动化验收：渲染一份包含三种按键、双押提示与面板的截图。"""
    pygame.init()
    screen = pygame.display.set_mode((WINDOW_W, WINDOW_H))
    assets = load_assets()
    fonts = make_fonts()
    notes = []
    for i, kind in enumerate(KINDS):
        r = pygame.Rect(360 + i * 300, 400, KEY_WIDTH, assets[kind][2])
        notes.append(NoteKey(kind, r))
    notes.append(NoteKey("Flick", pygame.Rect(700, 660, KEY_WIDTH, assets["Flick"][2])))
    mark_hint_states(notes, assets=assets)
    state = {"kind": "Drag", "count": 3, "mode": "random", "pinned": True,
             "status": "已添加 3 个 Drag · 当前共 4 个", "edit_mode": True,
             "fx_color": "黄", "pack_name": active_pack_name()}
    fx_frames = load_hit_fx()
    effects = []
    rng_capture = random.Random(7)
    for n in notes:
        spawn_hit_effect(state, n.rect.center, effects, rng_capture, n, assets)
        effects[-1].start = pygame.time.get_ticks() - 190  # 定格在 38% 进度
    draw_scene(screen, notes, assets, fonts, state, (0, 0), True, effects, fx_frames)
    pygame.image.save(screen, path)
    pygame.quit()
    print("captured:", path)


def scale_capture_mode(path: str):
    """验收截图：三种尺寸的按键 + 按原版比例同步缩放的击打特效。"""
    pygame.init()
    screen = pygame.display.set_mode((WINDOW_W, WINDOW_H))
    assets = load_assets()
    fonts = make_fonts()
    notes = []
    for i, (kind, factor) in enumerate((("Tap", 1.0), ("Drag", 1.5), ("Flick", 2.0))):
        base_h = assets[kind][2]
        h = max(18, int(round(base_h * factor)))
        notes.append(NoteKey(kind, pygame.Rect(360 + i * 340, 360,
                                               int(KEY_WIDTH * factor), h)))
    state = {"kind": "Tap", "count": 3, "mode": "same", "pinned": False,
             "hide_at": 0.0, "status": "", "edit_mode": True, "fx_color": "黄"}
    effects = []
    rng_capture = random.Random(7)
    for n in notes:
        spawn_hit_effect(state, n.rect.center, effects, rng_capture, n, assets)
        effects[-1].start = pygame.time.get_ticks() - 190
    draw_scene(screen, notes, assets, fonts, state, (0, 0), False, effects, load_hit_fx())
    pygame.image.save(screen, path)
    pygame.quit()
    print("scale captured:", path)


def probe_mode(mouse: tuple[int, int], path: str, pinned: bool = False):
    """渲染指定鼠标位置下的真实面板可见性，用于验收悬停行为。"""
    pygame.init()
    screen = pygame.display.set_mode((WINDOW_W, WINDOW_H))
    assets = load_assets()
    fonts = make_fonts()
    notes = [NoteKey("Tap", pygame.Rect(700, 500, KEY_WIDTH, assets["Tap"][2]))]
    state = {"kind": "Tap", "count": 1, "mode": "random", "pinned": pinned,
             "hide_at": 0.0, "status": "0 个按键 · 悬停设置开始添加", "edit_mode": False}
    visible = is_panel_visible(state, mouse, time.monotonic())
    draw_scene(screen, notes, assets, fonts, state, mouse, visible)
    pygame.image.save(screen, path)
    pygame.quit()
    print(f"probe mouse={mouse} panel_visible={visible} -> {path}")


if __name__ == "__main__":
    if "--capture" in sys.argv:
        idx = sys.argv.index("--capture")
        capture_mode(sys.argv[idx + 1] if len(sys.argv) > idx + 1 else "capture.png")
    elif "--scale-capture" in sys.argv:
        idx = sys.argv.index("--scale-capture")
        scale_capture_mode(sys.argv[idx + 1] if len(sys.argv) > idx + 1 else "scale_capture.png")
    elif "--probe" in sys.argv:
        idx = sys.argv.index("--probe")
        x, y = (int(v) for v in sys.argv[idx + 1].split(","))
        probe_mode((x, y), sys.argv[idx + 2], "--pinned" in sys.argv)
    else:
        main()
