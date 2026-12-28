"""构建 PhigrosNote 图形安装程序（installer/PhigrosNote-Setup.exe）。

用法：
    python installer/build.py

步骤：
    1. 按 setup.collect_payload 清单把发布文件（PhigrosNote.exe / Assets /
       scripts/fonts / README.md / CHANGELOG.md）暂存到 installer/payload_stage
    2. 用 PyInstaller 单文件打包 installer/setup.py（payload 作为内嵌数据）
    3. 把产物复制到仓库根目录 PhigrosNote-Setup.exe

前置：先按 README 重新编译 PhigrosNote.exe（src/dist/PhigrosNote.exe 同步到根目录）。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import setup as setup_mod  # noqa: E402


def main() -> int:
    exe = os.path.join(ROOT, "PhigrosNote.exe")
    if not os.path.isfile(exe):
        print(f"缺少 {exe}，请先编译主程序")
        return 1

    stage = os.path.join(HERE, "payload_stage")
    count, total = setup_mod.stage_payload(ROOT, stage)
    print(f"已暂存 {count} 个文件，共 {total / 1024 / 1024:.1f} MB")

    spec = os.path.join(HERE, "PhigrosNoteSetup.spec")
    dist = os.path.join(HERE, "dist")
    work = os.path.join(HERE, "build")
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm",
        "--distpath", dist, "--workpath", work, spec,
    ]
    print("PyInstaller 构建中…")
    res = subprocess.run(cmd, cwd=HERE)
    if res.returncode != 0:
        print("PyInstaller 构建失败")
        return res.returncode

    built = os.path.join(dist, "PhigrosNote-Setup.exe")
    if not os.path.isfile(built):
        print("未找到构建产物 PhigrosNote-Setup.exe")
        return 1
    target = os.path.join(ROOT, "PhigrosNote-Setup.exe")
    try:
        shutil.copy2(built, target)
    except PermissionError:
        print(f"无法覆盖 {target}：请先关闭正在运行的安装程序后再重试")
        return 1
    shutil.rmtree(stage, ignore_errors=True)
    size = os.path.getsize(target) / 1024 / 1024
    print(f"完成：{target}（{size:.1f} MB）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
