# -*- coding: utf-8 -*-
"""从 index.html 中抽取所有面向玩家的日文文案，输出到 文案清单.md。

用法：
    python 抽取文案.py            # 生成 文案清单.md
    python 抽取文案.py --json     # 同时输出 文案清单.json
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "index.html")


def is_jp(s):
    """是否含有日文假名或日文标点（汉字单独不判定，因为中文也用汉字）。"""
    return bool(re.search(r"[\u3040-\u309f\u30a0-\u30ff\u3000-\u303f\uff65-\uff9f]", s))


# 不能翻译的「假名表 / 标点集」—— 它们是识别算法的候选集与切分依据，
# 一旦翻译，游戏的核心识别机制（方向特征网格匹配）会失效。
NOT_TRANSLATABLE = {
    # KATAKANA / HIRAGANA 全表
    "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲンガギグゲゴザジズゼゾダヂヅデドバビブベボパピプペポ",
    "あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをんがぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽ",
    # 切句用的标点集
    "。、」）",
}


def is_not_translatable(s):
    return s.strip() in NOT_TRANSLATABLE


def extract():
    raw = io.open(SRC, encoding="utf-8").read()
    lines = raw.split("\n")
    items = []

    # ---------- 1. HTML 文本节点 ----------
    # 去掉 <style>/<script> 之后，只看真正的 body 文案
    body_start = raw.find("<body")
    body = raw[body_start:]
    # 去掉 script
    body_no_script = re.sub(r"<script[\s\S]*?</script>", "<!--SCRIPT-->", body)

    # 带属性的标签文本（如 <p class="x">文字</p>）
    for m in re.finditer(r"<(p|h1|h2|h3|li|span|label|button|a|small|em|b|figcaption|dt|dd)\b[^>]*>([^<>]+)</\1>", body_no_script):
        text = m.group(2).strip()
        if not text or not is_jp(text):
            continue
        line_no = raw[:body_start + m.start()].count("\n") + 1
        items.append({
            "line": line_no,
            "zone": "HTML",
            "tag": m.group(1),
            "text": re.sub(r"\s+", " ", text),
        })

    # ---------- 2. 属性里的日文 ----------
    for m in re.finditer(r'\b(content|title|alt|aria-label|placeholder)="([^"]*)"', body_no_script):
        text = m.group(2).strip()
        if not text or not is_jp(text):
            continue
        line_no = raw[:body_start + m.start()].count("\n") + 1
        items.append({"line": line_no, "zone": "ATTR:" + m.group(1), "tag": "-", "text": text})

    # ---------- 3. JS 里的字符串字面量 ----------
    js_start = raw.find("<script")
    js_end = raw.rfind("</script>")
    js = raw[js_start:js_end]
    js_base_line = raw[:js_start].count("\n")

    for m in re.finditer(r"'([^'\\\n]*(?:\\.[^'\\\n]*)*)'|`([^`\\]*(?:\\.[^`\\]*)*)`|\"([^\"\\\n]*(?:\\.[^\"\\\n]*)*)\"", js):
        text = (m.group(1) or m.group(2) or m.group(3) or "")
        if not text or not is_jp(text):
            continue
        # 排除明显的代码路径 / 正则
        if text.startswith("http") or text.startswith("hsl") or text.startswith("#"):
            continue
        # 排除假名表与标点集（识别算法依赖，翻译会破坏机制）
        if is_not_translatable(text):
            continue
        line_no = js_base_line + js[:m.start()].count("\n") + 1
        items.append({
            "line": line_no,
            "zone": "JS",
            "tag": "-",
            "text": re.sub(r"\s+", " ", text.strip()),
        })

    # 去重（同一行同一文本）
    seen = set()
    out = []
    for it in items:
        key = (it["line"], it["text"])
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    out.sort(key=lambda x: x["line"])
    return out


def dump_md(items):
    L = []
    L.append("# 文案清单 —— 待翻译的日文原文\n")
    L.append("> 本文件由 `抽取文案.py` 自动生成，用于对照翻译。")
    L.append("> 只包含**面向玩家显示**的文案；代码注释、变量名、URL 不在其中。\n")
    L.append("- 源文件：`index.html`")
    L.append("- 抽取条目数：**%d**\n" % len(items))

    # 按区域分组
    zones = {}
    for it in items:
        key = it["zone"] if it["zone"] in ("HTML", "JS") else "HTML"
        zones.setdefault(key, []).append(it)

    L.append("## 目录\n")
    for z in ("HTML", "JS"):
        L.append("- %s —— %d 条" % (z, len(zones.get(z, []))))
    L.append("")

    for z in ("HTML", "JS"):
        L.append("## %s\n" % z)
        L.append("| 行号 | 标签 | 原文 |")
        L.append("|---|---|---|")
        for it in zones.get(z, []):
            t = it["text"].replace("|", "\\|")
            L.append("| %d | %s | %s |" % (it["line"], it["tag"], t))
        L.append("")
    return "\n".join(L)


def main():
    items = extract()
    md = dump_md(items)
    out = os.path.join(HERE, "文案清单.md")
    with io.open(out, "w", encoding="utf-8") as fh:
        fh.write(md)
    print("✓ 已生成 %s（%d 条文案）" % (os.path.basename(out), len(items)))

    if "--json" in sys.argv:
        j = os.path.join(HERE, "文案清单.json")
        with io.open(j, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(items, ensure_ascii=False, indent=2))
        print("✓ 已生成 %s" % os.path.basename(j))

    # 统计
    by_line = {}
    for it in items:
        by_line[it["line"]] = it["text"]
    print("\n按行号分布（前 20 个密集区）:")
    dense = sorted(by_line.items(), key=lambda x: x[0])
    prev = None
    run = []
    for ln, tx in dense:
        if prev is not None and ln - prev > 3:
            if len(run) >= 3:
                print("  行 %d-%d：%d 条" % (run[0][0], run[-1][0], len(run)))
            run = []
        run.append((ln, tx))
        prev = ln
    if len(run) >= 3:
        print("  行 %d-%d：%d 条" % (run[0][0], run[-1][0], len(run)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
