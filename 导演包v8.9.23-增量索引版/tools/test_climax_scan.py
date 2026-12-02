#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_climax_scan —— v8.9.19 高潮四态探测回归锁。

口径：平常带过不管（无「高潮」标记的行再薄也不扫）；计划块标了高潮
的行逐条列出要求四态判定；笔墨单薄只是旁证；转述交付的高潮行笔墨
厚则不发单薄旁证；门禁记录查得到四态行才算已记录。
"""
import importlib.util
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('climax_scan', TOOLS / 'climax_scan.py')
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"｜{extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


CARD = """- 到期P行：
  - M01｜当面拒绝（高潮）｜我不卖。｜当面回绝交易｜拍4
  - L07｜寄信｜他把信寄了。｜信已寄出｜拍2
"""

rows = cs.climax_rows(CARD)
check("只认高潮标记行", len(rows) == 1 and rows[0]['pid'] == 'M01', str(rows))

thin = "前面一句话带过。\n\n我不卖。\n\n后面也一句带过。\n\n他把信寄了。"
r = cs.scan_text(thin, rows)
item = r['items'][0]
check("高潮行一笔带过：命中且单薄旁证", item['found'] and item['thin'], str(item))

thick = ("她回来把经过学了一遍：" + "他先问价、又压价、最后拍桌子，她一句都没松口，" * 6
         + "末了说，我不卖。屋里人都听愣了。")
r = cs.scan_text(thick, rows)
item = r['items'][0]
check("高潮行转述交付笔墨厚：命中不单薄", item['found'] and not item['thin'], str(item))

with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    (root / 'log').mkdir()
    (root / 'log' / '门禁_ch0003.md').write_text(
        "四态｜M01｜真发生｜「末了说，我不卖」\n", encoding='utf-8')
    r = cs.scan_chapter(root, 3, thick, CARD)
    check("门禁记录四态已记", r['items'][0]['recorded'] and r['recorded_count'] == 1, str(r))
    r = cs.scan_chapter(root, 4, thick, CARD)
    check("无记录如实报缺", not r['items'][0]['recorded'], str(r))

print(f"\n{5 - len(fails)}/5 项通过" if not fails else f"\n失败：{fails}")
sys.exit(1 if fails else 0)
