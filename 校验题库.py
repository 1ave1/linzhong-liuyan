# -*- coding: utf-8 -*-
"""中文题库校验器 —— 验证设计者提交的题库是否满足原版机制的要求。

校验依据全部来自 `候选集分析.md` 对原版 index.html 的实测，
以及 index.html 里识别管线的硬约束。

用法：
    python 校验题库.py 题库.json
    python 校验题库.py 题库.json --verbose
"""
import io
import json
import os
import re
import sys
import zipfile
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "_cache", "Unihan.zip")

# ---- 原版硬约束（来自 index.html）----
MAXW = 16          # splitAsName 里单个字符允许的最大笔画数窗口
MAX_STROKE = MAXW - 1   # 单字笔画上限 = 15（留 1 画余量给误加的点）
CAND_MIN, CAND_MAX = 60, 200   # 实测识别率甜区（方案C工作量评估.md §2.3）

# ---- 原版四关的实测参数（候选集分析.md）----
# 原版: 字数 / 笔画预算 / 笔画每秒 / 限时 / 题面数量
ORIGINAL = [
    {"chars": 3, "lo": 6,  "hi": 11, "per_sec": 1.58, "sec": 5,  "n": 10},
    {"chars": 4, "lo": 7,  "hi": 12, "per_sec": 1.67, "sec": 6,  "n": 10},
    {"chars": 3, "lo": 7,  "hi": 13, "per_sec": 1.20, "sec": 9,  "n": 58},
    {"chars": 4, "lo": 24, "hi": 32, "per_sec": 1.88, "sec": 15, "n": 60},
]

# ---- 中文版实际交付量（用户确认：10/15/40/45）----
# 原版 10/10/58/60 → 中文版减到 10/15/40/45，
# 目的是把识别候选集从原版 226 字压到 ~140 字，降低识别难度与冤罪触发率。
CN_DELIVERY = [10, 15, 40, 45]


# ------------------------------------------------------------------ Unihan

class Unihan(object):
    def __init__(self, zip_path):
        self.strokes = {}
        self.radicals = {}
        with zipfile.ZipFile(zip_path) as z:
            with z.open("Unihan_IRGSources.txt") as fh:
                for raw in io.TextIOWrapper(fh, encoding="utf-8"):
                    if "\tkTotalStrokes\t" in raw:
                        p = raw.rstrip("\n").split("\t")
                        if len(p) < 3:
                            continue
                        try:
                            cp = int(p[0][2:], 16)
                            n = int(p[2])
                        except ValueError:
                            continue
                        if 0x4E00 <= cp <= 0x9FFF or 0x3400 <= cp <= 0x4DBF:
                            self.strokes[chr(cp)] = n
                    elif "\tkRSUnicode\t" in raw:
                        # 值形如 "96.-1" / "201.0 201'.0" / "5.0"，取康熙部首编号
                        p = raw.rstrip("\n").split("\t")
                        if len(p) < 3:
                            continue
                        try:
                            cp = int(p[0][2:], 16)
                        except ValueError:
                            continue
                        m = re.match(r"\s*(\d+)", p[2])
                        if not m:
                            continue
                        if 0x4E00 <= cp <= 0x9FFF:
                            self.radicals[chr(cp)] = int(m.group(1))

    def st(self, ch):
        return self.strokes.get(ch)

    def rad(self, ch):
        return self.radicals.get(ch)


# ------------------------------------------------------------------ 校验

class Report(object):
    def __init__(self):
        self.items = []

    def add(self, level, stage, msg):
        self.items.append((level, stage, msg))

    def ok(self, stage, msg):
        self.add("OK", stage, msg)

    def warn(self, stage, msg):
        self.add("警告", stage, msg)

    def err(self, stage, msg):
        self.add("错误", stage, msg)

    @property
    def n_err(self):
        return sum(1 for lv, _, _ in self.items if lv == "错误")

    @property
    def n_warn(self):
        return sum(1 for lv, _, _ in self.items if lv == "警告")


