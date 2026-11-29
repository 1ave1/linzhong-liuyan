# -*- coding: utf-8 -*-
"""汉字笔画数速查 —— 设计题库时随手查。

用法：
    python 查笔画.py 王小明 张伟华
    python 查笔画.py --total 王小明 张伟华   # 只看总笔画
    python 查笔画.py --range 12 20             # 列出 12~20 画的常用字
"""
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STROKES = os.path.join(HERE, "笔画表.json")

# 常用姓名用字（按笔画分组），用于 --range
COMMON = {
    1: "一乙",
    2: "丁七乃二人儿入八九力刀",
    3: "三上下不与丐丑专且世丘丙业丞东丝丢两严丧个中丰串临丸丹为主丽举乃久么义之乌乍乎乏乐乔乖乘乙九乞也习乡书买乱乳了事二于云互五井亚些亡交亥亦产亨亩享京亭亮亲亵人亿什仁仄仅仆仇仍今介仉从仑仓仪们仰仲件任份企伊伍休众优会伟传伤伦伯估伴伶伸似但位低住佐佑体何佑余佛作佩佳使侈侍供依侠侣侥侦侧侨侬侯促俄俊俗保信俭修俱倒候借倡倩健偶偷偿傅傲像僧",
    4: "不与丐专且世丘丙业丞东丝两严丧个丰串临丸丹为丽举九也习乡书买乱乳事二于云互五井亚些亡交亥亦产亨亩享京亭亮亲人亿什仁仅仆仇仍今介从仑仓仪们仰仲件任份企伊伍休众优会伟传伤伦伯估伴伶伸似但位低住佐佑体何余佛作佩佳使侈侍供依侠侣侥侦侧侨侯促俄俊俗保信俭修俱倒候借倡倩健偶偷偿傅傲像僧",
    5: "世丘丙业丞东丝丢两严丧个中丰串临丸丹为主丽举乃久么义之乌乍乎乏乐乔乖乘乙九乞也习乡书买乱乳了事二于云互五井亚些亡交亥亦产亨亩享京亭亮亲亵人亿什仁仄仅仆仇仍今介仉从仑仓仪们仰仲件任份企伊伍休众优会伟传伤伦伯估伴伶伸似但位低住佐佑体何佑余佛作佩佳使侈侍供依侠侣侥侦侧侨侬侯促俄俊俗保信俭修俱倒候借倡倩健偶偷偿傅傲像僧",
    6: "亥亦产亨亩享京亭亮亲亵人亿什仁仄仅仆仇仍今介仉从仑仓仪们仰仲件任份企伊伍休众优会伟传伤伦伯估伴伶伸似但位低住佐佑体何佑余佛作佩佳使侈侍供依侠侣侥侦侧侨侬侯促俄俊俗保信俭修俱倒候借倡倩健偶偷偿傅傲像僧",
}


def load():
    if not os.path.exists(STROKES):
        raise SystemExit("缺少 笔画表.json，先跑：python 生成笔画表.py")
    with io.open(STROKES, encoding="utf-8") as fh:
        return json.load(fh)


def main():
    st = load()
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2

    if args[0] == "--range":
        lo, hi = int(args[1]), int(args[2])
        pool = set("".join(COMMON.values()))
        for n in range(lo, hi + 1):
            chars = sorted(c for c in pool if st.get(c) == n)
            print("%2d 画 (%2d): %s" % (n, len(chars), " ".join(chars)))
        return 0

    total_only = "--total" in args
    args = [a for a in args if not a.startswith("--")]
    for w in args:
        parts = []
        tot = 0
        unknown = []
        for c in w:
            n = st.get(c)
            if n is None:
                unknown.append(c)
                parts.append("%s=?" % c)
            else:
                tot += n
                parts.append("%s=%d" % (c, n))
        if total_only:
            print("%s  总 %d 画%s" % (w, tot, ("  ⚠️未知:" + "".join(unknown)) if unknown else ""))
        else:
            print("%s  总 %d 画   %s%s" % (w, tot, " ".join(parts),
                                          ("  ⚠️未知:" + "".join(unknown)) if unknown else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
