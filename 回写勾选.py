# -*- coding: utf-8 -*-
"""把已确认的名字写回 中文候选题库.md 的「选用」列（标成 1）。

用法：
    python 回写勾选.py "第一起案件=东方冉 任乐光" "第二起案件=西门涛 卢敏月"
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(HERE, "中文候选题库.md")

ROW = re.compile(r"^(\|\s*\d+\s*\|\s*)([^\s|]+)(\s*\|\s*\d+\s*\|\s*)([^|]*?)(\s*\|\s*)$")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    picks = {}
    for arg in sys.argv[1:]:
        stage, _, names = arg.partition("=")
        picks[stage.strip()] = [x for x in names.split() if x]

    with io.open(TARGET, encoding="utf-8") as fh:
        lines = fh.read().split("\n")

    cur = None
    done = {k: 0 for k in picks}
    for i, line in enumerate(lines):
        m = re.match(r"^###\s+(.+?)\s*(?:（.*?）)?\s*$", line)
        if m:
            cur = m.group(1).strip()
            continue
        if cur not in picks:
            continue
        m = ROW.match(line)
        if not m:
            continue
        name = m.group(2).strip()
        if name in picks[cur]:
            lines[i] = m.group(1) + m.group(2) + m.group(3) + "1" + m.group(5)
            done[cur] += 1

    with io.open(TARGET, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))

    for k, v in picks.items():
        print("%s: 标了 %d / %d 个" % (k, done[k], len(v)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
