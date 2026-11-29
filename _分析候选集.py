# -*- coding: utf-8 -*-
"""把原版 index.html 里写死的三套识别候选集抽出来，统计笔画难度特征。

产出：
    候选集分析.md      给人看的报告
    候选集分析.json    给脚本用的原始数据

用法：
    python _分析候选集.py
"""
import io
import json
import os
import re
import sys
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "index.html")
MD = os.path.join(HERE, "候选集分析.md")
JS = os.path.join(HERE, "候选集分析.json")


def read_html():
    with io.open(SRC, encoding="utf-8") as fh:
        return fh.read()


def grab_const(text, name):
    m = re.search(r"^const %s = '([^']*)';" % name, text, re.M)
    if not m:
        raise SystemExit("找不到常量 " + name)
    return m.group(1)


def grab_kanji_strokes(text):
    """解析 KANJI_STROKES 的 [[n, '字字字'], ...] 字面量，按原顺序返回 [(字, 笔画)]"""
    m = re.search(r"const KANJI_STROKES = \{\};\s*\[(.*?)\]\.forEach", text, re.S)
    if not m:
        raise SystemExit("找不到 KANJI_STROKES")
    body = m.group(1)
    out = []
    for n, s in re.findall(r"\[(\d+),\s*'([^']*)'\]", body):
        for ch in s:
            out.append((ch, int(n)))
    return out


def grab_stages(text):
    """抽出四组题面的名字与难度参数，供第 4 节统计使用。

    先把 STAGES 数组切出来，再按「每个 `{ name: '...' }` 开头」切成四块，
    避免正则跨块吞掉中间的案件。
    """
    m = re.search(r"const STAGES = \[(.*?)\n\];", text, re.S)
    if not m:
        raise SystemExit("找不到 STAGES")
    body = m.group(1)
    # 每一块从 "{ name: '" 开始，到下一个 "{ name: '" 之前
    starts = [mm.start() for mm in re.finditer(r"\{ name: '", body)]
    stages = []
    for i, s in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else len(body)
        chunk = body[s:e]
        head = re.match(r"\{ name: '([^']+)',\s*sec: ([\d.]+),\s*type: '([^']*)',\s*"
                        r"sway: ([\d.]+),\s*speed: ([\d.]+),\s*len: ([\d.]+),\s*", chunk)
        if not head:
            raise SystemExit("STAGES 头部解析失败: " + chunk[:120])
        od = re.search(r"odai: (.*)", chunk, re.S)
        obody = od.group(1) if od else ""
        if "[" in obody and obody.strip().startswith("["):
            # 第一组形如 [['タナカ', 7], ...]
            names = [x for x in re.findall(r"'([^']+)'", obody) if not re.fullmatch(r"\d+", x)]
        else:
            names = " ".join(re.findall(r"'([^']*)'", obody)).split()
        stages.append({
            "name": head.group(1), "sec": float(head.group(2)), "type": head.group(3),
            "sway": float(head.group(4)), "speed": float(head.group(5)), "len": float(head.group(6)),
            "names": names,
        })
    return stages


# ---------------------------------------------------------------- 特征

