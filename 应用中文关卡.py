#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""应用中文版关卡数据到 index.html，并替换识别字体为中文字体。

三处替换：
  1. const STAGES = [...]        （原版 4 关 → 中文版 4 关）
  2. const KANJI_STROKES = {};    （原版 226 字 → 中文版 159 字）
  3. RECOG_FONT / RECOG_STYLES / CSS 字体（日文 → 中文）

用法：
    python 应用中文关卡.py --dry     # 只预览，不改文件
    python 应用中文关卡.py            # 实际写入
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
STROKES = os.path.join(HERE, "笔画表.json")
BANK = os.path.join(HERE, "中文勾选题库.json")

# 关卡参数
# len  = 墨迹长度基准（屏幕短边的倍数）
#       —— 由 标定len.py 实测标定：原版汉字关「墨迹量/len」≈ 855 墨迹单位/len，
#          中文版 len = avgInk / 855
# speed= 手臂速度上限（屏幕短边/秒）
STAGE_META = [
    {"name": "第一起案件", "type": "汉字3字", "sec": 10, "sway": 0.6, "speed": 1.30, "len": 2.50},
    {"name": "第二起案件", "type": "汉字3字", "sec": 13, "sway": 0.9, "speed": 1.30, "len": 2.79},
    {"name": "第三起案件", "type": "汉字3字", "sec": 18, "sway": 1.0, "speed": 1.05, "len": 2.87},
    {"name": "第四起案件", "type": "汉字4字", "sec": 16, "sway": 1.25, "speed": 1.55, "len": 3.92},
]

# ---- 字体替换（日文 → 中文）----
# 识别模板必须用中文字体，否则汉字会退化成默认字形，识别直接崩。
FONT_LINK_OLD = ('<link href="https://fonts.googleapis.com/css2?family=Yuji+Syuku&'
                  'family=Zen+Kaku+Gothic+New:wght@500;700;900&display=swap" rel="stylesheet">')
FONT_LINK_NEW = ('<link href="https://fonts.googleapis.com/css2?family=Ma+Shan+Zheng&'
                 'family=Noto+Serif+SC:wght@400;700&family=Noto+Sans+SC:wght@400;500;700;900&display=swap" '
                 'rel="stylesheet">')

RECOG_FONT_OLD = """const RECOG_FONT = '"Zen Kaku Gothic New","Hiragino Sans","Yu Gothic","Noto Sans JP",sans-serif';"""
RECOG_FONT_NEW = """const RECOG_FONT = '"Noto Sans SC","Source Han Sans SC","PingFang SC","Microsoft YaHei","Hiragino Sans GB",sans-serif';"""

RECOG_STYLES_OLD = """const RECOG_STYLES = [
  { font: s => `500 ${s}px ${RECOG_FONT}`, check: '500 40px "Zen Kaku Gothic New"' },
  { font: s => `400 ${s}px "Yuji Syuku","Yu Mincho","Hiragino Mincho ProN",serif`, check: '400 40px "Yuji Syuku"' },
];"""
RECOG_STYLES_NEW = """const RECOG_STYLES = [
  { font: s => `500 ${s}px ${RECOG_FONT}`, check: '500 40px "Noto Sans SC"' },
  { font: s => `400 ${s}px "Noto Serif SC","Source Han Serif SC","Songti SC","SimSun",serif`, check: '400 40px "Noto Serif SC"' },
];"""



def load_strokes():
    with io.open(STROKES, encoding="utf-8") as fh:
        return json.load(fh)


def load_bank():
    with io.open(BANK, encoding="utf-8") as fh:
        return json.load(fh)


