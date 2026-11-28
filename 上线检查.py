# -*- coding: utf-8 -*-
"""上线前完整性检查（照 03 目录的 上线检查.py 模式）。

检查项：
  A. JS 语法          —— 抽出 <script> 跑 node --check（汉化最容易出语法错）
  B. 假名残留         —— 扫**玩家可见**的部分（已剥离 HTML 注释与 JS 块注释）
                        用 [\u3041-\u3096\u30a1-\u30fa\u30fd-\u30ff]
                        （**故意排除 `・`(U+30FB)**，中文里也常用）
  C. 纯汉字日文残留    —— 假名扫不到「鑑定」「捜査」这类词，单独列 must_not
  D. 识别机制完整性    —— 候选集规模、字体、笔画表必须自洽
  E. 署名保留         —— 原作出处、作者署名、赞助链接、隐私政策
  F. 部署配置         —— og/canonical 是否指向自己的域名

用法：
    python 上线检查.py                 # 检查 index.html
    python 上线检查.py dist/index.html # 检查部署产物
"""
import io
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "index.html")

# 纯汉字的日文残留（假名扫不到，必须单独列）
MUST_NOT = [
    "鑑定", "対称", "鑑識", "捜査", "解読", "瀕死", "遺書",
    "お題", "犯人の名前", "遺した言葉", "証拠品", "鑑識課",
]

# 必须保留的原作出处
MUST_KEEP = [
    ("red-freegames.github.io", "原站链接"),
    ("RED FREE GAMES", "原作者署名"),
    ("buymeacoffee.com/red_freegames", "赞助链接"),
    ("red-freegames.github.io/privacy.html", "隐私政策"),
]

# 识别机制必须存在
MUST_HAVE = [
    ("const KANJI_STROKES", "汉字笔画表"),
    ("const STAGES", "关卡数据"),
    ("Noto Sans SC", "中文识别字体（黑体）"),
    ("Noto Serif SC", "中文识别字体（宋体）"),
    ("RECOG_STYLES", "识别样式表"),
    ("const RECOG_FONT", "识别字体常量"),
    ("const FONT_TEXT", "字体预加载字符集"),
]

KANA = re.compile(r"[\u3041-\u3096\u30a1-\u30fa\u30fd-\u30ff]")

n_pass = 0
n_fail = 0
n_warn = 0


def ok(msg):
    global n_pass
    n_pass += 1
    print("  [OK]   %s" % msg)


def bad(msg):
    global n_fail
    n_fail += 1
    print("  [失败] %s" % msg)


def warn(msg):
    global n_warn
    n_warn += 1
    print("  [警告] %s" % msg)