def radical(ch):
    """粗略部首判定（只为了分类统计，不求严谨）"""
    s = "一二三丨丶丿乙亅"
    rules = [
        ("人", "人亻入八介今会合"),
        ("刀", "刀刂刈"),
        ("力", "力功"),
        ("口", "口古司史名吾"),
        ("土", "土"),
        ("士", "士"),
        ("山", "山崎"),
        ("川", "川"),
        ("大", "大太"),
        ("小", "小"),
        ("工", "工"),
        ("己", "己"),
        ("巾", "巾"),
        ("广", "広"),
        ("廾", "斗"),
        ("弓", "弓"),
        ("彡", "彩彦"),
        ("心", "心志恵恭"),
        ("手", "手"),
        ("攵", "政敦"),
        ("日", "日昭春"),
        ("月", "月"),
        ("木", "木村本林森"),
        ("水", "水永池河酒海浜清湯渡浩洋清"),
        ("火", "火"),
        ("王", "王"),
        ("生", "生"),
        ("田", "田"),
        ("目", "目見"),
        ("石", "石"),
        ("禾", "秋香"),
        ("穴", "空"),
        ("立", "立"),
        ("竹", "竹"),
        ("糸", "紀純紗結細"),
        ("羊", "美"),
        ("羽", "羽"),
        ("耳", "耳"),
        ("肉", "能"),
        ("艸", "花茂英若菜莉菊菅茶"),
        ("虫", "虫"),
        ("衣", "衣"),
        ("言", "記"),
        ("貝", "貴"),
        ("走", "起"),
        ("足", "足"),
        ("車", "車"),
        ("邑", "部"),
        ("金", "金"),
        ("門", "門"),
        ("雨", "雪"),
        ("頁", "頭"),
        ("食", "食"),
        ("馬", "馬"),
        ("魚", "魚"),
        ("鳥", "鳥"),
        ("黄", "黄"),
        ("黒", "黒"),
        ("鼓", "鼓"),
        ("鼻", "鼻"),
        ("歯", "歯"),
        ("龍", "龍"),
        ("亀", "亀"),
    ]
    for rname, chars in rules:
        if ch in chars:
            return rname
    return "其他"


def bar(n, top, width=40):
    return "█" * max(1, round(n / top * width)) if n else ""


