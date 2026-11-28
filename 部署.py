# -*- coding: utf-8 -*-
"""一键替换站点域名 + 重建 dist 部署包。

用法：
    python 部署.py 你的域名              # 例如  python 部署.py 1ave1.github.io/15sec-kaiju
    python 部署.py https://example.com/x # 也可以带路径

它会做三件事：
  1. 把 index.html 里的原站域名换成你的部署域名
  2. 压缩 og.jpg（并生成 og.png 备用）并构建 dist/ 部署包
  3. 打印后续步骤

注意：
  - 原作者署名与原站链接（red-freegames.github.io/15byou-kaiju/）**不会**被动到
  - og:image 指向你的域名，社交预览图才能正确显示
"""
import io
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(HERE, "dist")
ORIGIN = "https://red-freegames.github.io/dying-calligraphy/"


def set_domain(domain):
    """把部署域名写进 og/canonical 等标签；原作者链接保持不动。"""
    if not domain.startswith("http"):
        domain = "https://" + domain
    domain = domain.rstrip("/") + "/"

    p = os.path.join(HERE, "index.html")
    with io.open(p, "r", encoding="utf-8") as fh:
        t = fh.read()

    pats = [
        # og:image / twitter:image —— 必须是自己的域名，否则社交平台取不到图
        (r'(<meta property="og:image" content=")https://[^"]+(\?v=\d+)?(")',
         r'\g<1>%sog.jpg\g<3>' % domain),
        (r'(<meta name="twitter:image" content=")https://[^"]+(\?v=\d+)?(")',
         r'\g<1>%sog.jpg\g<3>' % domain),
        # og:url / canonical —— 指向自己的部署地址
        (r'(<meta property="og:url" content=")https://[^"]+(")',
         r'\g<1>%s\g<2>' % domain),
        (r'(<link rel="canonical" href=")https://[^"]+(")',
         r'\g<1>%s\g<2>' % domain),
    ]
    count = 0
    for pat, rep in pats:
        t, k = re.subn(pat, rep, t)
        count += k

    with io.open(p, "w", encoding="utf-8") as fh:
        fh.write(t)
    return count


def build_og():
    """压缩 og.jpg 输出到 dist/。PIL 不可用时直接复制原图。"""
    src = os.path.join(HERE, "og.jpg")
    if not os.path.exists(src):
        return False
    out = os.path.join(DIST, "og.jpg")
    try:
        from PIL import Image
        im = Image.open(src).convert("RGB")
        q = im.convert("P", palette=Image.ADAPTIVE, colors=256)
        q.save(out, "JPEG", optimize=True, quality=88)
    except Exception:
        shutil.copy2(src, out)
    return True


def build_dist():
    # dist 可能被本地服务器占用，逐个删文件再删目录
    if os.path.isdir(DIST):
        for f in os.listdir(DIST):
            fp = os.path.join(DIST, f)
            try:
                os.remove(fp)
            except OSError:
                pass
        try:
            os.rmdir(DIST)
        except OSError:
            pass
    if not os.path.isdir(DIST):
        os.makedirs(DIST)
    shutil.copy2(os.path.join(HERE, "index.html"), os.path.join(DIST, "index.html"))
    build_og()
    # .nojekyll —— 让 Pages 把 _ 开头目录当普通文件
    with open(os.path.join(DIST, ".nojekyll"), "w") as fh:
        fh.write("")
    return DIST


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1

    domain = sys.argv[1]
    n = set_domain(domain)
    print("✓ 部署域名已写入（%d 处）" % n)

    dist = build_dist()
    print("✓ dist/ 已重建：")
    for f in sorted(os.listdir(dist)):
        sz = os.path.getsize(os.path.join(dist, f)) // 1024
        print("    %-12s %6d KB" % (f, sz))

    print()
    print("接下来：")
    print("  python 上传.py             # 推送到 GitHub Pages")
    print()
    print("  之后每次改代码：")
    print("    python 部署.py %s" % domain)
    print("    python 上传.py")
    print("  （Pages 构建约需 1~2 分钟，稍后刷新即可）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
