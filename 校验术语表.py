# -*- coding: utf-8 -*-
"""校验：术语对照表里「保留不译」的清单是否与代码实际一致。

检查项：
  1. 保留不译的字符串在代码中确实存在（防止表格与代码脱节）
  2. 行号仍然准确
  3. 假名表 / 汉字表 / 标点集没被误列入「可翻译」
  4. 案件题面（名字列表）位置正确

用法：
    python 校验术语表.py
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "index.html")

# (说明, 正则, 期望所在行)
MUST_EXIST = [
    ("KATAKANA 表", r"const KATAKANA = '[^']+'", 1037),
    ("HIRAGANA 表", r"const HIRAGANA = '[^']+'", 1038),
    ("KANJI_STROKES 表", r"const KANJI_STROKES = \{\}", 421),
    ("标点集", r"'。、」）'", 1505),
    ("提示遮挡符", r"i \? '〇' : ch", 1522),
    ("localStorage 键", r"const BEST_KEY = 'dying-calligraphy:best:v2'", 1893),
    ("下载文件名", r"dying-message-\$\{r\.no\}\.png", 1653),
    ("原站链接", r"https://red-freegames\.github\.io/dying-calligraphy/", None),
    ("原站落地页链接", r"const SITE_URL = 'https://red-freegames\.github\.io/'", None),
    ("反馈表单 ID", r"const FEEDBACK_VIEW = 'https://docs\.google\.com/forms/", None),
    ("GA 统计 ID", r"const GA_ID = 'G-FC7LD0DJTQ'", None),
    ("游戏名常量", r"const GAME_NAME = 'ダイイング・カリグラフィー'", None),
]

# 这些字面量里含假名，绝不能出现在「可翻译」清单中
FORBIDDEN_IN_TRANSLATABLE = [
    "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲンガギグゲゴザジズゼゾダヂヅデドバビブベボパピプペポ",
    "あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをんがぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽ",
    "。、」）",
]


def main():
    raw = io.open(SRC, encoding="utf-8").read()
    lines = raw.split("\n")
    ok = True

    print("=== 1) 保留不译项：存在性与行号 ===")
    for name, pat, want_line in MUST_EXIST:
        m = re.search(pat, raw)
        if not m:
            print("  ✗ %-22s 未找到" % name)
            ok = False
            continue
        line = raw[:m.start()].count("\n") + 1
        if want_line is None:
            print("  ✓ %-22s 存在（行 %d）" % (name, line))
        elif line == want_line:
            print("  ✓ %-22s 行 %d" % (name, line))
        else:
            print("  ✗ %-22s 行号漂移：期望 %d，实际 %d" % (name, want_line, line))
            ok = False

    print("\n=== 2) 假名表 / 标点集未混入可翻译清单 ===")
    cl = io.open(os.path.join(HERE, "文案清单.md"), encoding="utf-8").read()
    for s in FORBIDDEN_IN_TRANSLATABLE:
        if s in cl:
            print("  ✗ 清单中混入了不该翻译的字符集: %s..." % s[:12])
            ok = False
        else:
            print("  ✓ 已正确排除: %s..." % s[:12])

    print("\n=== 3) 案件题面（必须保留日文）===")
    st = re.search(r"const STAGES = \[([\s\S]*?)\n\];", raw)
    if not st:
        print("  ✗ 未找到 STAGES")
        ok = False
    else:
        block = st.group(1)
        # 每行 name: '第Nの事件'
        names = re.findall(r"name: '([^']+)'", block)
        odai_rows = re.findall(r"odai: (.*)", block)
        print("  案件数: %d" % len(names))
        for n in names:
            print("    · %s" % n)
        print("  题面行数: %d（全部必须保留日文）" % len(odai_rows))

    print("\n=== 4) 文案清单统计 ===")
    rows = [l for l in cl.split("\n") if l.startswith("| ") and "---" not in l]
    html_n = sum(1 for l in rows if l.count("|") == 5)
    print("  清单总条目: %d" % len(rows))

    print("\n" + ("全部通过 ✓" if ok else "存在问题 ✗"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
