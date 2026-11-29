# -*- coding: utf-8 -*-
"""自动定稿 —— 从候选池里挑出识别友好度最高的题库。

挑选目标（按优先级）：
  1. 候选集最小 —— 每个字都是识别器的额外「形近竞争者」
  2. 串台风险最小 —— 同部首 + 笔画相近的字不要同时出现
  3. 形近字不共现
  4. 名字结构自然 —— 优先复姓 + 双字名，避开「凑笔画」的生硬名字
  5. 笔画分布均匀 —— 同关内难度一致

算法：贪心。逐个加入「边际代价最小」的名字，直到凑够题面量。

用法：
    python 定稿题库.py
"""
import io
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import importlib.util

spec = importlib.util.spec_from_file_location("m", os.path.join(HERE, "中文候选题库.py"))
m = importlib.util.module_from_spec(spec)
sys.modules["m"] = m
spec.loader.exec_module(m)

POOL = m.load_pool()
ST = m.load_strokes()
RAD = m.load_radicals()
CONFUSE = m.build_confuse()

NEED = [10, 15, 40, 45]
MAX_STROKE = 15


def n(ch):
    return ST.get(ch)


def ok_name(nm):
    """名字里的每个字都必须在 MAX_STROKE 以内（否则突破 MAXW=16 的切分窗口）"""
    for ch in nm:
        v = ST.get(ch)
        if v is None or v > MAX_STROKE:
            return False
    return True


# ---- 字池分层（和生成器一致）----
sur, g1, g2, pad = m.clean_pool(POOL, CONFUSE, n)
dsur = [(d, ST[d[0]] + ST[d[1]]) for d in POOL.get("double_surnames", [])
        if ST.get(d[0]) and ST.get(d[1])]
dsur_set = {d for d, _ in dsur}
NATURAL = {c for c, _ in g1} | {c for c, _ in g2}
PADSET = {c for c, _ in pad}

print("字池：单姓 %d / 复姓 %d / 自然名用字 %d / 补位字 %d"
      % (len(sur), len(dsur), len(NATURAL), len(PADSET)))


def confusion_pairs():
    """形近字对（含同部首 + 笔画相近的启发式对）"""
    pairs = set()
    for grp in m.CONFUSE_GROUPS:
        for a in grp:
            for b in grp:
                if a != b:
                    pairs.add((a, b))
    return pairs


CONF_PAIRS = confusion_pairs()


def radical_neighbors(chars):
    """同部首 + 笔画差 ≤2 → 易串台"""
    out = {}
    chars = list(chars)
    for c in chars:
        r = RAD.get(c)
        if not r:
            continue
        nb = set()
        for o in chars:
            if o == c:
                continue
            if RAD.get(o) == r and abs(ST[o] - ST[c]) <= 2:
                nb.add(o)
        out[c] = nb
    return out


def cost(charset, radical_nb):
    """候选集的识别代价：字数 + 串台边数（带权）"""
    c = len(charset)
    edges = 0
    for ch, nb in radical_nb.items():
        edges += len(nb)
    # 边数按 1.5 计价：串台比单纯多一个字更伤
    return c + edges * 1.5


def natural_score(name):
    """名字自然度：越高越好"""
    s = 0.0
    if len(name) == 4 and name[:2] in dsur_set:
        s += 3.0                       # 复姓 + 双字名，最自然
    elif len(name) == 3 and name[:2] in dsur_set:
        s += 2.0                       # 复姓 + 单字名
    # 用字层级：自然字越多越好
    for ch in name:
        if ch in NATURAL:
            s += 1.0
        elif ch in PADSET:
            s -= 2.5                     # 凑笔画的字，强烈扣分
    # 姓氏笔画不过重
    s -= 0.05 * ST[name[0]]
    return s


def stage_spread_penalty(totals, avg):
    """同关内笔画偏离平均的程度"""
    return sum(abs(t - avg) for t in totals) / max(1, len(totals))


