# -*- coding: utf-8 -*-
"""验证：能否从 Unihan 数据库自动生成中文笔画数表。

方案 C 需要一个「汉字 → 标准笔画数」的映射（原版 KANJI_STROKES 的中文版）。
Unihan_IRGSources.txt 的 kTotalStrokes 字段就是这个数据。

用法：
    python 生成笔画表.py              # 生成 笔画表.json
    python 生成笔画表.py --check     # 只验证 Unihan 数据可用性
"""
import io
import json
import os
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "_cache")
ZIP = os.path.join(CACHE, "Unihan.zip")
URL = "https://www.unicode.org/Public/UCD/latest/ucd/Unihan.zip"

# 常用汉字范围（基本区 + 扩展 A），避免扩展 B 的代理对问题
def in_target_range(cp):
    return (0x4E00 <= cp <= 0x9FFF) or (0x3400 <= cp <= 0x4DBF)


def fetch_unihan():
    os.makedirs(CACHE, exist_ok=True)
    if os.path.exists(ZIP) and os.path.getsize(ZIP) > 1_000_000:
        return ZIP
    print("下载 Unihan 数据库（约 8 MB）...")
    with urllib.request.urlopen(URL, timeout=120) as r, open(ZIP, "wb") as fh:
        while True:
            chunk = r.read(65536)
            if not chunk:
                break
            fh.write(chunk)
    print("✓ 已下载: %d 字节" % os.path.getsize(ZIP))
    return ZIP


def parse_strokes(zip_path):
    """解析 kTotalStrokes，返回 {汉字: 笔画数}"""
    strokes = {}
    with zipfile.ZipFile(zip_path) as z:
        with z.open("Unihan_IRGSources.txt") as fh:
            for raw in io.TextIOWrapper(fh, encoding="utf-8"):
                if "\tkTotalStrokes\t" not in raw:
                    continue
                parts = raw.rstrip("\n").split("\t")
                if len(parts) < 3:
                    continue
                try:
                    cp = int(parts[0][2:], 16)
                    n = int(parts[2])
                except ValueError:
                    continue
                if not in_target_range(cp):
                    continue
                strokes[chr(cp)] = n
    return strokes


def main():
    if "--check" in sys.argv:
        zp = fetch_unihan()
        s = parse_strokes(zp)
        print("✓ 解析到 %d 个汉字的笔画数" % len(s))
        for ch in "王李张刘陈杨黄赵吴周徐孙马朱胡林郭何高罗郑梁谢宋唐":
            print("   %s = %s 画" % (ch, s.get(ch, "缺")))
        # 名字常用字
        print("\n  名字常用字:")
        for ch in "明华国建文志远思琪宇轩泽浩宇然晨睿涵鑫楠柏松竹梅兰菊荷莲蕊薇":
            print("   %s = %s 画" % (ch, s.get(ch, "缺")))
        return 0

    zp = fetch_unihan()
    strokes = parse_strokes(zp)
    out = os.path.join(HERE, "笔画表.json")
    with io.open(out, "w", encoding="utf-8") as fh:
        json.dump(strokes, fh, ensure_ascii=False, indent=0, sort_keys=True)
    print("✓ 已生成 %s（%d 字）" % (os.path.basename(out), len(strokes)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
