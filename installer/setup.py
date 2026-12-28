"""PhigrosNote 安装程序。

用法：
    双击运行（图形界面）：选择安装目录 → 安装
    静默安装：PhigrosNote-Setup.exe --silent --dir "D:\\Games\\PhigrosNote" [--no-shortcut] [--launch]

安装内容（与游戏首次运行释放的外置素材一致）：
    PhigrosNote.exe   主程序
    Assets/           判定键贴图、音效、击打特效
    scripts/fonts/    Saira Bold 字体
    README.md / CHANGELOG.md
已存在的资源包（Assets/Packs）、背景配置（Assets/bg_config.json）等用户数据会保留。
"""
from __future__ import annotations

import base64
import glob
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import pygame

APP_NAME = "PhigrosNote"
SETUP_TITLE = "PhigrosNote 安装程序"
LOGICAL_W, LOGICAL_H = 660, 440
SS = 2                          # 界面 2× 超采样，缩回后文字与圆角平滑

# ---------- 主题（与游戏「黑场玻璃」一致） ----------
BG = (11, 14, 19)
PANEL = (14, 18, 24)
PANEL_BORDER = (32, 43, 56)
FIELD = (13, 19, 27)
FIELD_BORDER = (40, 51, 64)
TEXT = (236, 244, 250)
TEXT_2 = (156, 170, 184)
TEXT_3 = (112, 126, 140)
ACCENT = (63, 212, 255)
ACCENT_DEEP = (17, 49, 64)
MINT = (125, 232, 192)
DANGER = (224, 92, 84)
DARK_TEXT = (6, 18, 26)

# ---------- 界面布局（逻辑像素） ----------
RECT_FIELD = (32, 130, 498, 40)
RECT_BROWSE = (540, 130, 88, 40)
RECT_TOGGLE_SHORTCUT = (32, 306, 260, 26)
RECT_TOGGLE_LAUNCH = (326, 306, 300, 26)
RECT_PRIMARY = (32, 394, 182, 38)
RECT_SECONDARY = (540, 394, 88, 38)

PAYLOAD_REQUIRED = ("PhigrosNote.exe", "README.md", "scripts/fonts/Saira-Variable.ttf")


class InstallError(Exception):
    pass


# ============================================================
# 路径 / 清单 / 版本
# ============================================================
def payload_root() -> str:
    """打包后是 _MEIPASS/payload；源码目录运行时退回仓库根目录。"""
    if getattr(sys, "frozen", False) and getattr(sys, "_MEIPASS", None):
        return os.path.join(sys._MEIPASS, "payload")
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def default_install_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "Programs", APP_NAME)


def detect_version(payload: str) -> str:
    """从 CHANGELOG.md 取最新版本号（最后一条 ## vX.Y）。"""
    try:
        with open(os.path.join(payload, "CHANGELOG.md"), "r", encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return ""
    found = re.findall(r"^##\s+(v\d+(?:\.\d+)*)", text, re.M)
    return found[-1] if found else ""


def collect_payload(root: str) -> list[tuple[str, str]]:
    """按游戏发布包内容收集要安装的文件：(相对路径, 源路径)。"""
    root = os.path.abspath(root)
    files: list[tuple[str, str]] = []

    def add(src: str, rel: str):
        if os.path.isfile(src):
            files.append((rel.replace("\\", "/"), src))

    for name in ("PhigrosNote.exe", "README.md", "CHANGELOG.md"):
        add(os.path.join(root, name), name)
    for png in sorted(glob.glob(os.path.join(root, "Assets", "*.png"))):
        add(png, os.path.join("Assets", os.path.basename(png)))
    for sub in ("Audio", "FX"):
        base = os.path.join(root, "Assets", sub)
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames.sort()
            for fn in sorted(filenames):
                src = os.path.join(dirpath, fn)
                add(src, os.path.relpath(src, root))
    add(os.path.join(root, "scripts", "fonts", "Saira-Variable.ttf"),
        os.path.join("scripts", "fonts", "Saira-Variable.ttf"))
    return files


def stage_payload(root: str, dest: str) -> tuple[int, int]:
    """把 collect_payload 的结果复制到暂存目录（供 PyInstaller 打包）。"""
    import shutil
    files = collect_payload(root)
    have = {rel for rel, _ in files}
    missing = [r for r in PAYLOAD_REQUIRED if r not in have]
    if missing:
        raise InstallError("缺少打包所需文件：" + ", ".join(missing))
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest, exist_ok=True)
    total = 0
    for rel, src in files:
        target = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(src, target)
        total += os.path.getsize(target)
    return len(files), total


