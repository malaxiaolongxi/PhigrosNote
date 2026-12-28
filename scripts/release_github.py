"""推送全部版本，并为每个版本创建 GitHub Release（均可下载压缩包）。

用法：
    set GITHUB_TOKEN=ghp_xxx
    python scripts/release_github.py

效果：
    1. git push 所有提交与标签
    2. 每个 tag 建一个 Release，正文取该 tag 的说明；
       GitHub 会为每个 Release 自动生成 Source code (zip)
    3. 最新版本额外上传 PhigrosNote.zip（内含 PhigrosNote/PhigrosNote.exe 与 README.md）
       和 PhigrosNote-Setup.exe（图形安装程序，自选目录安装）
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
ASSETS = [
    r"D:\PhigrosNote\PhigrosNote.zip",
    r"D:\PhigrosNote\PhigrosNote-Setup.exe",
]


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
    req = urllib.request.Request(f"{upload_url}?name={name}", data=data, method="POST")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/octet-stream")
    req.add_header("User-Agent", "PhigrosNote-Release")
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(r.read().decode())


def git_out(args: list[str], cwd: str) -> str:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8").stdout.strip()


def ensure_release(token: str, tag: str, body: str) -> dict:
    try:
        return api(f"/repos/{OWNER}/{REPO}/releases/tags/{tag}", token)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    return api(f"/repos/{OWNER}/{REPO}/releases", token, "POST", {
        "tag_name": tag,
        "name": f"PhigrosNote {tag}",
        "body": body or f"{tag} 版本",
        "draft": False,
        "prerelease": False,
    })


def main():
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("缺少 GITHUB_TOKEN 环境变量")
        sys.exit(1)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    print("推送代码与标签…")
    subprocess.run(["git", "push", "origin", "HEAD:main", "--tags"], cwd=root, check=True)

    tags = [t for t in git_out(["git", "tag", "--sort=v:refname"], root).split("\n") if t]
    print(f"共 {len(tags)} 个版本：{', '.join(tags)}")

    latest = tags[-1] if tags else "v0.16"
    for tag in tags:
        body = git_out(["git", "tag", "-l", "--format=%(contents)", tag], root)
        rel = ensure_release(token, tag, body)
        print(f"  {tag} -> {rel['html_url']}")

    print(f"\n上传运行包到最新版本 {latest}…")
    rel = ensure_release(token, latest, "")
    existing = {a["name"] for a in api(
        f"/repos/{OWNER}/{REPO}/releases/{rel['id']}/assets", token)}
    for asset_path in ASSETS:
        name = os.path.basename(asset_path)
        if not os.path.isfile(asset_path):
            print("缺少附件，跳过：", asset_path)
            continue
        if name in existing:
            print("附件已存在，跳过：", name)
            continue
        asset = upload_asset(rel["upload_url"].split("{")[0], token, asset_path)
        print("已上传：", asset["browser_download_url"])

    print("\n完成，版本列表：", f"https://github.com/{OWNER}/{REPO}/releases")


if __name__ == "__main__":
    main()
