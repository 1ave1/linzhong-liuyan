# -*- coding: utf-8 -*-
"""汉化文案 —— 用 文案映射.json 批量替换 index.html 里的日文文案。

安全设计：
  1. 只在**字符串字面量**内替换（不碰代码标识符、不碰 URL）
  2. 替换前自动备份
  3. 替换后报告：命中了哪些、漏了哪些（漏的 = 映射表里有但文件里找不到）

用法：
    python 汉化文案.py --dry     # 只看命中报告，不改文件
    python 汉化文案.py           # 实际替换
"""
import io
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(HERE, "index.html")
MAP_FILE = os.path.join(HERE, "文案映射.json")

# 这些 token 绝对不能碰（URL、localStorage 键、CSS 类名等）
GUARD = [
    "red-freegames.github.io",
    "dying-calligraphy",
    "dying-message-",
    "buymeacoffee.com",
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "googleadservices",
]

# 日文 → 中文 的全局查找表（由 load_map + flatten 填充）
MAP = {}


def load_map():
    with io.open(MAP_FILE, encoding="utf-8") as fh:
        return json.load(fh)


def flatten(m):
    """把分组映射拉平成 [(日文, 中文)]，长键优先（避免子串先被替换）"""
    pairs = []

    def walk(node):
        if isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, str):
            pairs.append(node)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    # 先收集所有叶子（按分组名排序，组名本身也有含义）
    for group, node in m.items():
        if group.startswith("_"):
            continue
        if isinstance(node, dict):
            for k, v in node.items():
                if isinstance(v, str):
                    pairs.append((k, v))
    # 去重 + 长键优先
    seen = {}
    for k, v in pairs:
        if k not in seen:
            seen[k] = v
    out = sorted(seen.items(), key=lambda kv: -len(kv[0]))
    return out


def in_guard(idx, src):
    """该位置是否在受保护区域里"""
    for g in GUARD:
        p = src.rfind(g, 0, idx)
        if p != -1 and idx - p < 80:
            return True
    return False


def replace_in_literals(src, pairs):
    """替换两处：
       1. JS 字符串字面量（'...' "..." `...`）
       2. HTML 文本节点 + 属性值（不在标签内、不在 <script>/<style> 内）

    关键：用**单遍正则**同时匹配所有键（按长度降序），
    避免「先替换短片段 → 长句被切成两半 → 半汉化」。
    """
    hits = {}

    # 单遍正则：最长键在前
    keys = [k for k, _ in pairs]
    if not keys:
        return src, hits
    pattern = re.compile("|".join(re.escape(k) for k in keys))

    def apply_text(text):
        def rep(m):
            jp = m.group(0)
            cn = MAP[jp]
            hits[jp] = hits.get(jp, 0) + 1
            return cn
        return pattern.sub(rep, text)

    # ---- 1) JS 字符串字面量 ----
    lit_pat = re.compile(r"'(?:[^'\\\n]|\\.)*'|\"(?:[^\"\\\n]|\\.)*\"|`(?:[^`\\]|\\.)*`")
    out = []

    def do_lit(m):
        lit = m.group(0)
        if in_guard(m.start(), src):
            out.append(lit)
            return lit
        q = lit[0]
        inner = lit[1:-1]
        changed = apply_text(inner)
        if changed == inner:
            out.append(lit)
            return lit
        return q + changed + q

    result = lit_pat.sub(do_lit, src)

    # ---- 2) HTML：文本节点 + 属性值（跳过 <script> / <style> 块）----
    holes = []

    def stash(m):
        holes.append(m.group(0))
        return "\x00HOLE%d\x00" % (len(holes) - 1)

    result = re.sub(r"<script\b[^>]*>.*?</script>", stash, result, flags=re.S | re.I)
    result = re.sub(r"<style\b[^>]*>.*?</style>", stash, result, flags=re.S | re.I)

    attr_pat = re.compile(r'\b(placeholder|title|alt|aria-label|value)\s*=\s*"([^"]*)"')

    def do_attr(m):
        name, val = m.group(1), m.group(2)
        changed = apply_text(val)
        if changed == val:
            return m.group(0)
        return '%s="%s"' % (name, changed)

    result = attr_pat.sub(do_attr, result)

    def html_text(m):
        seg = m.group(0)
        if seg.startswith("<") or seg.startswith("<!--"):
            return seg
        if in_guard(m.start(), result):
            return seg
        return apply_text(seg)

    result = re.sub(r"<!--.*?-->|[^<]+", html_text, result, flags=re.S)

    # ---- 3) 占位符还原 ----
    def unstash(m):
        return holes[int(m.group(1))]

    result = re.sub(r"\x00HOLE(\d+)\x00", unstash, result)
    return result, hits


def main():
    dry = "--dry" in sys.argv
    global MAP
    m = load_map()
    pairs = flatten(m)
    MAP = dict(pairs)

    with io.open(INDEX, encoding="utf-8") as fh:
        src = fh.read()

    new, hits = replace_in_literals(src, pairs)

    print("=" * 74)
    print("汉化文案替换报告")
    print("=" * 74)
    print("映射条目：%d 条" % len(pairs))
    print("命中条目：%d 条" % len(hits))
    print()
    print("--- 已命中 ---")
    for jp, cn in pairs:
        if jp in hits:
            print("  [%2d] %s → %s" % (hits[jp], jp, cn))
    print()
    missing = [(jp, cn) for jp, cn in pairs if jp not in hits]
    if missing:
        print("--- 未命中（%d 条，可能已被替换或文本有出入）---" % len(missing))
        for jp, cn in missing:
            print("  %s → %s" % (jp, cn))
        print()

    changed = sum(1 for a, b in zip(src, new) if a != b)
    print("文件长度：%d → %d 字符（%+d）" % (len(src), len(new), len(new) - len(src)))

    if dry:
        print()
        print("(dry run，未写入)")
        return 0

    bak = os.path.join(HERE, "index.%s.bak" % time.strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(INDEX, bak)
    print("✓ 备份: %s" % os.path.basename(bak))

    with io.open(INDEX, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(new)
    print("✓ 已写入 index.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
