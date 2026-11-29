# -*- coding: utf-8 -*-
"""取消某个名字的勾选（把标记改回 ☐）。"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(HERE, "中文候选题库.md")
ROW = re.compile(r"^(\|\s*\d+\s*\|\s*)([^\s|]+)(\s*\|\s*\d+\s*\|\s*)([^|]*?)(\s*\|\s*)$")


def main():
    if len(sys.argv) < 2:
        print("用法：python 取消勾选.py 皇甫亦")
        return 2
    targets = set(sys.argv[1:])
    with io.open(TARGET, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    n = 0
    for i, line in enumerate(lines):
        m = ROW.match(line)
        if m and m.group(2).strip() in targets and m.group(4).strip() != "☐":
            lines[i] = m.group(1) + m.group(2) + m.group(3) + "☐" + m.group(5)
            n += 1
    with io.open(TARGET, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))
    print("取消勾选 %d 个: %s" % (n, " ".join(sorted(targets))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
