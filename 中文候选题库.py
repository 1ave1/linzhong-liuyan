# -*- coding: utf-8 -*-
"""生成中文候选题库 —— 按「笔画预算」从字池采样出各关候选名字。

设计依据（全部来自 候选集分析.md 对原版的实测）：
  * 原版四关的难度由「笔画/秒」决定，不是由限时决定
  * 单字笔画必须 <= MAXW-1 = 15（否则 splitAsName 切不出来）
  * 四关共用一个识别候选集，候选集必须落在 60~200 字

名字结构：姓 + 名用字位。
  * 3 字名：姓 + given_1 + given_2
  * 4 字名：姓 + given_1 + given_2 + given_2（第二位用字可复用，但整名不重复字）

多样性约束：
  * 同一名用字组合最多 2 个
  * 同部首字一关内最多 3 个（4 字关 4 个）
  * 形近字不共现（生成时已从字池剔除同组的后续字）

用法：
    python 中文候选题库.py
    python 中文候选题库.py --per-stage 40
"""
import io
import json
import os
import random
import re
import sys
import zipfile
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
POOL = os.path.join(HERE, "中文姓名池.json")
STROKES = os.path.join(HERE, "笔画表.json")
OUT_MD = os.path.join(HERE, "中文候选题库.md")
OUT_JS = os.path.join(HERE, "中文候选题库.json")

MAX_STROKE = 15
CAND_MIN, CAND_MAX = 60, 200

STAGE_SPEC = [
    {"name": "第一起案件", "chars": 3, "lo": 13, "hi": 18, "per_sec": 1.7, "sec": 10, "n": 10, "gen": 80},
    {"name": "第二起案件", "chars": 3, "lo": 17, "hi": 23, "per_sec": 1.7, "sec": 13, "n": 15, "gen": 80},
    {"name": "第三起案件", "chars": 3, "lo": 18, "hi": 24, "per_sec": 1.3, "sec": 18, "n": 40, "gen": 80},
    {"name": "第四起案件", "chars": 4, "lo": 22, "hi": 36, "per_sec": 2.0, "sec": 16, "n": 45, "gen": 80},
]

CONFUSE_GROUPS = [
    "己已巳", "日曰", "未末", "土士", "人入", "大太犬", "王玉主", "刀刁",
    "千干", "牛午", "天夭", "乌鸟", "木本术", "白自", "田由甲申", "免兔",
    "写与", "冰水", "火灰", "文又", "力刀",
]


def load_pool():
    with io.open(POOL, encoding="utf-8") as fh:
        return json.load(fh)


def load_strokes():
    if not os.path.exists(STROKES):
        raise SystemExit("缺少 笔画表.json，先跑：python 生成笔画表.py")
    with io.open(STROKES, encoding="utf-8") as fh:
        return json.load(fh)


def load_radicals():
    out = {}
    p = os.path.join(HERE, "_cache", "Unihan.zip")
    if not os.path.exists(p):
        return out
    with zipfile.ZipFile(p) as z:
        with z.open("Unihan_IRGSources.txt") as fh:
            for raw in io.TextIOWrapper(fh, encoding="utf-8"):
                if "\tkRSUnicode\t" in raw:
                    p2 = raw.rstrip("\n").split("\t")
                    try:
                        cp = int(p2[0][2:], 16)
                        m = re.match(r"\s*(\d+)", p2[2])
                    except (ValueError, IndexError):
                        continue
                    if m and 0x4E00 <= cp <= 0x9FFF:
                        out[chr(cp)] = int(m.group(1))
    return out


def build_confuse():
    m = {}
    for grp in CONFUSE_GROUPS:
        for c in grp:
            m.setdefault(c, set()).update(x for x in grp if x != c)
    return m