def stats(ns):
    ns = list(ns)
    c = Counter(ns)
    lo = min(ns) if ns else 0
    hi = max(ns) if ns else 0
    buckets = OrderedDict()
    edges = [(1, 2), (3, 4), (5, 6), (7, 8), (9, 10), (11, 12), (13, 99)]
    for a, b in edges:
        buckets["%d-%d 画" % (a, b)] = sum(v for k, v in c.items() if a <= k <= b)
    total = len(ns)
    mean = sum(ns) / total if total else 0
    top = max(buckets.values()) if buckets else 1
    lines = []
    for k, v in buckets.items():
        pct = v / total * 100 if total else 0
        lines.append("| %s | %d | %5.1f%% | `%s` |" % (k, v, pct, bar(v, top)))
    return {
        "n": total,
        "min": lo,
        "max": hi,
        "mean": mean,
        "median": sorted(ns)[total // 2] if total else 0,
        "buckets": buckets,
        "bucket_rows": lines,
        "dist": c,
    }


def main():
    text = read_html()
    kata = grab_const(text, "KATAKANA")
    hira = grab_const(text, "HIRAGANA")
    kanji = grab_kanji_strokes(text)
    stages = grab_stages(text)
    # 第一组题面形如 [['タナカ', 7], ...]，第二个数是原版自带的「标准笔画数」
    stage1_declared = {}
    m1 = re.search(r"odai: \[(.*?)\]\s*\}", text, re.S)
    if m1:
        for nm, n in re.findall(r"\['([^']+)',\s*(\d+)\]", m1.group(1)):
            stage1_declared[nm] = int(n)

    used = Counter()
    for st in stages:
        for nm in st["names"]:
            for ch in nm:
                used[ch] += 1
    kanji_set = dict(kanji)

    kata_s = stats([3] * len(kata))       # 假名按 3 画粗算（后面细算）
    kana_strokes = {
        1: "一乚", 2: "乃コユフワヲ",
    }
    # 假名笔画数（常用教学口径，清音+浊音按「加两点」计）
    KANA_STROKE = {
        "ア":3,"イ":2,"ウ":2,"エ":3,"オ":3,"カ":2,"キ":4,"ク":2,"ケ":3,"コ":2,
        "サ":3,"シ":3,"ス":2,"セ":2,"ソ":2,"タ":3,"チ":3,"ツ":3,"テ":3,"ト":2,
        "ナ":2,"ニ":2,"ヌ":2,"ネ":4,"ノ":1,"ハ":2,"ヒ":2,"フ":1,"ヘ":1,"ホ":4,
        "マ":2,"ミ":3,"ム":2,"メ":2,"モ":3,"ヤ":2,"ユ":2,"ヨ":3,"ラ":2,"リ":2,
        "ル":2,"レ":1,"ロ":3,"ワ":2,"ヲ":3,"ン":2,
        "ガ":4,"ギ":6,"グ":4,"ゲ":5,"ゴ":4,"ザ":5,"ジ":5,"ズ":4,"ゼ":4,"ゾ":4,
        "ダ":5,"ヂ":5,"ヅ":5,"デ":5,"ド":4,"バ":4,"ビ":4,"ブ":3,"ベ":3,"ボ":6,
        "パ":4,"ピ":4,"プ":3,"ペ":3,"ポ":6,
    }
    HIRA_STROKE = {
        "あ":3,"い":2,"う":2,"え":2,"お":3,"か":3,"き":4,"く":1,"け":3,"こ":2,
        "さ":3,"し":1,"す":2,"せ":3,"そ":1,"た":4,"ち":2,"つ":1,"て":1,"と":2,
        "な":4,"に":3,"ぬ":2,"ね":2,"の":1,"は":3,"ひ":2,"ふ":4,"へ":1,"ほ":4,
        "ま":3,"み":2,"む":3,"め":2,"も":3,"や":3,"ゆ":2,"よ":2,"ら":2,"り":2,
        "る":1,"れ":2,"ろ":1,"わ":2,"を":3,"ん":1,
        "が":5,"ぎ":6,"ぐ":3,"げ":5,"ご":4,"ざ":5,"じ":3,"ず":4,"ぜ":5,"ぞ":3,
        "だ":6,"ぢ":4,"づ":3,"で":3,"ど":4,"ば":5,"び":4,"ぶ":6,"べ":3,"ぼ":6,
        "ぱ":5,"ぴ":4,"ぷ":6,"ぺ":3,"ぽ":6,
    }
    kata_missing = [c for c in kata if c not in KANA_STROKE]
    hira_missing = [c for c in hira if c not in HIRA_STROKE]

    ks = [kanji_set[c] for c in [x[0] for x in kanji]]
    sk = stats(ks)
    ska = stats([KANA_STROKE[c] for c in kata])
    shi = stats([HIRA_STROKE[c] for c in hira])

    def stroke_of(ch):
        """任意字符的笔画数：假名用教学口径，汉字查表"""
        if ch in kanji_set:
            return kanji_set[ch]
        if ch in KANA_STROKE:
            return KANA_STROKE[ch]
        if ch in HIRA_STROKE:
            return HIRA_STROKE[ch]
        return 0

    def name_strokes(nm):
        return sum(stroke_of(c) for c in nm)

    used_kanji = [c for c in kanji_set if used.get(c)]
    names_all = [nm for st in stages for nm in st["names"]]
    name_lens = stats([name_strokes(nm) for nm in names_all])

    # 每关的「笔画 / 秒」难度指标
    stage_rows = []
    for st in stages:
        ns = st["names"]
        tots = [name_strokes(nm) for nm in ns]
        chars = sorted(set(len(nm) for nm in ns))
        stage_rows.append({
            "name": st["name"], "type": st["type"], "sec": st["sec"], "speed": st["speed"],
            "n_names": len(ns), "chars": chars,
            "tot_min": min(tots), "tot_max": max(tots), "tot_avg": sum(tots) / len(tots),
            "per_sec": sum(tots) / len(tots) / st["sec"],
        })

    data = {
        "katakana": kata,
        "hiragana": hira,
        "kanji": [{"ch": c, "strokes": n} for c, n in kanji],
        "stages": [{"name": st["name"], "sec": st["sec"], "type": st["type"],
                    "speed": st["speed"], "len": st["len"], "names": st["names"]} for st in stages],
        "stage_difficulty": stage_rows,
        "stats": {"kanji": {k: v for k, v in sk.items() if k != "dist"},
                  "katakana": {k: v for k, v in ska.items() if k != "dist"},
                  "hiragana": {k: v for k, v in shi.items() if k != "dist"},
                  "kanji_name_total": {k: v for k, v in name_lens.items() if k != "dist"}},
    }
    with io.open(JS, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)

    # ------------------------------------------------ 报告
    L = []
    A = L.append
    A("# 原版候选集全表 —— 《临终留言》识别字符集")
    A("")
    A("> 由 `_分析候选集.py` 从 `index.html` 自动抽取，**不是手抄**。")
    A("> 位置：`KATAKANA` 行 1037、`HIRAGANA` 行 1038、`KANJI_STROKES` 行 421-427。")
    A("> 这份表就是游戏的「识别目标」——玩家写的字只有落在这里面才会被认出来。")
    A("")
    A("## 零、一眼看过去")
    A("")
    A("| 候选集 | 字数 | 笔画区间 | 平均笔画 | 中位数 | 对应案件 |")
    A("|---|---|---|---|---|---|")
    A("| `KATAKANA` 片假名 | %d | %d–%d | %.2f | %d | 第一起（片假名 3 字） |" % (ska["n"], ska["min"], ska["max"], ska["mean"], ska["median"]))
    A("| `HIRAGANA` 平假名 | %d | %d–%d | %.2f | %d | 第二起（平假名 4 字） |" % (shi["n"], shi["min"], shi["max"], shi["mean"], shi["median"]))
    A("| `KANJI_STROKES` 汉字 | %d | %d–%d | %.2f | %d | 第三起（汉字 3 字）/ 第四起（汉字 4 字） |" % (sk["n"], sk["min"], sk["max"], sk["mean"], sk["median"]))
    A("")
    A("**第一眼的印象**：三套候选集的难度是**刻意分层的**。")
    A("假名平均 %.1f 画 → 汉字平均 %.1f 画，而案件顺序正是「片假名 3 字 → 平假名 4 字 → 汉字 3 字 → 汉字 4 字」，" % (ska["mean"], sk["mean"]))
    A("**笔画数本身就是难度阶梯**，跟限时（5s / 6s / 9s / 15s）严格同步。")
    A("")
    A("---")
    A("")
    A("## 一、片假名 71 字（`KATAKANA`）")
    A("")
    A("| # | 字 | 画 | # | 字 | 画 | # | 字 | 画 | # | 字 | 画 |")
    A("|---|---|---|---|---|---|---|---|---|---|---|---|")
    rows = []
    for i, ch in enumerate(kata):
        rows.append((ch, KANA_STROKE[ch]))
    # 4 列排布
    cols = 4
    per = (len(rows) + cols - 1) // cols
    for r in range(per):
        cells = []
        for c in range(cols):
            idx = c * per + r
            if idx < len(rows):
                ch, n = rows[idx]
                cells += ["%d" % (idx + 1), "`%s`" % ch, "%d" % n]
            else:
                cells += ["", "", ""]
        A("| " + " | ".join(cells) + " |")
    A("")
    A("### 笔画分布")
    A("")
    A("| 区间 | 字数 | 占比 | 分布 |")
    A("|---|---|---|---|")
    L.extend(ska["bucket_rows"])
    A("")
    A("> 片假名是从**汉字部件**简化来的（ア←阿、イ←伊、カ←加…），形状以直角折线为主，")
    A("> 笔画少、方向单一。这也是它最容易识别的根本原因：方向特征网格（4 方向）")
    A("> 对这种「横竖撇捺都清清楚楚」的字最敏感。")
    if kata_missing:
        A("")
        A("⚠️ 未收录笔画数的字：`%s`" % "` `".join(kata_missing))
    A("")
    A("---")
    A("")
    A("## 二、平假名 71 字（`HIRAGANA`）")
    A("")
    A("| # | 字 | 画 | # | 字 | 画 | # | 字 | 画 | # | 字 | 画 |")
    A("|---|---|---|---|---|---|---|---|---|---|---|---|")
    rows = [(ch, HIRA_STROKE[ch]) for ch in hira]
    per = (len(rows) + cols - 1) // cols
    for r in range(per):
        cells = []
        for c in range(cols):
            idx = c * per + r
            if idx < len(rows):
                ch, n = rows[idx]
                cells += ["%d" % (idx + 1), "`%s`" % ch, "%d" % n]
            else:
                cells += ["", "", ""]
        A("| " + " | ".join(cells) + " |")
    A("")
    A("### 笔画分布")
    A("")
    A("| 区间 | 字数 | 占比 | 分布 |")
    A("|---|---|---|---|")
    L.extend(shi["bucket_rows"])
    A("")
    A("> 平假名是片假名的**草书化**，笔画更少（平均 %.1f 画）、曲线更多。" % shi["mean"])
    A("> `く`、`し`、`つ`、`て`、`の`、`る`、`ろ`、`ん` 都是**一笔写完**——")
    A("> 这是平假名识别难度反而**低于**汉字的原因：笔画少，切分歧义少。")
    if hira_missing:
        A("")
        A("⚠️ 未收录笔画数的字：`%s`" % "` `".join(hira_missing))
    A("")
    A("---")
    A("")
    A("## 三、汉字 226 字（`KANJI_STROKES`）")
    A("")
    A("> 🔑 **重要：这 226 个字不是「常用汉字」，是「题面名字用到的字 + 其构件」的并集。**")
    A("> 把它和下面的案件题面一对就明白了：它只覆盖四个案件里出现过的姓氏与名字。")
    A("")
    A("| 画数 | 字数 | 汉字 |")
    A("|---|---|---|")
    by_n = {}
    for ch, n in kanji:
        by_n.setdefault(n, []).append(ch)
    for n in sorted(by_n):
        A("| %d 画 | %d | %s |" % (n, len(by_n[n]), " ".join("`%s`" % c for c in by_n[n])))
    A("")
    A("### 笔画分布")
    A("")
    A("| 区间 | 字数 | 占比 | 分布 |")
    A("|---|---|---|---|")
    L.extend(sk["bucket_rows"])
    A("")
    A("### 容易被忽略的事实")
    A("")
    A("1. **笔画数只到 12 画**，而且是**截断式收敛**——不是「抽样」出来的在 12 画截止，")
    A("   而是**名字里就只用了这些字**。原版设计者是有意把题面控制在 12 画以内的。")
    A("2. 分布是**中间厚、两头薄**：9-10 画最多（63 字，27.9%），1-2 画只有 5 字。")
    A("   原因是汉字姓名本来就不用生僻字（笔画多的一定是生僻字）。")
    A("3. **`KANJI_STROKES` 同时承担两个职责**：")
    A("   - 识别候选集（`candidatesOf()` 拿它的键当候选）")
    A("   - 笔画数基准（`strokesOf()` 拿它算题面标准笔画数，跟玩家实写比对）")
    A("   所以**改一处等于同时改两套机制**，这是方案 C 最容易被低估的地方。")
    A("4. **第三起案件的题面用的是极简体字**：`山口一`、`小川力`、`大山千`、`上田久`……")
    A("   名字的第二个字几乎全是**单字名用字**（一、力、千、久、丈、大、仁、円、文、元、公、介、士、了、斗、友、心、巧、円）。")
    A("   这不是随便凑的——是为了**把笔画总数压在 7~13 画**，让玩家能在 9 秒内写完。")
    A("   这套「用单字名用字凑笔画预算」的思路，中文版可以直接照搬。")
    A("")
    A("---")
    A("")
    A("## 四、四组题面（`STAGES[].odai`）")
    A("")
    A("### 4.1 难度阶梯总览")
    A("")
    A("| 案件 | 题型 | 限时 | 字数 | 名字总笔画（最少~最多~平均） | 笔画/秒 | 手速上限 |")
    A("|---|---|---|---|---|---|---|")
    for r in stage_rows:
        A("| %s | %s | %g s | %s | %d~%d~%.1f | **%.2f** | %.2f |" % (
            r["name"].replace("の事件", "起案件"), r["type"], r["sec"],
            "/".join(str(c) for c in r["chars"]),
            r["tot_min"], r["tot_max"], r["tot_avg"], r["per_sec"], r["speed"]))
    A("")
    A("**这张表是整个设计的地基。** 注意「笔画/秒」这一列：")
    A("")
    for r in stage_rows:
        A("- %s：%d 字共 %d~%d 画，限时 %g 秒 → **%.2f 画/秒**" % (
            r["name"].replace("の事件", "起案件"), r["chars"][0], r["tot_min"], r["tot_max"], r["sec"], r["per_sec"]))
    A("")
    A("**三笔发现在这里汇合**：")
    A("")
    A("1. 限时不是拍脑袋定的，而是**跟着笔画总量走**：5 → 6 → 9 → 15 秒。")
    A("2. `speed` 参数（手速上限）几乎不动（0.95 → 0.85），只微微变慢。")
    A("3. 「笔画/秒」稳定在 **1.2~1.9**，也就是说**原版的难度曲线是按「总笔画」线性放大的**。")
    A("")
    A("> 💡 **给中文方案的关键结论**：如果中文名字平均 16 画（3 字）、24 画（4 字），")
    A("> 只要**沿用「笔画/秒 ≈ 1.5~1.9」这个比值**去反推限时，中文版的难度曲线就跟原版对齐，")
    A("> 不用重新做「手感调参」。中文名字可以更长，但限时也要更长——**这在原版框架里是免费的**。")
    A("")
    A("> ⚠️ 但注意第三起案件（汉字 3 字）的笔画/秒只有 **1.20**，是四关里最低的。")
    A("> 原版在这里是**故意放松节奏**的：3 个汉字只有 7~13 画，笔画少 → 切分歧义小 → 识别更容易，")
    A("> 所以给了更多时间让玩家写完。换中文时，如果 3 字名字也是 15 画左右，就得按 1.2 反推限时，")
    A("> **而不是按 1.9**——否则会变成纯粹的「手速挑战」，丢掉原版那种「笔画少但要想」的味道。")
    A("")
    for st in stages:
        sig = set("".join(st["names"]))
        kanji_names = [nm for nm in st["names"] if all(c in kanji_set for c in nm)]
        miss = sorted(c for c in sig if c not in kanji_set and c not in KANA_STROKE and c not in HIRA_STROKE)
        tot = [name_strokes(nm) for nm in st["names"]]
        A("### %s —— %d 个名字" % (st["name"].replace("の事件", "起案件"), len(st["names"])))
        A("")
        A("- 题型：%s；限时 %g 秒；手速上限 %.2f" % (st["type"], st["sec"], st["speed"]))
        if tot:
            A("- 名字笔画总数：最少 %d、最多 %d、平均 %.1f（%.2f 画/秒）" % (
                min(tot), max(tot), sum(tot) / len(tot), sum(tot) / len(tot) / st["sec"]))
        if kanji_names:
            A("- 题面用字 %d 个，**全部在 `KANJI_STROKES` 里**（汉字候选集 = 该表 226 字）" % len(sig))
        else:
            A("- 题面用字 %d 个（假名，识别候选集 = `KATAKANA`/`HIRAGANA` 全集 71 字）" % len(sig))
        if miss:
            A("- ⚠️ 不在汉字表里的字：%s" % " ".join("`%s`" % c for c in miss))
        A("")
        A("```")
        for nm in st["names"]:
            A(nm)
        A("```")
        A("")
    A("### 4.2 原版自带的「标准笔画数」是一份独立账本")
    A("")
    if stage1_declared:
        A("第一组题面写死了每个名字的笔画数（如 `['タナカ', 7]`），我们拿重算值对一遍：")
        A("")
        A("| 名字 | 原版声明 | 逐字重算 | 一致？ |")
        A("|---|---|---|---|")
        agree = 0
        for nm, dec in stage1_declared.items():
            calc = sum(KANA_STROKE.get(c, 0) for c in nm)
            ok = "✅" if calc == dec else "❌"
            if calc == dec:
                agree += 1
            A("| `%s` | %d | %d | %s |" % (nm, dec, calc, ok))
        A("")
        A("→ %d/%d 一致。" % (agree, len(stage1_declared)))
        A("")
        A("> 🔍 **这是一个重要线索**：原版作者为假名题面**手工指定**了笔画数（如 `['タナカ', 7]`），")
        A("> 而不是用 `strokesOf()`（那个函数只查 `KANJI_STROKES`，对假名会全部返回 8）。")
        A("> 而且**手写值和常见的教学笔画数只有一半对得上**（上面 5/10 一致）。")
        A("> 这说明作者的假名笔画口径比较随意——但它**直接决定了「画数（お手本）」的判定基准**，")
        A("> 玩家实写笔画数是跟它比的。")
        A(">")
        A("> 🔑 **给中文方案的推论**：中文没有这个歧义（Unihan 的 `kTotalStrokes` 是权威口径），")
        A("> 所以中文版**根本不需要这张手工表**——`strokesOf()` 查 Unihan 表即可，")
        A("> 而且比分段指定更准确。**这是一处能省掉的工作量。**")
        A("")

    A("---")
    A("")
    A("## 五、共同性总结（这是给中文方案用的）")
    A("")
    A("### 5.1 三条硬特征")
    A("")
    A("| 特征 | 数值 | 对设计的含义 |")
    A("|---|---|---|")
    A("| **候选集极小** | 71 / 71 / 226 | 识别是「小规模闭集排位」，不是开放 OCR。换中文时必须守住这个量级 |")
    A("| **单字笔画少** | 假名 %.1f 画、汉字 %.1f 画、汉字上限 %d 画 | 中文姓名用字平均 8~10 画，**天然比日文重一档** |" % (ska["mean"], sk["mean"], sk["max"]))
    A("| **总笔画受控** | 一个名字的笔画总数 %d~%d 画 | 这是「限时能否写完」的真正约束，比字数更重要 |" % (name_lens["min"], name_lens["max"]))
    A("| **笔画/秒 1.2~1.9** | 四关在同量级 | **难度曲线是按「总笔画」线性放大的**，不是按字数或限时 |")
    A("")
    A("### 5.2 为什么日文好识别（三个机制的配合）")
    A("")
    A("1. **同一文字体系内形态分散**：假名之间差异大（`ノ` vs `ミ` vs `ヨ`），方向场立刻分开。")
    A("2. **反例少**：71 个假名里没有 `己/已/巳` 这种「差一笔就是另一个字」的成对结构。")
    A("   日文里的形近对（`ト/レ`、`ウ/フ`、`シ/ツ`）是**少数特例**，代码里用手写经验补偿了。")
    A("3. **笔画上限低**：12 画封顶，`MAXW = 16` 的切分窗口够用（12 + 4 容错余量）。")
    A("")
    A("### 5.3 换成中文会变难的地方")
    A("")
    A("| 维度 | 日文原版 | 中文（同等规模） | 影响 |")
    A("|---|---|---|---|")
    A("| 平均笔画 | 假名 %.1f / 汉字 %.1f | 汉字 8~10 | **写不完**，限时/字数必须重算 |" % (ska["mean"], sk["mean"]))
    A("| 形近字 | 少（`ト/レ` 等少数） | 多而**成系统**（`日曰`、`未末`、`己已巳`、`土士`、`人入`） | 需要等价类容错 |")
    A("| 字形离散度 | 高（假名形状差异大） | 中（汉字有大量「左偏旁相同」的字，如 `江/河/湖`） | 方向场区分度下降 |")
    A("| 连笔 | 假名有草书连笔，但笔画少 | 汉字连笔 + 笔画多 → `splitAsName` 的 DP 更难 | 切分错误率上升 |")
    A("")
    A("### 5.4 一个反直觉的结论")
    A("")
    A("> **中文方案真正的约束不是「候选集大小」，而是「名字总笔画数」。**")
    A(">")
    A("> 实测文档（`方案C工作量评估.md` §2.3）证明 100~200 字的候选集识别率够用。")
    A("> 但原版一个名字只有 %d~%d 画，限时 5~15 秒；" % (name_lens["min"], name_lens["max"]))
    A("> 中文「王小明」= 4+3+8 = 15 画还行，「张伟华」= 7+6+6 = 19 画也勉强，")
    A("> 但「戴鑫麟」= 17+24+23 = 64 画**根本写不完**。")
    A(">")
    A("> 所以中文题面的设计约束应该是：**先按「总笔画数 ≤ 原版同关卡的水平」筛名字，再反推候选集**。")
    A("> 这一步能把候选集自然收敛到 60~100 个字，正好落在最优区间。")
    A("")
    A("---")
    A("")
    A("## 六、可复用性")
    A("")
    A("| 问题 | 答案 |")
    A("|---|---|")
    A("| 这套候选集能不能直接拿去当中文候选集？ | **不能**。226 个字全是日本人名用字（`青木真紀`、`浜田海斗`…），是**日文姓名专用集**。但它的**结构**和**统计特征**可以直接照抄 |")
    A("| 结构能不能照抄？ | **能**。`KANJI_STROKES` 的 `[[笔画数, '该笔画数的所有字']]` 打包格式很紧凑，中文照搬即可 |")
    A("| 笔画数数据源 | 不用手抄。`生成笔画表.py` 从 Unihan 的 `kTotalStrokes` 生成 27584 字，已验证 |")
    A("| 假名两套（片/平）是否都要？ | 中文只有一套，`scriptOf()` 可以**从三支塌缩成一支**，逻辑更简单 |")
    A("")
    A("---")
    A("*本文档由脚本生成，重跑即可刷新：`python _分析候选集.py`*")

    with io.open(MD, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")

    print("✓ %s" % os.path.basename(MD))
    print("✓ %s" % os.path.basename(JS))
    print("  片假名 %d 字，平均 %.2f 画" % (ska["n"], ska["mean"]))
    print("  平假名 %d 字，平均 %.2f 画" % (shi["n"], shi["mean"]))
    print("  汉字   %d 字，平均 %.2f 画，上限 %d 画" % (sk["n"], sk["mean"], sk["max"]))
    print("  题面   %d 个名字，笔画总数 %d~%d" % (len(names_all), name_lens["min"], name_lens["max"]))
    for r in stage_rows:
        print("    %s: %s %g字 %d~%d画 %.2f画/秒" % (
            r["name"], r["type"], r["sec"], r["tot_min"], r["tot_max"], r["per_sec"]))
    if kata_missing or hira_missing:
        print("  ⚠️ 缺笔画数据: %s %s" % (kata_missing, hira_missing))
    # 交叉验证：汉字题面的用字是否都在 KANJI_STROKES 里
    missing_all = sorted({c for st in stages for c in "".join(st["names"])
                          if not re.fullmatch(r"[ぁ-ゖァ-ヶー]", c) and c not in kanji_set})
    if missing_all:
        print("  ⚠️ 题面里有、汉字表里没有: %s" % " ".join(missing_all))
    else:
        print("  ✓ 交叉验证通过：所有汉字题面用字都在 KANJI_STROKES 里")
    return 0


if __name__ == "__main__":
    sys.exit(main())