# ============================================================
# 安装核心
# ============================================================
def _list_payload_files(src_root: str) -> list[str]:
    entries: list[str] = []
    for dirpath, dirnames, filenames in os.walk(src_root):
        dirnames.sort()
        for fn in sorted(filenames):
            full = os.path.join(dirpath, fn)
            entries.append(os.path.relpath(full, src_root))
    return entries


def install_payload(src_root: str, target_dir: str, progress=None) -> str:
    """把 payload 目录（目录树内全部文件）安装到目标目录。"""
    if not os.path.isdir(src_root):
        raise InstallError("安装包内容缺失，请重新下载安装程序")
    entries = [(rel, os.path.join(src_root, rel))
               for rel in _list_payload_files(src_root)]
    return install_manifest(entries, target_dir, progress)


def install_manifest(entries: list[tuple[str, str]], target_dir: str, progress=None) -> str:
    """按 [(相对路径, 源路径)] 清单安装到目标目录；返回安装后的游戏 exe 路径。

    不删除目标目录里已有的其它文件（用户的资源包、背景配置等会保留）。
    progress(index, total, relpath) 每复制一个文件回调一次。
    """
    if not entries:
        raise InstallError("安装包内容为空，请重新下载安装程序")
    target_dir = os.path.abspath(target_dir)
    if len(target_dir) <= 3 and target_dir.endswith(("\\", "/", ":")):
        raise InstallError("不能安装到磁盘根目录，请选择子目录")
    if os.path.isfile(target_dir):
        raise InstallError("目标路径是一个文件，请选择文件夹")
    try:
        os.makedirs(target_dir, exist_ok=True)
    except OSError as e:
        raise InstallError(f"无法创建安装目录：{e}") from e

    total = len(entries)
    for i, (rel, src) in enumerate(entries, 1):
        dst = os.path.join(target_dir, rel)
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.exists(dst):
                try:
                    os.chmod(dst, 0o666)
                except OSError:
                    pass
            with open(src, "rb") as fin, open(dst, "wb") as fout:
                while True:
                    chunk = fin.read(1024 * 1024)
                    if not chunk:
                        break
                    fout.write(chunk)
            try:
                shutil.copystat(src, dst)
            except OSError:
                pass
        except OSError as e:
            winerr = getattr(e, "winerror", None)
            if winerr in (5, 13) or isinstance(e, PermissionError):
                hint = "没有写入权限，请换一个目录或以管理员身份运行"
            elif winerr == 32:
                hint = "文件正被占用，请先关闭正在运行的 PhigrosNote"
            else:
                hint = str(e)
            raise InstallError(f"写入 {rel} 失败：{hint}") from e
        if progress:
            progress(i, total, rel)

    os.makedirs(os.path.join(target_dir, "Assets", "Packs"), exist_ok=True)
    exe = os.path.join(target_dir, "PhigrosNote.exe")
    if not os.path.isfile(exe):
        raise InstallError("安装未完成：未找到 PhigrosNote.exe")
    return exe


def _hidden_startup():
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0
    return si


CREATE_NO_WINDOW = 0x08000000


def _ps_quote(text: str) -> str:
    return text.replace("'", "''")


