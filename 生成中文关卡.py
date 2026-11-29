# -*- coding: utf-8 -*-
"""生成中文版 STAGES / KANJI_STROKES 的 JS 代码块。

关键设计（依据 候选集分析.md + index.html 机制）：
  * KANJI_STROKES 必须**只包含中文版用到的字**，因为
    candidatesOf() 对汉字返回 Object.keys(KANJI_STROKES) —— 全集就是识别候选集。
  * 每个 odai 条目是 [名字, 总笔画数]，判定时和玩家实际笔画数比较。
  * len（墨迹长度基准）随名字总笔画放大，否则笔画多的名字会被判「写不完」。

用法：
    python 生成中文关卡.py            # 打印 JS 代码块
    python 生成中文关卡.py --write    # 直接写入 index.html
"""
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STROKES = os.path.join(HERE, "笔画表.json")
BANK = os.path.join(HERE, "中文勾选题库.json")
INDEX = os.path.join(HERE, "index.html")

# 关卡参数（与 中文候选题库.py 一致）
# sec  = 限时
# sway = 视野晃动强度（原版 0.6 / 0.9 / 1.0 / 1.25）
# speed= 手臂速度上限（屏幕短边/秒）
# len  = 墨迹长度基准（相对屏幕短边）—— 随名字总笔画缩放
STAGE_META = [
    {"name": "第一起案件", "type": "汉字3字", "sec": 10, "sway": 0.6, "speed": 1.70, "len": 2.1},
    {"name": "第二起案件", "type": "汉字3字", "sec": 13, "sway": 0.9, "speed": 1.70, "len": 2.7},
    {"name": "第三起案件", "type": "汉字3字", "sec": 18, "sway": 1.0, "speed": 1.30, "len": 2.8},
    {"name": "第四起案件", "type": "汉字4字", "sec": 16, "sway": 1.25, "speed": 2.00, "len": 4.2},
]


def load_strokes():
    with io.open(STROKES, encoding="utf-8") as fh:
        return json.load(fh)


def load_bank():
    with io.open(BANK, encoding="utf-8") as fh:
        return json.load(fh)


def fmt_names(names, per_line=9, indent="    "):
    """把名字列表格式化成 JS 数组字面量（多行 + .split(' ')）"""
    out = []
    for i in range(0, len(names), per_line):
        chunk = " ".join(names[i:i + per_line])
        out.append("'%s'" % chunk)
    return " +\n      ".join(out)


def build():
    st = load_strokes()
    bank = load_bank()

    # 1) 收集所有用字
    allchars = set()
    for s in bank["stages"]:
        for nm in s["names"]:
            allchars.update(nm)

    # 2) 按笔画分组（和原版 KANJI_STROKES 同款结构）
    groups = {}
    for c in allchars:
        v = st.get(c)
        if v is None:
            raise SystemExit("笔画表里没有这个字：%s" % c)
        if v > 15:
            raise SystemExit("字 %s 有 %d 画，超过 MAXW=16 的切分上限" % (c, v))
        groups.setdefault(v, []).append(c)
    for v in groups:
        groups[v].sort()

    # 3) 生成 STAGES
    stage_js = []
    for i, meta in enumerate(STAGE_META):
        names = bank["stages"][i]["names"]
        tots = [sum(st[c] for c in nm) for nm in names]
        # odai 格式：第三、四关汉字名只写名字，笔画数由 KANJI_STROKES 求和
        #           第一、二关也统一用「名字 + 总笔画」显式写，最稳
        items = ", ".join("['%s', %d]" % (nm, t) for nm, t in zip(names, tots))
        stage_js.append(
            "  { name: '%s', sec: %d, type: '%s', sway: %s, speed: %s, len: %s,\n"
            "    odai: [%s] },"
            % (meta["name"], meta["sec"], meta["type"], meta["sway"], meta["speed"],
               meta["len"], items)
        )

    # 4) 生成 KANJI_STROKES
    ks_lines = []
    keys = sorted(groups)
    for i in range(0, len(keys), 6):
        chunk = keys[i:i + 6]
        ks_lines.append(", ".join("[%d, '%s']" % (v, "".join(groups[v])) for v in chunk))
    ks_body = ",\n  ".join(ks_lines)

    return stage_js, ks_body, groups, bank


def main():
    stage_js, ks_body, groups, bank = build()

    print("=" * 72)
    print("候选集（= KANJI_STROKES 全集 = 识别器比形范围）")
    print("=" * 72)
    total = sum(len(v) for v in groups.values())
    print("%d 字，最大笔画 %d" % (total, max(groups)))
    print()
    for v in sorted(groups):
        print("  %2d 画 (%2d): %s" % (v, len(groups[v]), "".join(groups[v])))
    print()

    print("=" * 72)
    print("各关参数")
    print("=" * 72)
    st = load_strokes()
    for i, meta in enumerate(STAGE_META):
        names = bank["stages"][i]["names"]
        tots = [sum(st[c] for c in nm) for nm in names]
        avg = sum(tots) / len(tots)
        print("%s  %d字  %d个名字  笔画 %d~%d (均 %.1f)  len=%.1f"
              % (meta["name"], len(names[0]), len(names), min(tots), max(tots), avg, meta["len"]))
    print()

    out = []
    out.append("const STAGES = [")
    out.extend(stage_js)
    out.append("];")
    out.append("// 笔画数表：只含中文版实际用到的字 —— 这个集合就是识别器的比形范围")
    out.append("const KANJI_STROKES = {};")
    out.append("[")
    out.append("  " + ks_body)
    out.append("].forEach(([n, s]) => { for (const ch of s) KANJI_STROKES[ch] = n; });")

    code = "\n".join(out)
    print("=" * 72)
    print("生成的代码块")
    print("=" * 72)
    print(code[:1200] + ("\n  ... (共 %d 字符)" % len(code) if len(code) > 1200 else ""))

    if "--write" in sys.argv:
        with io.open(os.path.join(HERE, "_生成关卡.js"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(code + "\n")
        print()
        print("✓ _生成关卡.js（待替换进 index.html）")
    else:
        with io.open(os.path.join(HERE, "_生成关卡.js"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(code + "\n")
        print()
        print("✓ _生成关卡.js")
    return 0


if __name__ == "__main__":
    sys.exit(main())
