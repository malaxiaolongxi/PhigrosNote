"""推送全部版本并在 GitHub 发布 Release（附便携版 exe）。

用法：
    set GITHUB_TOKEN=ghp_xxx
    python scripts/release_github.py [标签，默认 v0.16]

效果：
    1. git push 所有提交与标签
    2. 创建/更新 Release，正文列出更新内容
    3. 上传 PhigrosNote.exe 作为附件，页面「Assets」里点一下即可下载运行
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
OWNER = "malaxiaolongxi"
REPO = "PhigrosNote"
EXE = r"D:\PhigrosNote\PhigrosNote.exe"


def api(path: str, token: str, method: str = "GET", payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "PhigrosNote-Release")
    if data:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode() or "{}")


def upload_asset(upload_url: str, token: str, path: str):
    name = os.path.basename(path)
    with open(path, "rb") as f:
        data = f.read()
    url = f"{upload_url}?name={name}"
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/octet-stream")
    req.add_header("User-Agent", "PhigrosNote-Release")
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read().decode())


BODY = """## 直接下载即玩

点击下方 **Assets → PhigrosNote.zip** 下载，解压得到 `PhigrosNote` 文件夹，双击里面的 `PhigrosNote.exe` 即可运行（首次启动会自动生成 `Assets` 素材文件夹）。

### 本版内容
- 按住滑动判定：Drag 持续触发、Flick 每次按下只触发一次、Tap 仅点击触发
- 添加功能独立为浮窗（类型 / 数量 / 分布 / 添加 / 清空）
- 所有退出音效统一改为返回音效
- 资源包导入使用 Windows 原生对话框，仅显示 .zip
- 资源包名超宽时跑马灯滚动
- 特效居中、双押按可见横轴判定、phi 金色菱形图标

### 说明
- 系统要求：Windows 10/11 64 位
- 首次运行会在 exe 同目录生成 `Assets/`（贴图、音效、特效）
- 导入的资源包写到 `Assets/Packs`，替换素材直接改 `Assets/` 里的文件即可
"""


def main():
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("缺少 GITHUB_TOKEN 环境变量")
        sys.exit(1)
    tag = sys.argv[1] if len(sys.argv) > 1 else "v0.16"
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    print("推送代码与标签…")
    subprocess.run(["git", "push", "origin", "HEAD:main", "--tags"], cwd=root, check=True)

    print("创建 Release…")
    try:
        rel = api(f"/repos/{OWNER}/{REPO}/releases/tags/{tag}", token)
        print("已存在：", rel["html_url"])
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        rel = api(f"/repos/{OWNER}/{REPO}/releases", token, "POST", {
            "tag_name": tag,
            "name": f"PhigrosNote {tag}",
            "body": BODY,
            "draft": False,
            "prerelease": False,
        })
        print("已创建：", rel["html_url"])

    # 已上传过同名附件则跳过
    existing = {a["name"] for a in api(f"/repos/{OWNER}/{REPO}/releases/{rel['id']}/assets", token)}
    if os.path.basename(ASSET) in existing:
        print("附件已存在，跳过上传")
    else:
        print("上传 zip（约 29MB，可能需要几十秒）…")
        asset = upload_asset(rel["upload_url"].split("{")[0], token, ASSET)
        print("已上传：", asset["browser_download_url"])

    print("\n完成：", rel["html_url"])


if __name__ == "__main__":
    main()