def create_desktop_shortcut(target_exe: str, working_dir: str) -> tuple[bool, str]:
    """在桌面创建 PhigrosNote.lnk（通过 PowerShell WScript.Shell）。"""
    exe_q = _ps_quote(target_exe)
    wd_q = _ps_quote(working_dir)
    script = (
        "$ErrorActionPreference = 'Stop'\n"
        "$desktop = [Environment]::GetFolderPath('Desktop')\n"
        "if (-not $desktop) { throw 'no desktop' }\n"
        "$lnk = Join-Path $desktop 'PhigrosNote.lnk'\n"
        "$ws = New-Object -ComObject WScript.Shell\n"
        "$s = $ws.CreateShortcut($lnk)\n"
        f"$s.TargetPath = '{exe_q}'\n"
        f"$s.WorkingDirectory = '{wd_q}'\n"
        f"$s.IconLocation = '{exe_q},0'\n"
        "$s.Description = 'PhigrosNote'\n"
        "$s.Save()\n"
    )
    path = ""
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".ps1", delete=False,
                                         encoding="utf-8-sig") as f:
            f.write(script)
            path = f.name
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", path],
            capture_output=True, timeout=30, startupinfo=_hidden_startup(),
            creationflags=CREATE_NO_WINDOW,
        )
        if res.returncode != 0:
            err = res.stderr.decode("utf-8", "replace").strip().splitlines()
            return False, err[-1] if err else f"exit {res.returncode}"
        return True, ""
    except Exception as e:
        return False, str(e)
    finally:
        if path:
            try:
                os.remove(path)
            except OSError:
                pass


def browse_folder(initial: str) -> str | None:
    """弹出系统文件夹选择框（PowerShell WinForms，路径经 Base64 传回避免编码问题）。"""
    script = (
        "Add-Type -AssemblyName System.Windows.Forms\n"
        "$d = New-Object System.Windows.Forms.FolderBrowserDialog\n"
        "$d.Description = '选择 PhigrosNote 安装目录'\n"
        "$d.ShowNewFolderButton = $true\n"
        "$init = $env:PN_INIT\n"
        "if ($init -and (Test-Path -LiteralPath $init)) { $d.SelectedPath = $init }\n"
        "$r = $d.ShowDialog()\n"
        "if ($r -eq [System.Windows.Forms.DialogResult]::OK) {\n"
        "  [Console]::Out.Write([Convert]::ToBase64String("
        "[Text.Encoding]::UTF8.GetBytes($d.SelectedPath)))\n"
        "}\n"
    )
    path = ""
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".ps1", delete=False,
                                         encoding="utf-8-sig") as f:
            f.write(script)
            path = f.name
        env = dict(os.environ, PN_INIT=initial or "")
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Sta", "-ExecutionPolicy", "Bypass", "-File", path],
            capture_output=True, timeout=300, env=env, startupinfo=_hidden_startup(),
            creationflags=CREATE_NO_WINDOW,
        )
        out = res.stdout.decode("ascii", "ignore").strip()
        if not out:
            return None
        return base64.b64decode(out).decode("utf-8")
    except Exception:
        return None
    finally:
        if path:
            try:
                os.remove(path)
            except OSError:
                pass


def _normalize_dir(text: str) -> str:
    text = (text or "").strip().strip('"').strip("'")
    if not text:
        return ""
    text = os.path.expandvars(os.path.expanduser(text))
    # 用户从“复制文件地址”粘贴时可能带引号或多余反斜杠
    return os.path.abspath(text)