def build_stages(st, bank):
    parts = []
    for i, meta in enumerate(STAGE_META):
        names = bank["stages"][i]["names"]
        tots = [sum(st[c] for c in nm) for nm in names]
        items = ", ".join("['%s', %d]" % (nm, t) for nm, t in zip(names, tots))
        parts.append(
            "  { name: '%s', sec: %d, type: '%s', sway: %s, speed: %s, len: %s,\n"
            "    odai: [%s] }," % (meta["name"], meta["sec"], meta["type"],
                                 meta["sway"], meta["speed"], meta["len"], items)
        )
    return "const STAGES = [\n" + "\n".join(parts) + "\n];"


def build_kanji(st, bank):
    allchars = set()
    for s in bank["stages"]:
        for nm in s["names"]:
            allchars.update(nm)
    groups = {}
    for c in allchars:
        v = st.get(c)
        if v is None:
            raise SystemExit("笔画表缺字：%s" % c)
        if v > 15:
            raise SystemExit("字 %s 有 %d 画，超过 MAXW=16" % (c, v))
        groups.setdefault(v, []).append(c)
    for v in groups:
        groups[v].sort()
    keys = sorted(groups)
    lines = []
    for i in range(0, len(keys), 6):
        chunk = keys[i:i + 6]
        lines.append(", ".join("[%d, '%s']" % (v, "".join(groups[v])) for v in chunk))
    return ("const KANJI_STROKES = {};\n[\n  " + ",\n  ".join(lines) +
            "\n].forEach(([n, s]) => { for (const ch of s) KANJI_STROKES[ch] = n; });")


def main():
    dry = "--dry" in sys.argv
    st = load_strokes()
    bank = load_bank()

    with io.open(INDEX, encoding="utf-8") as fh:
        src = fh.read()

    new_stages = build_stages(st, bank)
    new_kanji = build_kanji(st, bank)

    # --- 定位并替换 STAGES ---
    m = re.search(r"^const STAGES = \[.*?^\];", src, re.S | re.M)
    if not m:
        raise SystemExit("找不到 STAGES 块")
    old_stages = m.group(0)

    # --- 定位并替换 KANJI_STROKES ---
    m2 = re.search(r"^const KANJI_STROKES = \{\};.*?KANJI_STROKES\[ch\] = n; \}\);", src, re.S | re.M)
    if not m2:
        raise SystemExit("找不到 KANJI_STROKES 块")
    old_kanji = m2.group(0)

    print("=" * 72)
    print("替换预览")
    print("=" * 72)
    print("STAGES:        %d 字符 → %d 字符" % (len(old_stages), len(new_stages)))
    print("KANJI_STROKES: %d 字符 → %d 字符" % (len(old_kanji), len(new_kanji)))
    print()

    out = src.replace(old_stages, new_stages).replace(old_kanji, new_kanji)

    # --- 字体替换 ---
    font_changes = []
    if FONT_LINK_OLD in out:
        out = out.replace(FONT_LINK_OLD, FONT_LINK_NEW)
        font_changes.append("字体 <link>")
    if RECOG_FONT_OLD in out:
        out = out.replace(RECOG_FONT_OLD, RECOG_FONT_NEW)
        font_changes.append("RECOG_FONT")
    if RECOG_STYLES_OLD in out:
        out = out.replace(RECOG_STYLES_OLD, RECOG_STYLES_NEW)
        font_changes.append("RECOG_STYLES")
    print("字体替换：%s" % ("、".join(font_changes) if font_changes else "⚠️ 一处都没匹配到"))
    print()

    if dry:
        print("--- 新 STAGES ---")
        print(new_stages[:600] + ("..." if len(new_stages) > 600 else ""))
        print()
        print("--- 新 KANJI_STROKES ---")
        print(new_kanji[:600] + ("..." if len(new_kanji) > 600 else ""))
        print()
        print("(dry run，未写入)")
        return 0

    # 备份
    bak = os.path.join(HERE, "index.%s.bak" % time.strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(INDEX, bak)
    print("✓ 备份: %s" % os.path.basename(bak))

    with io.open(INDEX, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(out)
    print("✓ 已写入 index.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
