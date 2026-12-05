"""把本地仓库推送到 GitHub（自动建仓 + 推送全部版本标签）。

用法：
    set GITHUB_TOKEN=ghp_xxx
    python scripts/push_github.py [仓库名]

Token 需要 repo 权限（classic）或 Contents+Administration 读写（fine-grained）。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"


def api(path: str, token: str, method: str = "GET", payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "PhigrosNote-Push")
    if data:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode() or "{}")


def run(cmd: list[str], cwd: str):
    print("$", " ".join(cmd))
    subprocess.run(cmd, cwd=cwd, check=True)


def main():
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("缺少 GITHUB_TOKEN 环境变量")
        sys.exit(1)
    repo_name = sys.argv[1] if len(sys.argv) > 1 else "PhigrosNote"
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    me = api("/user", token)
    login = me["login"]
    print(f"账号：{login}")

    # 已存在则复用，否则创建
    try:
        repo = api(f"/repos/{login}/{repo_name}", token)
        print("仓库已存在：", repo["html_url"])
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        repo = api("/user/repos", token, "POST", {
            "name": repo_name,
            "description": "Phigros 风格判定键摆盘工具（Tap/Drag/Flick 双押提示、击打特效、资源包导入）",
            "private": False,
            "has_issues": True,
            "has_wiki": False,
        })
        print("已创建：", repo["html_url"])

    remote = f"https://{login}:{token}@github.com/{login}/{repo_name}.git"
    # 重置 origin，避免重复添加
    subprocess.run(["git", "remote", "remove", "origin"], cwd=root,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    run(["git", "remote", "add", "origin", remote], root)
    run(["git", "push", "-u", "origin", "HEAD:main", "--tags", "--force"], root)

    print("\n完成：", repo["html_url"])
    print("已推送分支 main 与全部版本标签：")
    tags = subprocess.run(["git", "tag"], cwd=root, capture_output=True, text=True).stdout.split()
    print("  " + " ".join(tags))


if __name__ == "__main__":
    main()
