# -*- coding: utf-8 -*-
"""用 GitHub API 上传 dist 文件。

优先使用 Git Data API（blob → tree → commit → ref），一次性原子提交全部文件。
若 Git Data API 失败，回退到 Contents API 逐文件 PUT。

用法：
    python 上传.py
    python 上传.py --repo 仓库名
"""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(HERE, "dist")
OWNER = "1ave1"
BRANCH = "main"
DEFAULT_REPO = "linzhong-liuyan"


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
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=body, method=method, headers={
                "Authorization": "Bearer " + token,
                "User-Agent": "deploy-script",
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
            })
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:300]
            if e.code in (502, 503, 504) and i < tries - 1:
                time.sleep(3)
                continue
            raise RuntimeError("HTTP %d %s" % (e.code, detail))
        except Exception as e:
            last = e
            if i < tries - 1:
                wait = 3 * (i + 1)
                print("      连接中断(%s)，%d 秒后重试 %d/%d"
                      % (type(e).__name__, wait, i + 2, tries))
                time.sleep(wait)
                continue
            raise RuntimeError(str(e))
    raise RuntimeError(str(last))


def get_sha(token, repo, path):
    try:
        d = api("GET", "/repos/%s/%s/contents/%s" % (OWNER, repo, path), token)
        return d.get("sha")
    except RuntimeError:
        return None


def upload_via_git_data(token, repo, files):
    """Git Data API：blob → tree → commit → ref，一次性原子提交。"""
    st = api("GET", "/repos/%s/%s/git/ref/heads/%s" % (OWNER, repo, BRANCH), token)
    head = st["object"]["sha"]
    print("  HEAD: %s" % head[:8])

    st = api("GET", "/repos/%s/%s/git/commits/%s" % (OWNER, repo, head), token)
    base_tree = st["tree"]["sha"]

    entries = []
    for f in files:
        with open(os.path.join(DIST, f), "rb") as fh:
            content = fh.read()
        blob = api("POST", "/repos/%s/%s/git/blobs" % (OWNER, repo), token, {
            "content": base64.b64encode(content).decode("ascii"),
            "encoding": "base64",
        })
        entries.append({"path": f, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        print("  ✓ blob %-12s %6d bytes  %s" % (f, len(content), blob["sha"][:8]))

    tree = api("POST", "/repos/%s/%s/git/trees" % (OWNER, repo), token,
               {"base_tree": base_tree, "tree": entries})
    print("  new tree: %s" % tree["sha"][:8])

    commit = api("POST", "/repos/%s/%s/git/commits" % (OWNER, repo), token, {
        "message": "部署：更新 %s" % "、".join(files),
        "tree": tree["sha"],
        "parents": [head],
    })
    print("  new commit: %s" % commit["sha"][:8])

    api("PATCH", "/repos/%s/%s/git/refs/heads/%s" % (OWNER, repo, BRANCH), token,
        {"sha": commit["sha"], "force": False})
    print("  ✓ ref 已更新")
    return commit["sha"]


def upload_via_contents(token, repo, files):
    """回退方案：Contents API 逐文件 PUT。"""
    ok = True
    for f in files:
        with open(os.path.join(DIST, f), "rb") as fh:
            content = fh.read()
        b64 = base64.b64encode(content).decode("ascii")
        existing = get_sha(token, repo, f)
        payload = {
            "message": "部署：%s" % f,
            "content": b64,
            "branch": BRANCH,
        }
        if existing:
            payload["sha"] = existing
        try:
            r = api("PUT", "/repos/%s/%s/contents/%s" % (OWNER, repo, f),
                    token, payload)
            print("  ✓ %-12s %6d bytes  %s" % (f, len(content), r["commit"]["sha"][:8]))
        except RuntimeError as e:
            ok = False
            print("  ✗ %-12s 失败: %s" % (f, e))
    return ok


def main():
    repo = DEFAULT_REPO
    if "--repo" in sys.argv:
        repo = sys.argv[sys.argv.index("--repo") + 1]

    token = get_token()
    if not token:
        print("没有 GitHub 凭据")
        return 1
    print("✓ 凭据已就绪")

    if not os.path.isdir(DIST):
        print("dist/ 不存在，请先运行 部署.py")
        return 1
    files = sorted(f for f in os.listdir(DIST)
                   if os.path.isfile(os.path.join(DIST, f)))
    if not files:
        print("dist/ 是空的，请先运行 部署.py")
        return 1

    try:
        print("\n[Git Data API] 原子提交")
        upload_via_git_data(token, repo, files)
    except Exception as e:
        print("  ! Git Data API 失败(%s)，回退到 Contents API" % e)
        print("\n[Contents API] 逐文件上传")
        if not upload_via_contents(token, repo, files):
            print("\n部分文件上传失败")
            return 1

    print()
    print("✓ 全部上传完成")
    print("  仓库: https://github.com/%s/%s" % (OWNER, repo))
    print("  线上: https://%s.github.io/%s/" % (OWNER, repo))
    print()
    print("  Pages 正在构建，约 1~2 分钟后生效。")
    print("  之后每次改代码：")
    print("    python 部署.py %s.github.io/%s" % (OWNER, repo))
    print("    python 上传.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