# ============================================================
# 静默模式
# ============================================================
def silent_main(argv: list[str]) -> int:
    def opt(name: str, default=None):
        if name in argv:
            i = argv.index(name)
            if i + 1 < len(argv):
                return argv[i + 1]
            return default
        return default

    target = opt("--dir")
    if not target:
        print("用法：PhigrosNote-Setup.exe --silent --dir <安装目录> [--no-shortcut] [--launch]")
        return 2
    target = _normalize_dir(target)
    payload = payload_root()
    entries = collect_payload(payload)
    if not entries:
        print("安装失败：安装包内容缺失，请重新下载安装程序")
        return 1
    try:
        exe = install_manifest(entries, target)
    except InstallError as e:
        print(f"安装失败：{e}")
        return 1
    print(f"已安装到：{target}")
    if "--no-shortcut" not in argv:
        ok, err = create_desktop_shortcut(exe, target)
        print("已创建桌面快捷方式" if ok else f"桌面快捷方式创建失败：{err}")
    if "--launch" in argv:
        try:
            os.startfile(exe)  # type: ignore[attr-defined]
        except OSError as e:
            print(f"启动失败：{e}")
    return 0


# ============================================================
# 图形界面
# ============================================================
def _font_candidates():
    windir = os.environ.get("WINDIR", r"C:\Windows")
    return [
        os.path.join(windir, "Fonts", "msyhbd.ttc"),
        os.path.join(windir, "Fonts", "msyh.ttc"),
        os.path.join(windir, "Fonts", "simhei.ttf"),
        os.path.join(windir, "Fonts", "segoeui.ttf"),
    ]


class TextPainter:
    def __init__(self):
        self._fonts: dict[int, pygame.font.Font] = {}
        self._cache: dict[tuple, pygame.Surface] = {}

    def font(self, size: int) -> pygame.font.Font:
        px = size * SS
        if px not in self._fonts:
            f = None
            for path in _font_candidates():
                if os.path.isfile(path):
                    try:
                        f = pygame.font.Font(path, px)
                        break
                    except OSError:
                        pass
            if f is None:
                f = pygame.font.SysFont("microsoftyahei", px, bold=True)
            self._fonts[px] = f
        return self._fonts[px]

    def render(self, text: str, size: int, color) -> pygame.Surface:
        key = (text, size, color)
        surf = self._cache.get(key)
        if surf is None:
            if len(self._cache) > 400:
                self._cache.clear()
            surf = self.font(size).render(text, True, color)
            self._cache[key] = surf
        return surf

    def width(self, text: str, size: int) -> int:
        return self.font(size).size(text)[0] / SS

    def draw(self, dst: pygame.Surface, text: str, pos: tuple[float, float], size: int,
             color, anchor: str = "topleft"):
        surf = self.render(text, size, color)
        rect = surf.get_rect()
        x, y = pos[0] * SS, pos[1] * SS
        if anchor == "center":
            rect.center = (int(x), int(y))
        elif anchor == "midleft":
            rect.midleft = (int(x), int(y))
        elif anchor == "midright":
            rect.midright = (int(x), int(y))
        elif anchor == "topright":
            rect.topright = (int(x), int(y))
        else:
            rect.topleft = (int(x), int(y))
        dst.blit(surf, rect)
        return rect


def _wrap(text: str, painter: TextPainter, size: int, max_px: float) -> list[str]:
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if painter.width(cur + ch, size) > max_px and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur or not lines:
        lines.append(cur)
    return lines[:2]


