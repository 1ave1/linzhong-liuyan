# -*- coding: utf-8 -*-
"""标定 len（墨迹长度基准）。

原理：
  len 的唯一用途是  lenS = clamp(total / (base * len), 0, 1)
  它必须和「玩家写完这个名字会在地板上留下多少墨迹」同尺度，
  否则 lenS 永远接近 0（判写不完）或接近 1（墨迹判定失效）。

  实测（中文实测.py 探针，同一台机器同一套度量）：
    原版第三关  avgInk=1640.6  len=1.9  →  863.5 墨迹单位/len
    原版第四关  avgInk=3049.8  len=3.6  →  847.2 墨迹单位/len
    （两者一致，说明「墨迹量 ∝ len」这个关系在原版成立）

  于是中文版：  len = avgInk / 855
"""
import io
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))

# 实测值（来自 _probe_jp.html / _probe_cn.html 的 JSON 输出）
JP = [
    # name, chars, len, avgInk
    ("第一の事件", 3, 1.3, 1119.5),
    ("第二の事件", 4, 2.3, 1706.3),
    ("第三の事件", 3, 1.9, 1640.6),
    ("第四の事件", 4, 3.6, 3049.8),
]
CN = [
    ("第一起案件", 3, 2.6, 2140.1),
    ("第二起案件", 3, 3.2, 2390.4),
    ("第三起案件", 3, 3.4, 2454.3),
    ("第四起案件", 4, 5.0, 3350.6),
]


def main():
    print("=" * 74)
    print("原版标定：墨迹量 / len 应当是一个稳定的常数")
    print("=" * 74)
    ratios = []
    for name, chars, ln, ink in JP:
        r = ink / ln
        ratios.append(r)
        print("  %-12s %d字  len=%.1f  avgInk=%7.1f  →  %6.1f 墨迹/len" % (name, chars, ln, ink, r))
    # 只用汉字关（第三、四关）做标定 —— 假名关的字形度量口径不同
    han = ratios[2:]
    k = sum(han) / len(han)
    print()
    print("  汉字关均值 k = %.1f 墨迹单位/len  (第三关 %.1f / 第四关 %.1f)" % (k, han[0], han[1]))
    print("  ⚠️ 假名关口径不同（%.1f / %.1f），不参与标定" % (ratios[0], ratios[1]))
    print()

    print("=" * 74)
    print("中文版标定：len = avgInk / k")
    print("=" * 74)
    out = []
    for name, chars, cur_len, ink in CN:
        new_len = ink / k
        print("  %-12s %d字  avgInk=%7.1f  →  len = %.2f  (当前 %.1f, %+.0f%%)"
              % (name, chars, ink, new_len, cur_len, (new_len / cur_len - 1) * 100))
        out.append((name, chars, round(new_len, 2), ink))

    print()
    print("=" * 74)
    print("speed（手臂速度上限）校验")
    print("=" * 74)
    print("  speed 的作用：手指每秒最多移动多少个「屏幕短边」")
    print("  →  写完一个名字需要的最低时间 ≈ (墨迹量对应的路径长) / speed")
    print()
    for jp_name, jp_chars, jp_len, jp_ink in JP:
        jp_sec = {"第一の事件": 5, "第二の事件": 6, "第三の事件": 9, "第四の事件": 15}[jp_name]
        jp_spd = {"第一の事件": 0.95, "第二の事件": 0.88, "第三の事件": 0.85, "第四の事件": 0.85}[jp_name]
        print("  原版 %-12s ink=%7.1f  speed=%.2f  sec=%2d  →  墨迹/速度=%5.0f  限时内可走 %.0f"
              % (jp_name, jp_ink, jp_spd, jp_sec, jp_ink / jp_spd, jp_spd * jp_sec * 100))
    print()
    print("  中文版：笔画/秒 决定限时（已由 校验题库.py 校验），")
    print("  speed 要保证「限时内手能走完整个名字」：")
    print()
    for (name, chars, ln, ink), sec in zip(out, [10, 13, 18, 16]):
        # 原版同字数关的「限时内可走墨迹量」作为基准
        base = None
        for jp_name, jp_chars, jp_len, jp_ink in JP:
            if jp_chars == chars:
                jp_sec = {"第一の事件": 5, "第二の事件": 6, "第三の事件": 9, "第四の事件": 15}[jp_name]
                jp_spd = {"第一の事件": 0.95, "第二の事件": 0.88, "第三の事件": 0.85, "第四の事件": 0.85}[jp_name]
                base = jp_spd * jp_sec
        # 中文版需要的 speed：限时内要走 ink 的墨迹
        need_speed = ink / (sec * 100 / 1.0) if False else None
        print("    %-12s ink=%7.1f  sec=%2d  →  若沿用原版速度 %.2f，可走墨迹 %5.0f，%s"
              % (name, ink, sec, base, base * 100,
                 "够" if base * 100 >= ink else "不够！"))

    with io.open(os.path.join(HERE, "_len标定.json"), "w", encoding="utf-8") as fh:
        json.dump({"k": k, "cn": [{"name": n, "chars": c, "len": l, "avgInk": i}
                                   for n, c, l, i in out]}, fh, ensure_ascii=False, indent=1)
    print()
    print("✓ _len标定.json")
    return 0


if __name__ == "__main__":
    main()