# 形近字等价类（中文特有的、成系统的形近结构）
# 这些字在方向特征空间里极难区分，必须靠等价类容错
CONFUSE = [
    ("己已巳", "开口方向差一横"),
    ("日曰", "字形宽窄"),
    ("未末", "横画长短"),
    ("土士", "上下横比例"),
    ("人入", "起笔方向"),
    ("大太犬", "点多一捺"),
    ("王玉主", "点多一横/一点"),
    ("刀刁", "钩的位置"),
    ("千干", "撇的位置"),
    ("牛午", "出头与否"),
    ("天夭", "撇的位置"),
    ("乌鸟", "点与横"),
    ("木本术", "横与点的增减"),
    ("白自", "内的横"),
    ("田由甲申", "出头"),
    ("免兔", "点"),
    ("写与", "与的点"),
    ("冰水", "点的位置"),
    ("沐林", "偏旁"),
    ("江汀", "偏旁"),
    ("住往", "偏旁"),
    ("什仁", "偏旁"),
]


def check_stage(rep, uni, stg, spec, verbose=False):
    """校验单关。spec = {'names': [...], 'per_sec': float}"""
    name = spec.get("name", "?")
    names = spec.get("names", [])
    if not names:
        rep.err(name, "题库为空")
        return set()
    chars = spec.get("chars")
    per_sec = spec.get("per_sec")

    # 1) 字数
    lens = Counter(len(n) for n in names)
    if chars and set(lens) != {chars}:
        rep.err(name, "字数不一致：期望 %d 字，实测 %s" % (chars, dict(lens)))
    else:
        rep.ok(name, "字数统一为 %d 字" % (chars if chars else lens.most_common(1)[0][0]))

    # 2) 笔画数
    unknown = []
    bad_len = []
    totals = []
    for nm in names:
        tot = 0
        ok = True
        for c in nm:
            n = uni.st(c)
            if n is None:
                unknown.append(c)
                ok = False
            else:
                if n > MAX_STROKE:
                    bad_len.append((c, n))
                tot += n
        if ok:
            totals.append((nm, tot))

    if unknown:
        rep.err(name, "有字不在 Unihan 里（笔画数未知）：%s" % " ".join(sorted(set(unknown))))
    if bad_len:
        cnt = Counter("%s(%d画)" % (c, n) for c, n in bad_len)
        rep.err(name, "有 %d 个字超过 %d 画上限（会突破 MAXW=%d 切分窗口）：%s"
                % (len(bad_len), MAX_STROKE, MAXW, " ".join(sorted(cnt))[:200]))

    if totals:
        ts = [t for _, t in totals]
        lo, hi = min(ts), max(ts)
        rep.ok(name, "名字总笔画 %d~%d（平均 %.1f）" % (lo, hi, sum(ts) / len(ts)))

        # 3) 笔画预算是否与原版同关卡对齐
        # 允许按 per_sec 反推的弹性：中文版笔画可以更重，但限时同步放大
        if per_sec:
            need = (sum(ts) / len(ts)) / per_sec
            if spec.get("sec"):
                actual = spec["sec"]
                diff = need - actual
                if abs(diff) > 1.5:
                    rep.warn(name, "限时 %d 秒 与「总笔画 %.1f ÷ 笔画/秒 %.2f = %.1f 秒」不符"
                             % (actual, sum(ts) / len(ts), per_sec, need))
                else:
                    rep.ok(name, "限时 %d 秒 与笔画/秒 %.2f 一致（理论 %.1f 秒）"
                           % (actual, per_sec, need))
            else:
                rep.warn(name, "未指定 sec；按笔画/秒 %.2f 反推建议 %d 秒"
                         % (per_sec, int(round(need))))

        # 4) 笔画预算内部一致性：同一关内不应该有两个极端
        if lo > 0 and hi / lo > 2.2:
            rep.warn(name, "笔画跨度偏大（%d~%d，比例 %.1f），关卡内难度会不均匀"
                     % (lo, hi, hi / lo))
    else:
        rep.err(name, "所有名字的笔画数都算不出来")
        return set()

    # 5) 重名检查
    dup = [k for k, v in Counter(names).items() if v > 1]
    if dup:
        rep.err(name, "有重复名字：%s" % " ".join(dup[:10]))

    # 6) 形近字：同一关里不能出现互为形近的两个字
    cand = set("".join(names))
    for group, why in CONFUSE:
        hits = [c for c in group if c in cand]
        if len(hits) >= 2:
            rep.warn(name, "形近字成组出现：%s（%s）—— 这几个字方向场几乎一样，"
                            "识别会互相串台" % ("".join(hits), why))

    # 7) 单偏旁冗余：同一个偏旁的字超过 3 个
    rads = Counter(uni.rad(c) for c in cand if uni.rad(c))
    heavy = [(r, n) for r, n in rads.items() if n >= 4]
    if heavy:
        rep.warn(name, "同部首字过多（%s），这些字只差偏旁，识别区分度会下降"
                 % "、".join("部首%d: %d个" % (r, n) for r, n in heavy[:5]))

    return set("".join(names))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    verbose = "--verbose" in sys.argv
    if not args:
        print(__doc__)
        return 2
    path = args[0]
    if not os.path.exists(path):
        print("找不到题库文件：%s" % path)
        return 2
    with io.open(path, encoding="utf-8") as fh:
        data = json.load(fh)

    uni = Unihan(CACHE)
    rep = Report()

    stages = data.get("stages") or []
    if not stages:
        print("题库 JSON 需要包含 stages 数组")
        return 2

    all_cand = set()
    real_cand = set()          # 按「实际交付量」（每关前 n 个）算的候选集
    print("=" * 72)
    print("逐关校验")
    print("=" * 72)
    for i, stg in enumerate(stages):
        nm = stg.get("name", "第%d关" % (i + 1))
        # 缺省时用原版参数作为模板
        spec = dict(stg)
        spec.setdefault("name", nm)
        if "chars" not in spec and i < len(ORIGINAL):
            spec["chars"] = ORIGINAL[i]["chars"]
        if "per_sec" not in spec and i < len(ORIGINAL):
            spec["per_sec"] = ORIGINAL[i]["per_sec"]
        print("--- %s ---" % nm)
        cand = check_stage(rep, uni, spec, spec, verbose)
        all_cand |= cand
        # 实际交付量：中文版目标题面量（10/15/40/45），缺省用原版量
        need = spec.get("n") or (CN_DELIVERY[i] if i < len(CN_DELIVERY)
                                 else (ORIGINAL[i]["n"] if i < len(ORIGINAL) else len(spec["names"])))
        for nmx in spec["names"][:need]:
            real_cand.update(nmx)
        print()

    print("=" * 72)
    print("全局校验")
    print("=" * 72)
    print("实际交付候选集（各关选够原版题面量后的用字并集）：%d 字" % len(real_cand))
    print("全部候选并集（选满所有候选）：%d 字" % len(all_cand))
    print()
    if CAND_MIN <= len(real_cand) <= CAND_MAX:
        rep.ok("全局", "实际交付候选集 %d 字，落在实测甜区 %d~%d 内" % (len(real_cand), CAND_MIN, CAND_MAX))
    elif len(real_cand) < CAND_MIN:
        rep.warn("全局", "实际交付候选集只有 %d 字（< %d）。识别更容易，但「嫌疑人比形」干扰会变少"
                         % (len(real_cand), CAND_MIN))
    else:
        rep.err("全局", "实际交付候选集 %d 字，超过实测甜区上限 %d（识别率会明显下降）"
                % (len(real_cand), CAND_MAX))
    if len(all_cand) > CAND_MAX:
        rep.warn("全局", "全部候选并集 %d 字 > %d。若你交付全部候选会超限，请从中挑选"
                         % (len(all_cand), CAND_MAX))
    print("候选集：%s" % " ".join(sorted(real_cand)))

    # 候选集里有没有超高笔画字
    over = [(c, uni.st(c)) for c in real_cand if uni.st(c) and uni.st(c) > MAX_STROKE]
    if over:
        rep.err("全局", "实际交付候选集含超笔画字：%s" % " ".join("%s(%d)" % x for x in over))

    print()
    print("=" * 72)
    print("结果")
    print("=" * 72)
    for lv, stg, msg in rep.items:
        mark = {"OK": "[OK]  ", "警告": "[警告]", "错误": "[错误]"}[lv]
        print("%s %-14s %s" % (mark, stg, msg))
    print()
    print("错误 %d 项，警告 %d 项" % (rep.n_err, rep.n_warn))
    return 1 if rep.n_err else 0


if __name__ == "__main__":
    sys.exit(main())