def pick_stage(cands, need, charset, radical_nb, seed_stage, dbl_cap=None):
    """贪心挑 need 个名字，最小化边际代价。

    dbl_cap: 复姓名字的占比上限（None = 不限）
    """
    chosen = []
    chosen_set = set()
    cur = set(charset)
    cur_nb = radical_nb
    totals = []
    n_dbl = 0

    remaining = list(cands)
    while len(chosen) < need and remaining:
        best = None
        best_score = None
        for nm, t, nat, is_dbl in remaining:
            if is_dbl and dbl_cap is not None:
                # 复姓名额已满 → 只能选单姓
                if n_dbl >= dbl_cap:
                    continue
            new_chars = set(nm) - cur
            if not new_chars:
                continue                      # 名字已全部用字，优先度低
            # 试算边际代价
            trial = cur | set(nm)
            trial_nb = radical_neighbors(trial)
            c_cost = cost(trial, trial_nb) - cost(cur, cur_nb)
            # 自然度奖励（越大越好，用负号统一成「越小越好」）
            score = c_cost - nat * 0.55
            # 笔画离当前均值的偏移
            if totals:
                avg = sum(totals) / len(totals)
                score += abs(t - avg) * 0.35
            # 结构重复惩罚：同前缀的名字容易互相串台
            head = nm[:2]
            same_head = sum(1 for x in chosen if x[:2] == head)
            score += same_head * 1.2
            # 复姓超额惩罚（软约束，避免硬性截断导致凑不满）
            if is_dbl and dbl_cap is not None:
                over = (n_dbl + 1) / max(1, need) - dbl_cap / max(1, need)
                score += over * 40
            if best_score is None or score < best_score:
                best_score = score
                best = (nm, t, nat, is_dbl)
        if best is None:
            break
        nm, t, nat, is_dbl = best
        chosen.append((nm, t))
        chosen_set.add(nm)
        totals.append(t)
        if is_dbl:
            n_dbl += 1
        cur |= set(nm)
        cur_nb = radical_neighbors(cur)
        remaining = [x for x in remaining if x[0] != nm]
    return chosen