def run_gui() -> int:
    os.environ.setdefault("SDL_VIDEO_CENTERED", "1")
    pygame.init()
    try:
        pygame.display.set_name(SETUP_TITLE)
    except Exception:
        pass
    screen = pygame.display.set_mode((LOGICAL_W, LOGICAL_H))
    pygame.display.set_caption(SETUP_TITLE)
    buf = pygame.Surface((LOGICAL_W * SS, LOGICAL_H * SS))
    clock = pygame.time.Clock()

    payload = payload_root()
    version = detect_version(payload)
    manifest = collect_payload(payload)
    exe_size = next((os.path.getsize(p) for rel, p in manifest if rel == "PhigrosNote.exe"), 0)
    total_size = sum(os.path.getsize(p) for _, p in manifest)

    icon = None
    icon_path = os.path.join(payload, "Assets", "icon.png")
    if os.path.isfile(icon_path):
        try:
            icon = pygame.transform.smoothscale(
                pygame.image.load(icon_path).convert_alpha(), (46 * SS, 46 * SS))
            pygame.display.set_icon(pygame.transform.smoothscale(icon, (32, 32)))
        except pygame.error:
            icon = None

    painter = TextPainter()
    state = {
        "path": default_install_dir(),
        "focus": False,
        "shortcut": True,
        "launch": True,
        "phase": "idle",          # idle | installing | done | error
        "status": "选择安装目录后点击「安装」",
        "status_kind": "info",    # info | ok | err
        "progress": 0.0,
        "launched": False,
        "hover": None,
        "caret": 0.0,
        "install_dir": "",
        "note": "",
    }
    events: queue.Queue = queue.Queue()

    def S(v):
        return int(round(v * SS))

    def srect(r):
        return pygame.Rect(S(r[0]), S(r[1]), S(r[2]), S(r[3]))

    def fill_round(dst, r, fill=None, border=None, radius=8, width=1):
        rr = srect(r)
        if fill is not None:
            pygame.draw.rect(dst, fill, rr, border_radius=S(radius))
        if border is not None:
            pygame.draw.rect(dst, border, rr, width=S(width), border_radius=S(radius))

    def toggle_rect(kind: str):
        return RECT_TOGGLE_SHORTCUT if kind == "shortcut" else RECT_TOGGLE_LAUNCH

    def hit(mouse, r):
        x, y = mouse[0], mouse[1]
        return r[0] <= x <= r[0] + r[2] and r[1] <= y <= r[1] + r[3]

    def primary_label():
        if state["phase"] == "done":
            return "启动 PhigrosNote"
        if state["phase"] == "error":
            return "重试安装"
        if state["phase"] == "installing":
            return "正在安装…"
        return "安装"

    def secondary_label():
        return "关闭" if state["phase"] in ("done", "error") else "退出"

    def clipboard_text() -> str:
        try:
            if not pygame.scrap.get_init():
                pygame.scrap.init()
            raw = pygame.scrap.get(pygame.SCRAP_TEXT)
            if not raw:
                return ""
            text = raw.decode("utf-8", "ignore").replace("\x00", "")
            return text.replace("\r", "").replace("\n", "").strip()
        except Exception:
            return ""

    def set_error(msg: str):
        state["phase"] = "error"
        state["status"] = msg
        state["status_kind"] = "err"

    def begin_install():
        target = _normalize_dir(state["path"])
        if not target:
            set_error("请先选择或输入安装目录")
            return
        drive, tail = os.path.splitdrive(target)
        if tail in ("\\", "/", ""):
            set_error("不能安装到磁盘根目录，请选择子目录")
            return
        if os.path.isfile(target):
            set_error("目标路径是一个文件，请选择文件夹")
            return
        state["path"] = target
        state["install_dir"] = target
        state["phase"] = "installing"
        state["progress"] = 0.0
        state["status"] = "正在安装…"
        state["status_kind"] = "info"
        state["focus"] = False
        state["launched"] = False
        want_shortcut = state["shortcut"]

        def worker():
            try:
                def on_progress(i, total, rel):
                    events.put(("progress", i, total, rel))

                exe = install_manifest(manifest, target, on_progress)
                note = ""
                if want_shortcut:
                    ok, err = create_desktop_shortcut(exe, target)
                    if not ok:
                        note = f"桌面快捷方式未创建（{err}）"
                events.put(("done", exe, note))
            except InstallError as e:
                events.put(("error", str(e)))
            except Exception as e:  # noqa: BLE001
                events.put(("error", f"安装失败：{e}"))

        threading.Thread(target=worker, daemon=True).start()

    def launch_game():
        exe = os.path.join(state["install_dir"], "PhigrosNote.exe")
        try:
            os.startfile(exe)  # type: ignore[attr-defined]
            state["launched"] = True
            state["status"] = "已启动 PhigrosNote"
            state["status_kind"] = "ok"
        except OSError as e:
            set_error(f"启动失败：{e}")

    def draw():
        now = time.perf_counter()
        buf.fill(BG)
        # 背景顶部一层淡青渐变光晕
        glow = pygame.Surface((LOGICAL_W * SS, 120 * SS), pygame.SRCALPHA)
        for y in range(0, 120 * SS, 2):
            a = int(22 * (1 - y / (120 * SS)) ** 2)
            pygame.draw.rect(glow, (*ACCENT, a), (0, y, LOGICAL_W * SS, 2))
        buf.blit(glow, (0, 0))

        # 顶栏
        if icon is not None:
            buf.blit(icon, (S(32), S(20)))
        painter.draw(buf, "PhigrosNote", (90, 18), 25, TEXT)
        painter.draw(buf, "安装程序", (90 + painter.width("PhigrosNote", 25) + 8, 24),
                     17, ACCENT)
        painter.draw(buf, "判定键摆盘与音效演示工具 · 一键安装到任意目录", (90, 54), 13, TEXT_2)
        if version:
            pill_w = max(58, painter.width(version, 13) + 24)
            pill = (LOGICAL_W - 32 - pill_w, 24, pill_w, 26)
            fill_round(buf, pill, fill=ACCENT_DEEP, border=ACCENT, radius=13, width=1)
            painter.draw(buf, version, (pill[0] + pill[2] / 2, pill[1] + pill[3] / 2),
                         13, ACCENT, anchor="center")
        pygame.draw.line(buf, PANEL_BORDER, (S(32), S(88)), (S(LOGICAL_W - 32), S(88)),
                         S(1))

        # 安装目录
        pygame.draw.rect(buf, MINT, (S(32), S(104), S(3), S(14)), border_radius=S(1))
        painter.draw(buf, "安装目录", (43, 102), 14, TEXT_2)
        focus = state["focus"]
        fill_round(buf, RECT_FIELD, fill=FIELD,
                   border=ACCENT if focus else FIELD_BORDER, radius=8, width=2 if focus else 1)
        path_text = state["path"] or ""
        size = 15
        avail = RECT_FIELD[2] - 24
        shown = path_text
        while painter.width(shown, size) > avail and len(shown) > 1:
            shown = "…" + shown[2:]
        painter.draw(buf, shown, (RECT_FIELD[0] + 12, RECT_FIELD[1] + RECT_FIELD[3] / 2),
                     size, TEXT, anchor="midleft")
        if focus and (now // 0.5) % 2 == 0:
            tx = RECT_FIELD[0] + 12 + painter.width(shown, size) + 1
            pygame.draw.line(buf, ACCENT, (S(tx), S(RECT_FIELD[1] + 9)),
                             (S(tx), S(RECT_FIELD[1] + RECT_FIELD[3] - 9)), S(1))
        browse_hover = state["hover"] == "browse" and state["phase"] != "installing"
        fill_round(buf, RECT_BROWSE, fill=PANEL if not browse_hover else (20, 34, 44),
                   border=ACCENT if browse_hover else FIELD_BORDER, radius=8, width=1)
        painter.draw(buf, "浏览…", (RECT_BROWSE[0] + RECT_BROWSE[2] / 2,
                                  RECT_BROWSE[1] + RECT_BROWSE[3] / 2),
                     14, ACCENT if browse_hover else TEXT, anchor="center")

        # 安装内容
        panel = (32, 186, 596, 106)
        fill_round(buf, panel, fill=PANEL, border=PANEL_BORDER, radius=10)
        painter.draw(buf, "将安装以下内容", (48, 198), 12, MINT)
        total_mb = f"{total_size / 1024 / 1024:.1f} MB"
        painter.draw(buf, f"共 {total_mb}", (612, 198), 12, TEXT_3, anchor="topright")
        rows = [
            ("PhigrosNote.exe", f"主程序（{exe_size / 1024 / 1024:.1f} MB）"),
            ("Assets/", "判定键贴图 · 音效 · 打击特效"),
            ("scripts/fonts/", "Saira Bold 字体"),
            ("README.md · CHANGELOG.md", "使用说明与更新日志"),
        ]
        for i, (name, desc) in enumerate(rows):
            y = 222 + i * 16
            pygame.draw.circle(buf, ACCENT, (S(51), S(y + 7)), S(2))
            painter.draw(buf, name, (61, y), 12, TEXT)
            painter.draw(buf, desc, (266, y), 12, TEXT_3)

        # 选项
        for kind, label in (("shortcut", "创建桌面快捷方式"),
                            ("launch", "安装完成后启动 PhigrosNote")):
            r = toggle_rect(kind)
            active = state[kind] and state["phase"] != "installing"
            disabled = state["phase"] == "installing"
            box = (r[0], r[1] + 3, 18, 18)
            fill_round(buf, box, fill=ACCENT if active else FIELD,
                       border=FIELD_BORDER if disabled else (ACCENT if active else FIELD_BORDER),
                       radius=5, width=1)
            if active:
                pts = [(box[0] + 4.2, box[1] + 9.2), (box[0] + 7.8, box[1] + 12.8),
                       (box[0] + 13.8, box[1] + 5.4)]
                pygame.draw.lines(buf, DARK_TEXT, False,
                                  [(S(x), S(y)) for x, y in pts], S(2))
            painter.draw(buf, label, (r[0] + 28, r[1] + 11), 14,
                         TEXT_3 if disabled else (TEXT if active else TEXT_2),
                         anchor="midleft")

        # 状态文字
        kind = state["status_kind"]
        color = {"info": TEXT_2, "ok": MINT, "err": DANGER}.get(kind, TEXT_2)
        status_size = 13
        lines = _wrap(state["status"], painter, status_size, 596)
        for i, line in enumerate(lines):
            painter.draw(buf, line, (32, 344 + i * 16), status_size, color)
        if state["phase"] == "done" and state["note"]:
            painter.draw(buf, state["note"], (32, 344 + len(lines) * 16 - 1), 11, TEXT_3)

        # 进度条
        bar = (32, 378, 596, 8)
        fill_round(buf, bar, fill=(19, 27, 37), radius=4)
        p = max(0.0, min(1.0, state["progress"]))
        if p > 0:
            fill_round(buf, (bar[0], bar[1], max(8, bar[2] * p), bar[3]),
                       fill=MINT if state["phase"] == "done" else ACCENT, radius=4)

        # 按钮
        installing = state["phase"] == "installing"
        hover_p = state["hover"] == "primary" and not installing
        if installing:
            pfill = (30, 52, 64)
        elif hover_p:
            pfill = (96, 224, 255)
        else:
            pfill = ACCENT
        fill_round(buf, RECT_PRIMARY, fill=pfill, radius=9)
        painter.draw(buf, primary_label(),
                     (RECT_PRIMARY[0] + RECT_PRIMARY[2] / 2, RECT_PRIMARY[1] + RECT_PRIMARY[3] / 2),
                     15, TEXT_3 if installing else DARK_TEXT, anchor="center")
        hover_s = state["hover"] == "secondary" and not installing
        fill_round(buf, RECT_SECONDARY, fill=PANEL if not hover_s else (20, 30, 40),
                   border=FIELD_BORDER, radius=9)
        painter.draw(buf, secondary_label(),
                     (RECT_SECONDARY[0] + RECT_SECONDARY[2] / 2,
                      RECT_SECONDARY[1] + RECT_SECONDARY[3] / 2),
                     14, TEXT, anchor="center")

        pygame.transform.smoothscale(buf, (LOGICAL_W, LOGICAL_H), screen)
        pygame.display.flip()

    running = True
    while running:
        dt = clock.tick(60) / 1000.0
        state["caret"] += dt
        mouse = pygame.mouse.get_pos()

        # 悬停目标
        hover = None
        if hit(mouse, RECT_BROWSE):
            hover = "browse"
        elif hit(mouse, RECT_PRIMARY):
            hover = "primary"
        elif hit(mouse, RECT_SECONDARY):
            hover = "secondary"
        for kind in ("shortcut", "launch"):
            r = toggle_rect(kind)
            if hit(mouse, (r[0], r[1], r[2], r[3])):
                hover = kind
        state["hover"] = hover

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                if state["phase"] == "installing":
                    continue
                if state["phase"] == "done" and state["launch"] and not state["launched"]:
                    launch_game()
                running = False
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                pos = event.pos
                if hit(pos, RECT_FIELD) and state["phase"] in ("idle", "error"):
                    state["focus"] = True
                    state["caret"] = 0.0
                elif hit(pos, RECT_BROWSE) and state["phase"] != "installing":
                    state["focus"] = False
                    chosen = browse_folder(state["path"])
                    if chosen:
                        state["path"] = chosen
                        if state["phase"] == "error" and state["status"].startswith(("目标", "不能", "请先")):
                            state["phase"] = "idle"
                            state["status"] = "选择安装目录后点击「安装」"
                            state["status_kind"] = "info"
                elif hit(pos, RECT_TOGGLE_SHORTCUT) and state["phase"] != "installing":
                    state["shortcut"] = not state["shortcut"]
                    state["focus"] = False
                elif hit(pos, RECT_TOGGLE_LAUNCH) and state["phase"] != "installing":
                    state["launch"] = not state["launch"]
                    state["focus"] = False
                elif hit(pos, RECT_PRIMARY):
                    if state["phase"] in ("idle", "error"):
                        begin_install()
                    elif state["phase"] == "done":
                        launch_game()
                elif hit(pos, RECT_SECONDARY):
                    if state["phase"] == "installing":
                        continue
                    if state["phase"] == "done" and state["launch"] and not state["launched"]:
                        launch_game()
                    running = False
                else:
                    state["focus"] = False
            elif event.type == pygame.KEYDOWN:
                if state["focus"] and state["phase"] in ("idle", "error"):
                    mods = pygame.key.get_mods()
                    if event.key == pygame.K_BACKSPACE:
                        state["path"] = state["path"][:-1]
                    elif event.key == pygame.K_ESCAPE:
                        state["focus"] = False
                    elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                        begin_install()
                    elif event.key == pygame.K_v and (mods & pygame.KMOD_CTRL):
                        pasted = clipboard_text()
                        if pasted:
                            state["path"] = (state["path"] + pasted)[:260]
                    elif event.unicode and event.unicode.isprintable() and event.unicode != " ":
                        if len(state["path"]) < 260:
                            state["path"] += event.unicode
                    elif event.key == pygame.K_SPACE and len(state["path"]) < 260:
                        state["path"] += " "

        # 处理安装线程消息
        try:
            while True:
                msg = events.get_nowait()
                kind = msg[0]
                if kind == "progress":
                    _, i, total, rel = msg
                    state["progress"] = i / max(1, total)
                    state["status"] = f"正在安装… {i}/{total}  {rel}"
                elif kind == "done":
                    _, exe, note = msg
                    state["progress"] = 1.0
                    state["phase"] = "done"
                    state["note"] = note
                    state["status"] = f"安装完成 · 已安装到 {state['install_dir']}"
                    state["status_kind"] = "ok"
                    if state["launch"]:
                        launch_game()
                elif kind == "error":
                    state["progress"] = 0.0
                    set_error(msg[1])
        except queue.Empty:
            pass

        draw()

    pygame.quit()
    return 0


def main() -> int:
    if "--silent" in sys.argv:
        return silent_main(sys.argv[1:])
    try:
        return run_gui()
    except pygame.error as e:
        # 极少数无显示环境：尝试给出可读提示
        print(f"无法启动图形界面：{e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