def strip_comments(s):
    """剥离 HTML 注释与 JS 块注释/行注释，保留行结构以便定位。

    这样「注释里的日文」不会被误判成玩家可见文案。
    行尾注释要小心：JS 字符串里可能含 `//`（如 URL），所以用
    「不在引号内」来判断，先按字符串切分再找 `//`。
    """
    s = re.sub(r"<!--[\s\S]*?-->", lambda m: re.sub(r"[^\n]", " ", m.group(0)), s)
    s = re.sub(r"/\*[\s\S]*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), s)
    # 行注释：逐行找「不在单/双引号内」的 //
    out = []
    for line in s.split("\n"):
        in_s = None
        cut = None
        i = 0
        while i < len(line):
            c = line[i]
            if in_s:
                if c == "\\":
                    i += 2
                    continue
                if c == in_s:
                    in_s = None
            elif c in "'\"":
                in_s = c
            elif c == "/" and i + 1 < len(line) and line[i + 1] == "/":
                cut = i
                break
            i += 1
        if cut is not None:
            line = line[:cut]
        out.append(line)
    return "\n".join(out)


def main():
    if not os.path.exists(TARGET):
        print("✗ 找不到 %s" % TARGET)
        return 1
    with io.open(TARGET, encoding="utf-8") as fh:
        s = fh.read()
    lines = s.split("\n")
    print("=" * 70)
    print("上线检查：%s" % os.path.relpath(TARGET, HERE))
    print("=" * 70)

    # ---- A. JS 语法 ----
    print("\n[A] JS 语法")
    blocks = re.findall(r"<script\b[^>]*>([\s\S]*?)</script>", s, re.I)
    code = "\n;\n".join(b for b in blocks if b.strip())
    if not code.strip():
        bad("没找到 <script> 内容")
    else:
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False,
                                         encoding="utf-8") as fh:
            fh.write(code)
            tmp = fh.name
        try:
            p = subprocess.run(["node", "--check", tmp], capture_output=True,
                               text=True, timeout=60, encoding="utf-8",
                               errors="replace")
            if p.returncode == 0:
                ok("node --check 通过（%d 行）" % len(code.split("\n")))
            else:
                bad("JS 语法错误：%s" % (p.stderr or "").strip()[:300])
        except FileNotFoundError:
            warn("没装 node，跳过 JS 语法检查")
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass

    # ---- B. 假名残留（只查玩家可见部分）----
    print("\n[B] 假名残留（排除 ・ U+30FB，仅查玩家可见文案）")
    vis = strip_comments(s)
    # 识别机制本身必须保留假名（候选集/假名表/假名正则），把这些行排除
    MECHANISM = re.compile(
        r"const\s+(KATAKANA|HIRAGANA)\b|scriptOf\s*=>|/\[ァ-ヶ\]/|/\[ぁ-ゖ\]/")
    vlines = vis.split("\n")
    hits = []
    for i, l in enumerate(vlines, 1):
        if MECHANISM.search(l):
            continue
        if KANA.search(l):
            hits.append((i, l.strip()))
    if hits:
        bad("玩家可见部分还有假名 %d 处" % len(hits))
        for i, l in hits[:10]:
            print("        %d | %s" % (i, l[:100]))
    else:
        ok("玩家可见部分无假名残留（假名候选表已按机制豁免）")

    # 注释里的日文（不影响玩家，但要知道）
    com = []
    for i, l in enumerate(lines, 1):
        st = l.strip()
        if KANA.search(l) and st.startswith(("//", "*", "/*")):
            com.append((i, st))
    block_com = sum(1 for l in lines
                    if KANA.search(l) and not l.strip().startswith(("//", "*", "/*"))
                    and strip_comments(l) != l)
    if com or block_com:
        warn("代码注释里还有日文（不影响玩家，共 %d 行）"
             % (len(com) + block_com))

    # ---- C. 纯汉字日文残留 ----
    print("\n[C] 纯汉字日文残留（玩家可见部分）")
    vtext = "\n".join(vlines)
    found = [w for w in MUST_NOT if w in vtext]
    if found:
        bad("仍含日文词：%s" % "、".join(found))
        for w in found:
            for i, l in enumerate(vlines, 1):
                if w in l:
                    print("        %d | %s" % (i, l.strip()[:100]))
                    break
    else:
        ok("无纯汉字日文残留")

    # ---- D. 识别机制 ----
    print("\n[D] 识别机制完整性")
    for needle, label in MUST_HAVE:
        if needle in s:
            ok("%s" % label)
        else:
            bad("缺少 %s（%s）" % (label, needle))

    ks = re.search(r"const KANJI_STROKES = \{\};(.*?)\.forEach", s, re.S)
    if ks:
        chars = set()
        for _, grp in re.findall(r"\[(\d+), '([^']+)'\]", ks.group(1)):
            chars.update(grp)
        n = len(chars)
        if 60 <= n <= 200:
            ok("候选集 %d 字，在实测甜区 60~200 内" % n)
        else:
            bad("候选集 %d 字，超出甜区 60~200" % n)

    stg = re.search(r"const STAGES = \[([\s\S]*?)\n\];", s)
    if stg:
        counts = [len(re.findall(r"\['", blk))
                  for blk in re.findall(r"odai: \[([\s\S]*?)\] \}", stg.group(1))]
        if len(counts) == 4 and all(c >= 10 for c in counts):
            ok("四关名字数 %s" % "/".join(str(c) for c in counts))
        else:
            bad("四关名字数异常：%s" % counts)

    # ---- E. 署名保留 ----
    print("\n[E] 署名与原作出处")
    for needle, label in MUST_KEEP:
        if needle in s:
            ok("保留 %s" % label)
        else:
            bad("丢失 %s（%s）" % (label, needle))

    # ---- F. 部署配置 ----
    print("\n[F] 部署配置")
    if "1ave1.github.io/linzhong-liuyan" in s:
        ok("og/canonical 指向自己的域名")
    else:
        warn("og/canonical 还没指向 1ave1.github.io/linzhong-liuyan")

    print()
    print("=" * 70)
    print("通过 %d 项，失败 %d 项，警告 %d 项" % (n_pass, n_fail, n_warn))
    print("=" * 70)
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
