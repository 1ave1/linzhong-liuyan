# -*- coding: utf-8 -*-
"""从 中文候选题库.md 里提取你勾选的名字，生成题库 JSON。

勾选方式：把「选用」列的 ☐ 改成 1（或任意非 ☐ 的标记）。
    | 39 | 卢秀红 | 18 | 1 |   ← 选中
    | 40 | 司空仪 | 18 | ☐ |   ← 未选

用法：
    python 提取勾选.py
    python 提取勾选.py --check          # 只看勾选统计，不写文件
    python 提取勾选.py --src 其他文件.md
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SRC = os.path.join(HERE, "中文候选题库.md")
OUT = os.path.join(HERE, "中文勾选题库.json")

# 每关需要的目标数量
NEED = {"第一起案件": 10, "第二起案件": 15, "第三起案件": 40, "第四起案件": 45}

# 关卡参数（与 中文候选题库.py 保持一致）
PARAMS = {
    "第一起案件": {"chars": 3, "per_sec": 1.7, "sec": 10},
    "第二起案件": {"chars": 3, "per_sec": 1.7, "sec": 13},
    "第三起案件": {"chars": 3, "per_sec": 1.3, "sec": 18},
    "第四起案件": {"chars": 4, "per_sec": 2.0, "sec": 16},
}

ROW = re.compile(r"^\|\s*(\d+)\s*\|\s*([^\s|]+)\s*\|\s*(\d+)\s*\|\s*([^|]*?)\s*\|\s*$")
H3 = re.compile(r"^###\s+(.+?)\s*(?:（.*?）)?\s*$")


def parse(path):
    """解析 Markdown，返回 [(关卡名, [(名字, 笔画, 标记)])]"""
    stages = []
    cur = None
    stop = False
    with io.open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\n").rstrip("\r")
            # 「## 三、全局统计」之后是统计表，不是候选名单
            if line.startswith("## "):
                stop = ("全局统计" in line) or ("你的工作流" in line)
                cur = None
                continue
            if stop:
                continue
            m = H3.match(line)
            if m:
                cur = (m.group(1).strip(), [])
                stages.append(cur)
                continue
            m = ROW.match(line)
            if m and cur is not None:
                name, strokes, mark = m.group(2), int(m.group(3)), m.group(4)
                cur[1].append((name, strokes, mark))
    return stages


def is_checked(mark):
    """标记为 ☐ 视为未选，其余视为选中"""
    s = mark.strip()
    if s in ("", "☐", "-", "—", "x", "X"):
        return False
    return True


def main():
    args = sys.argv[1:]
    check_only = "--check" in args
    src = DEFAULT_SRC
    if "--src" in args:
        src = os.path.abspath(args[args.index("--src") + 1])
    if not os.path.exists(src):
        print("找不到文件：%s" % src)
        return 2

    stages = parse(src)
    if not stages:
        print("没有解析到任何表格行 —— 检查文件格式")
        return 2

    print("源文件：%s" % os.path.basename(src))
    print()
    out = {"stages": []}
    total_need = total_got = 0
    problems = []

    for name, rows in stages:
        picked = [(nm, st) for nm, st, mk in rows if is_checked(mk)]
        need = NEED.get(name, len(picked))
        total_need += need
        total_got += len(picked)
        p = PARAMS.get(name, {})
        status = "✅" if len(picked) == need else ("⚠️ 少 %d 个" % (need - len(picked)) if len(picked) < need else "⚠️ 多 %d 个" % (len(picked) - need))
        print("=== %s ===" % name)
        print("  勾选 %d / 需要 %d   %s" % (len(picked), need, status))
        if picked:
            for i in range(0, len(picked), 6):
                print("    " + "  ".join("%s(%d)" % (nm, st) for nm, st in picked[i:i + 6]))
        if len(picked) != need:
            problems.append("%s：勾选 %d 个，需要 %d 个" % (name, len(picked), need))
        out["stages"].append({
            "name": name,
            "chars": p.get("chars"),
            "per_sec": p.get("per_sec"),
            "sec": p.get("sec"),
            "n": need,
            "names": [nm for nm, _ in picked],
        })
        print()

    print("合计：勾选 %d / 需要 %d" % (total_got, total_need))
    if problems:
        print()
        print("待处理：")
        for x in problems:
            print("  - %s" % x)
    print()

    if check_only:
        return 0

    with io.open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print("✓ %s" % os.path.basename(OUT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