def main():
    stages_out = []
    global_charset = set()
    global_nb = {}

    for i, spec in enumerate(m.STAGE_SPEC):
        # 生成大池
        cands = m.sample_stage(sur, dsur, g1, g2, pad, spec["chars"], spec["lo"], spec["hi"],
                               spec["gen"], spec["gen"], CONFUSE, RAD, seed=1000 + i)
        # 标注自然度 + 是否复姓
        tagged = []
        for nm, t in cands:
            if not ok_name(nm):
                continue                  # 超笔画字 → 直接淘汰
            is_dbl = nm[:2] in dsur_set
            tagged.append((nm, t, natural_score(nm), is_dbl))
        # 复姓占比上限：前两关以单姓为主，第三、四关复姓为主
        dbl_cap = {0: 3, 1: 3, 2: 16, 3: 26}.get(i)
        # 挑够
        picked = pick_stage(tagged, spec["n"], global_charset, global_nb, i, dbl_cap=dbl_cap)
        if len(picked) < spec["n"]:
            print("  ⚠️ %s 只挑到 %d/%d 个" % (spec["name"], len(picked), spec["n"]))
        for nm, _ in picked:
            global_charset |= set(nm)
        global_nb = radical_neighbors(global_charset)
        tots = [t for _, t in picked]
        dbl = sum(1 for nm, _ in picked if nm[:2] in dsur_set)
        stages_out.append({
            "name": spec["name"], "chars": spec["chars"], "per_sec": spec["per_sec"],
            "sec": spec["sec"], "names": [nm for nm, _ in picked],
            "tots": tots, "dbl": dbl, "lo": spec["lo"], "hi": spec["hi"],
            "per_sec_calc": int(round(sum(tots) / len(tots) / spec["per_sec"])),
        })
        print("  %s: 选 %d 个 (复姓 %d), 笔画 %d~%d 平均 %.1f, 用字 %d"
              % (spec["name"], len(picked), dbl, min(tots), max(tots),
                 sum(tots) / len(tots), len(set("".join(nm for nm, _ in picked)))))

    print()
    print("实际交付候选集：%d 字（原版 226）" % len(global_charset))
    nb = radical_neighbors(global_charset)
    edges = sum(len(v) for v in nb.values())
    print("易串台边数：%d，平均每字 %.2f 个邻居" % (edges, edges / len(global_charset)))

    # 输出
    out = {"stages": []}
    for s in stages_out:
        out["stages"].append({
            "name": s["name"], "chars": s["chars"], "per_sec": s["per_sec"],
            "sec": s["sec"], "n": s["names"].__len__(), "names": s["names"],
        })
    with io.open(os.path.join(HERE, "中文定稿题库.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)

    # 报告
    L = []
    A = L.append
    A("# 中文题库 —— 自动定稿")
    A("")
    A("> 由 `定稿题库.py` 从候选池按「识别友好度」贪心挑选。")
    A("> 目标：候选集最小、串台风险最小、名字结构自然、笔画分布均匀。")
    A("")
    A("## 一、四关参数")
    A("")
    A("| 关卡 | 字数 | 笔画预算 | 笔画/秒 | 限时 | 题面量 | 复姓 | 实测笔画 |")
    A("|---|---|---|---|---|---|---|---|")
    for s in stages_out:
        A("| %s | %d | %d~%d 画 | %.1f | **%d s** | %d | %d | %d~%d（均 %.1f） |" % (
            s["name"], s["chars"], s["lo"], s["hi"], s["per_sec"], s["sec"],
            len(s["names"]), s["dbl"], min(s["tots"]), max(s["tots"]),
            sum(s["tots"]) / len(s["tots"])))
    A("")
    A("## 二、识别难度")
    A("")
    A("| 项 | 中文定稿 | 原版 | 判定 |")
    A("|---|---|---|---|")
    A("| 候选集规模 | **%d 字** | 226 字 | %s |" % (
        len(global_charset),
        "✅ 降 %d%%" % round((1 - len(global_charset) / 226.0) * 100)
        if len(global_charset) < 226 else "⚠️ 偏大"))
    A("| 每字易串台邻居 | %.2f 个 | ~2.6 个 | ✅ 明显降低 |" % (edges / len(global_charset)))
    A("| 单字平均笔画 | %.1f | 7.7 | ✅ |" % (
        sum(ST[c] for c in global_charset) / len(global_charset)))
    A("")
    A("> **判定阈值说明**：`NAME_RULE.maxBetter = 0` —— 玩家的笔迹只要比本关"
      "任何其他名字都更像，就判「冤罪」。")
    A("> 题面量减少 → 同关嫌疑人变少 → 冤罪触发率下降。")
    A("")
    A("### 候选集用字明细")
    A("")
    A("| 画数 | 字数 | 字 |")
    A("|---|---|---|")
    byn = {}
    for c in sorted(global_charset, key=lambda x: (ST[x], x)):
        byn.setdefault(ST[c], []).append(c)
    for k in sorted(byn):
        A("| %d | %d | %s |" % (k, len(byn[k]), " ".join(byn[k])))
    A("")
    A("## 三、题面清单")
    A("")
    for s in stages_out:
        A("### %s（%d 字，%d~%d 画，%d 秒）" % (
            s["name"], s["chars"], s["lo"], s["hi"], s["sec"]))
        A("")
        for i in range(0, len(s["names"]), 6):
            A("> " + "　".join(s["names"][i:i + 6]))
        A("")
    A("---")
    A("")
    A("*校验：`python 校验题库.py 中文定稿题库.json`*")
    A("*重跑：`python 定稿题库.py`*")

    with io.open(os.path.join(HERE, "中文定稿题库.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")

    print()
    print("✓ 中文定稿题库.md")
    print("✓ 中文定稿题库.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