def clean_pool(pool, confuse, n):
    """去重 + 剔除形近字（同组只留第一个）"""

    def one(seq):
        out, s = [], set()
        for c in seq:
            if c in s:
                continue
            if c in confuse:
                grp = next(g for g in CONFUSE_GROUPS if c in g)
                if grp[0] != c:
                    continue
            v = n(c)
            if not v or v > MAX_STROKE:
                continue
            s.add(c)
            out.append((c, v))
        return out

    return (one(pool["surnames"]), one(pool["given_1"]),
            one(pool["given_2"]), one(pool["given_pad"]))


def sample_stage(sur, dsur, g1, g2, pad, chars, lo, hi, want, per_stage,
                 confuse, uni_rad, seed):
    """采样一关的名字。

    结构：
      * 3 字名：姓 + given_1 + given_2
      * 4 字名：两种结构并行
          - 复姓 + given_1 + given_2     （2+2，经典中文 4 字名）
          - 单姓 + given_1 + given_2 + 补位  （1+3）
        两种结构混用，能显著提升同关名字的「结构多样性」，
        降低「认错人 / 冤罪」判定的误伤。
    """
    rnd = random.Random(seed)
    sur_by = sorted(sur, key=lambda x: x[1])
    gnums = sorted({v for _, v in g1} | {v for _, v in g2} | {v for _, v in pad})

    # 1) 每个姓氏枚举候选名
    #    4 字关：中文 4 字名以「复姓 + 双字名」为主流结构。
    #    单姓 4 字名（姓+3字）在中国极少见，因此这里给单姓较低配额，
    #    主力放在复姓路径 —— 名字更自然，且与单姓名结构不同，
    #    天然降低「认错人 / 冤罪」判定的误伤。
    buckets = []
    sur_limit = sur_by if chars <= 3 else sur_by[:len(sur_by) // 2]
    for s, sn in sur_limit:
        res = []
        seen = set()

        def rec(pos, acc, acc_s, dbl=False):
            if len(res) >= 1200:
                return
            if pos == chars:
                if lo <= acc <= hi and acc_s not in seen:
                    seen.add(acc_s)
                    res.append((acc_s, acc))
                return
            remain = chars - pos - 1
            rmin = min(gnums) * remain
            rmax = max(gnums) * remain
            if pos == 1:
                cands = g1
            else:
                # 4 字关名用字位：优先自然字（g1/g2），pad 只在末位兜底
                cands = g2 if pos == chars - 1 else g1 + g2
                if pos == chars - 1:
                    cands = cands + pad
            order = list(cands)
            rnd.shuffle(order)
            for c, cn in order:
                if c in acc_s:
                    continue
                if any(c in confuse.get(x, ()) for x in acc_s):
                    continue
                na = acc + cn
                if na + rmin > hi or na + rmax < lo:
                    continue
                rec(pos + 1, na, acc_s + c, dbl)

        rec(1, sn, s)
        if res:
            buckets.append((res, "single"))

    # 1b) 复姓 + 双字名（4 字关）／复姓 + 单字名（3 字关）
    #     「欧阳修」「司马光」这类 3 字名同样是中文经典结构，
    #     复姓占掉大部分笔画预算 → 名用字可以更轻，名字更自然。
    if dsur:
        if chars == 4:
            for d, dn in dsur:
                res = []
                seen = set()

                def rec2(acc, acc_s):
                    if len(res) >= 600:
                        return
                    if len(acc_s) == 4:
                        if lo <= acc <= hi and acc_s not in seen:
                            seen.add(acc_s)
                            res.append((acc_s, acc))
                        return
                    remain = 3 - len(acc_s)
                    rmin = min(gnums) * remain
                    rmax = max(gnums) * remain
                    cands = g1 if len(acc_s) == 2 else g2
                    order = list(cands)
                    rnd.shuffle(order)
                    for c, cn in order:
                        if c in acc_s:
                            continue
                        if any(c in confuse.get(x, ()) for x in acc_s):
                            continue
                        na = acc + cn
                        if na + rmin > hi or na + rmax < lo:
                            continue
                        rec2(na, acc_s + c)

                rec2(dn, d)
                if res:
                    buckets.append((res, "double"))
        else:  # chars == 3：复姓 + 单字名
            for d, dn in dsur:
                res = []
                seen = set()
                for c, cn in g1 + g2:
                    if c in d:
                        continue
                    if any(c in confuse.get(x, ()) for x in d):
                        continue
                    t = dn + cn
                    if lo <= t <= hi and (d + c) not in seen:
                        seen.add(d + c)
                        res.append((d + c, t))
                if res:
                    buckets.append((res, "double"))

    rnd.shuffle(buckets)

    # 2) 按姓氏轮流取样，每轮为每个姓氏换一个「名用字组合」
    #    桶内结果已按 DFS 顺序排列，前几个往往共享前缀 → 需要跨桶轮转
    rad_cap = 3 if chars <= 3 else 4
    out, us = [], set()
    per_tail, per_rad, per_head = Counter(), Counter(), Counter()
    per_sur = Counter()

    def try_add(nm, t, strict=True):
        tail = nm[1:]                    # 全部名用字位
        if per_tail[tail] >= 2:
            return False
        head = nm[:2]                    # 姓 + 首位名用字
        if per_head[head] >= 3:
            return False
        if strict:
            rs = [uni_rad.get(c) for c in nm]
            if any(r and per_rad[r] >= rad_cap for r in rs):
                return False
        us.add(nm)
        out.append((nm, t))
        per_tail[tail] += 1
        per_head[head] += 1
        per_sur[nm[0]] += 1
        for r in [uni_rad.get(c) for c in nm]:
            if r:
                per_rad[r] += 1
        return True

    # 每个姓氏最多取 max_per_sur 个（保证姓氏分散）
    max_per_sur = max(2, -(-per_stage // max(1, len(buckets))))
    # 用「桶内随机起点」避免前缀雷同
    order = list(range(len(buckets)))
    for b, _ in buckets:
        rnd.shuffle(b)
    rnd.shuffle(order)

    # 4 字关：复姓桶优先，单姓桶配额减半（复姓名字更自然、更多样）
    double_buckets = [i for i, (b, k) in enumerate(buckets) if k == "double"]
    single_buckets = [i for i, (b, k) in enumerate(buckets) if k == "single"]
    # 目标：4 字关复姓占 ~75%（中文 4 字名主流结构）；3 字关复姓占 ~45%
    if double_buckets:
        ratio = 0.75 if chars == 4 else 0.45
        want_double = int(per_stage * ratio)
    else:
        want_double = 0

    def sweep(idxs, limit, strict=True):
        """在给定桶集合上扫若干轮，收集到 limit 个为止"""
        got = 0
        for rnd_i in range(40):
            progressed = False
            for bi in idxs:
                b = buckets[bi][0]
                if rnd_i >= len(b):
                    continue
                nm, t = b[rnd_i]
                progressed = True
                if nm in us:
                    continue
                if per_sur[nm[0]] >= max_per_sur:
                    continue
                if try_add(nm, t, strict=strict):
                    got += 1
                    if got >= limit:
                        return got
            if not progressed:
                break
        return got

    # 先收复姓
    if double_buckets:
        sweep(double_buckets, want_double, strict=True)
    # 再收单姓
    if single_buckets:
        sweep(single_buckets, per_stage - len(out), strict=True)
    # 还不够就两边都放宽
    if len(out) < per_stage:
        sweep(double_buckets + single_buckets, per_stage - len(out), strict=False)
    # 补足（放宽部首与姓氏约束，但仍限制同一名用字组合）
    if len(out) < per_stage:
        for b, _ in buckets:
            for nm, t in b:
                if len(out) >= per_stage * 1.5:
                    break
                if nm in us:
                    continue
                try_add(nm, t, strict=False)
            if len(out) >= per_stage * 1.5:
                break

    rnd.shuffle(out)
    out.sort(key=lambda x: (x[1], x[0]))
    return out[:per_stage]


def main():
    per_stage = 80
    if "--per-stage" in sys.argv:
        per_stage = int(sys.argv[sys.argv.index("--per-stage") + 1])

    pool = load_pool()
    st = load_strokes()
    uni_rad = load_radicals()
    confuse = build_confuse()

    def n(ch):
        return st.get(ch)

    sur, g1, g2, pad = clean_pool(pool, confuse, n)
    dsur = []
    for d in pool.get("double_surnames", []):
        a, b = st.get(d[0]), st.get(d[1])
        if a and b and a + b <= 20:
            dsur.append((d, a + b))
    print("字池：姓氏 %d / 复姓 %d / 名位1 %d / 名位2 %d / 补位 %d（均 ≤%d 画）"
          % (len(sur), len(dsur), len(g1), len(g2), len(pad), MAX_STROKE))

    stages = []
    all_cand = set()
    dsur_set = {d for d, _ in dsur}
    real_cand = set()          # 按「实际交付量」算的候选集（这才是真正生效的）
    for i, spec in enumerate(STAGE_SPEC):
        names = sample_stage(sur, dsur, g1, g2, pad, spec["chars"], spec["lo"], spec["hi"],
                             spec["gen"], per_stage, confuse, uni_rad, seed=1000 + i)
        cand = set()
        for nm, _ in names:
            cand.update(nm)
        all_cand |= cand
        # 按实际交付量（前 n 个）算候选集 —— 这才是真正生效的规模
        for nm, _ in names[:spec["n"]]:
            real_cand.update(nm)
        tots = [t for _, t in names]
        dbl_n = sum(1 for nm, _ in names if len(nm) == 4 and nm[:2] in dsur_set)
        stages.append({
            "name": spec["name"], "chars": spec["chars"], "lo": spec["lo"], "hi": spec["hi"],
            "per_sec": spec["per_sec"], "sec": spec["sec"], "want": spec["n"],
            "names": names, "cand": sorted(cand),
            "tot_min": min(tots), "tot_max": max(tots),
            "avg": sum(tots) / len(tots),
            "calc_sec": int(round(sum(tots) / len(tots) / spec["per_sec"])),
            "sur": sorted(set(nm[0] for nm, _ in names)),
            "dbl": dbl_n,
        })
        print("  %s: %d字 %d~%d画 -> %d 个候选, 姓氏 %d 个%s, 候选集 %d 字, 反推限时 %ds"
              % (spec["name"], spec["chars"], spec["lo"], spec["hi"], len(names),
                 len(stages[-1]["sur"]),
                 (", 复姓 %d 个" % dbl_n) if dbl_n else "",
                 len(cand), stages[-1]["calc_sec"]))

    # ---------- 报告 ----------
    L = []
    A = L.append
    A("# 中文候选题库 —— 待筛选")
    A("")
    A("> 由 `中文候选题库.py` 从 `中文姓名池.json` 按笔画预算采样生成。")
    A("> 每关 %d 个候选，**你直接勾选**（在名字后写 `✓`），或告诉我保留哪些。" % per_stage)
    A("> 名字按总笔画升序排列，方便按难度挑。")
    A("")
    A("## 一、四关参数")
    A("")
    A("| 关卡 | 字数 | 笔画预算 | 笔画/秒 | 限时 | 需选 | 候选 | 姓氏覆盖 |")
    A("|---|---|---|---|---|---|---|---|")
    for s in stages:
        A("| %s | %d | %d~%d 画 | %.1f | **%d s** | %d | %d | %d 个 |" % (
            s["name"], s["chars"], s["lo"], s["hi"], s["per_sec"], s["sec"], s["want"],
            len(s["names"]), len(s["sur"])))
    A("")
    A("> **限时是反推出来的**：`限时 ≈ 平均总笔画 ÷ 笔画/秒`，与原版四关同一套模型。")
    A("")
    A("## 二、候选名单")
    A("")
    for s in stages:
        A("### %s（%d 字，%d~%d 画，%d 秒）" % (
            s["name"], s["chars"], s["lo"], s["hi"], s["sec"]))
        A("")
        A("平均笔画 %.1f（模型反推限时 %d 秒）；用字 %d 个；姓氏 %d 个。" % (
            s["avg"], s["calc_sec"], len(s["cand"]), len(s["sur"])))
        A("")
        A("| # | 名字 | 总笔画 | 选用 |")
        A("|---|---|---|---|")
        for i, (nm, t) in enumerate(s["names"], 1):
            A("| %d | %s | %d | ☐ |" % (i, nm, t))
        A("")
    A("---")
    A("")
    A("## 三、全局统计")
    A("")
    A("| 项 | 值 | 判定 |")
    A("|---|---|---|")
    A("| **实际交付候选集**（各关选够数后的并集） | **%d 字** | %s |" % (
        len(real_cand), "✅ 在甜区 %d~%d 内" % (CAND_MIN, CAND_MAX)
        if CAND_MIN <= len(real_cand) <= CAND_MAX
        else "⚠️ 偏离甜区 %d~%d" % (CAND_MIN, CAND_MAX)))
    A("| 全部候选并集（选满 %d/关） | %d 字 | 参考值 |" % (per_stage, len(all_cand)))
    A("| 单字最大笔画 | %d | ✅（上限 %d） |" % (max(st[c] for c in all_cand), MAX_STROKE))
    A("| 单字平均笔画 | %.1f | ✅（原版汉字集 7.7） |" % (
        sum(st[c] for c in all_cand) / len(all_cand)))
    A("")
    A("> ⚠️ **「实际交付候选集」才是真正生效的规模** —— 识别器只会看到你最终选定的名字用字。")
    A("> 全部候选并集只是你手里的草稿池，可以很大。")
    A("")
    A("### 实际交付候选集用字明细")
    A("")
    byn = OrderedDict()
    for c in sorted(real_cand, key=lambda x: (st[x], x)):
        byn.setdefault(st[c], []).append(c)
    A("| 画数 | 字数 | 字 |")
    A("|---|---|---|")
    for k in sorted(byn):
        A("| %d | %d | %s |" % (k, len(byn[k]), " ".join(byn[k])))
    A("")
    A("### 部首分布")
    A("")
    rads = Counter(uni_rad.get(c) for c in real_cand if uni_rad.get(c))
    A("| 部首号 | 字数 | 字 |")
    A("|---|---|---|")
    for r, cnt in rads.most_common(10):
        chars = sorted(c for c in real_cand if uni_rad.get(c) == r)
        A("| %s | %d | %s |" % (r, cnt, " ".join(chars)))
    A("")
    A("---")
    A("")
    A("## 四、你的工作流")
    A("")
    A("1. 在四张表里勾选，或直接说「保留哪些」")
    A("2. 每关留够数：%s" % " / ".join("%s %d 个" % (s["name"], s["want"]) for s in stages))
    A("3. 交稿后我跑 `python 校验题库.py <你的文件>.json`")
    A("")
    A("> 不想自己挑也行 —— 说一声，我按「识别友好度」自动定稿。")
    A("")
    A("---")
    A("*重跑刷新：`python 中文候选题库.py`*")

    with io.open(OUT_MD, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")

    out = {"stages": []}
    for s in stages:
        out["stages"].append({
            "name": s["name"], "chars": s["chars"], "per_sec": s["per_sec"], "sec": s["sec"],
            "names": [nm for nm, _ in s["names"]],
        })
    with io.open(OUT_JS, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)

    print()
    print("✓ %s" % os.path.basename(OUT_MD))
    print("✓ %s" % os.path.basename(OUT_JS))
    print("  候选集并集 %d 字" % len(all_cand))
    return 0


if __name__ == "__main__":
    sys.exit(main())
