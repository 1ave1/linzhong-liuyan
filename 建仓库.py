# -*- coding: utf-8 -*-
"""创建 GitHub 仓库并开启 Pages（main 分支 + 根目录）。

照 03《15秒怪兽》的配置：Pages 分支用 main，来源用根目录。
（建 Pages 时如果用 gh-pages 会报「The gh-pages branch must exist before GitHub Pages can be built」，
  所以从一开始就用 main + 根目录。）

用法：
    python 建仓库.py                       # 用默认仓库名
    python 建仓库.py --repo 仓库名
    python 建仓库.py --visibility private
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

OWNER = "1ave1"
DEFAULT_REPO = "linzhong-liuyan"
BRANCH = "main"


def get_token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=30,
                       encoding="utf-8", errors="replace")
    for line in p.stdout.split("\n"):
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    return None


def api(method, path, token, data=None, tries=5):
    url = "https://api.github.com" + path
    body = json.dumps(data).encode("utf-8") if data is not None else None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=body, method=method, headers={
                "Authorization": "Bearer " + token,
                "User-Agent": "deploy-script",
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
            })
            with urllib.request.urlopen(req, timeout=120) as r:
                raw = r.read().decode("utf-8")
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:400]
            if e.code in (502, 503, 504) and i < tries - 1:
                time.sleep(3)
                continue
            raise RuntimeError("HTTP %d %s" % (e.code, detail))
        except Exception as e:
            if i < tries - 1:
                time.sleep(3 * (i + 1))
                continue
            raise RuntimeError(str(e))
    raise RuntimeError("重试耗尽")


def main():
    repo = DEFAULT_REPO
    visibility = "public"
    args = sys.argv[1:]
    if "--repo" in args:
        repo = args[args.index("--repo") + 1]
    if "--visibility" in args:
        visibility = args[args.index("--visibility") + 1]

    token = get_token()
    if not token:
        print("✗ 没有 GitHub 凭据")
        return 1
    print("✓ 凭据已就绪")

    # ---- 1) 建仓库 ----
    try:
        r = api("POST", "/user/repos", token, {
            "name": repo,
            "description": "《临终留言》—— 中文本地化版。用血在地板上写下凶手名字的文字识别动作游戏。",
            "private": visibility == "private",
            "auto_init": True,
        })
        print("✓ 仓库已创建：%s" % r["html_url"])
    except RuntimeError as e:
        if "already exists" in str(e):
            print("· 仓库已存在，跳过创建")
        else:
            print("✗ 创建仓库失败：%s" % e)
            return 1

    # ---- 2) 等 main 分支就绪（auto_init 会异步创建）----
    for i in range(10):
        try:
            st = api("GET", "/repos/%s/%s/git/ref/heads/%s" % (OWNER, repo, BRANCH), token)
            print("✓ main 分支就绪：%s" % st["object"]["sha"][:8])
            break
        except RuntimeError:
            time.sleep(2)
    else:
        print("! main 分支还没出现，稍后再开 Pages")

    # ---- 3) 开 Pages（main + 根目录）----
    try:
        r = api("POST", "/repos/%s/%s/pages" % (OWNER, repo), token, {
            "source": {"branch": BRANCH, "path": "/"},
        })
        print("✓ Pages 已开启：%s" % r.get("html_url"))
    except RuntimeError as e:
        if "already exists" in str(e) or "HTTP 409" in str(e):
            print("· Pages 已存在，跳过")
            try:
                r = api("GET", "/repos/%s/%s/pages" % (OWNER, repo), token)
                print("  当前配置：%s" % json.dumps(r.get("source"), ensure_ascii=False))
            except RuntimeError:
                pass
        else:
            print("! 开启 Pages 失败：%s" % e)

    print()
    print("接下来：")
    print("  python 部署.py %s.github.io/%s" % (OWNER, repo))
    print("  python 上传.py")
    print()
    print("线上地址：https://%s.github.io/%s/" % (OWNER, repo))
    return 0


if __name__ == "__main__":
    sys.exit(main())
