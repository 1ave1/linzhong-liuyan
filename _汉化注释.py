# -*- coding: utf-8 -*-
"""一次性脚本：按 (行号, 原文片段) 精确定位替换，把代码注释里的日文汉化。

只替换注释里的日文，**不碰任何代码字符串**——匹配不到就报错，
避免误伤同行的代码（例如 KATAKANA 表里的假名必须保留）。
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(HERE, "index.html")

# (行号, 原片段, 新片段)
EDITS = [
    (1069, "// short strokes (dots of シ・ウ, dakuten) are blobs in print but tiny lines by hand: give them more weight",
          "// short strokes (dots of シ・ウ, dakuten) are blobs in print but tiny lines by hand: give them more weight"),
    (1158, "// Characters with widely separated strokes (い, 川, 小…) can fool a split by position alone.",
          "// 笔画间距很大的字（い、川、小…）只靠位置切分会被骗。"),
    (1190, '// two ways to cut the writing into characters: by position (the judge\'s own split) and "as the お題 would be',
          '// 把笔迹切成字符的两种方式：按位置切（判官自己的切法），以及"照着题面应该写成什么样"来切'),
    (1191, '// written" — the お題 gets whichever reads better (being lenient on purpose)',
          '// ——题面取其中读起来更顺的一种（有意从宽）'),
    (1335, "// 1) Is it the お題 name at all? (whole-name check, lenient: any reasonable resemblance passes)",
          "// 1) 到底是不是题面那个名字？（整名判断，从宽：相似即可通过）"),
    (1343, "// 3) the お題 name → the 解読率 is how legible it stayed on the floor",
          "// 3) 题面名字 → 解读率就是它在地板上保留得有多清楚"),
    (1360, "// AI decoding: a legible character is read as the お題 character if it matches, otherwise as what it looks like",
          "// AI 解读：能认出的字，若与题面相符就记作题面字，否则按它实际像的字记录"),
    (1508, "// quiz hint: first character shown, the rest hidden (タナカ → タ〇〇)",
          "// quiz 模式提示：只显示第一个字，其余打码（田中 → 田〇）"),
    (1510, "// mode 'answer': the お題 is printed (the fun is the gap) / 'quiz': only a hint (others try to decode it)",
          "// mode 'answer'：印出题面（趣味在于留白）/ 'quiz'：只给提示（让别人来解读）"),
    (1542, "// the お題 next to the ruler: the answer, or only a hint in quiz mode",
          "// 尺子旁边的题面：答案是它，quiz 模式下则只是提示"),
    (1834, "// 要望・バグ報告フォーム（共通のGoogleフォーム）。「対象のゲーム」に同じ名前の選択肢を追加すると選択済みで開く",
          "// 需求・Bug 报告表单（共用 Google 表单）。在「対象的ゲーム」里加上同名选项，就会带着选中状态打开"),
    (1840, "// アクセス解析（Googleアナリティクス4）。本番（github.io）でだけ計測し、画面には何も出さない",
          "// 访问统计（Google Analytics 4）。只在正式环境（github.io）统计，屏幕上不显示任何东西"),
    (1851, "// ゲーム内の出来事を記録する（失敗しても遊びには影響させない）",
          "// 记录游戏内发生的事（失败也不会影响游玩）"),
]


def main():
    with io.open(TARGET, encoding="utf-8") as fh:
        lines = fh.read().split("\n")

    applied = 0
    for lineno, old, new in EDITS:
        i = lineno - 1
        if i >= len(lines):
            print("✗ 第 %d 行不存在" % lineno)
            continue
        if old not in lines[i]:
            print("✗ 第 %d 行找不到片段：%s" % (lineno, old[:60]))
            continue
        if old == new:
            print("· 第 %d 行无需改（纯英文）" % lineno)
            continue
        lines[i] = lines[i].replace(old, new)
        applied += 1
        print("✓ 第 %d 行已汉化" % lineno)

    with io.open(TARGET, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))
    print("\n共改动 %d 行" % applied)
    return 0


if __name__ == "__main__":
    sys.exit(main())
