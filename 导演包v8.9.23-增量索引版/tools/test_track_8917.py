#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_track_8917 —— v8.9.17 三轨判定回归锁。

锁：清单全部条目带合法 track；三轨登记表与清单计数一致；活账补丁含
四状态衔接；三轨补丁在册；触发标签含 three-track。
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"｜{extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


man = json.loads((ROOT / '规则清单.json').read_text(encoding='utf-8'))
entries = man['entries']
check("全部条目带合法 track", all(e.get('track') in ('A', 'B', 'C') for e in entries))
cnt = Counter(e['track'] for e in entries)
reg = (ROOT / '索引' / '三轨登记表.md').read_text(encoding='utf-8')
check("登记表计数与清单一致", all(f"（{cnt[t]} 条）" in reg for t in 'ABC'), str(cnt))
live2 = (ROOT / 'rules' / 'v8.9.2-活账自更新补丁.md').read_text(encoding='utf-8')
for st in ('定性：已证实缺陷', '定性：高度疑似缺陷', '定性：合理分歧', '定性：暂时无法判断'):
    check(f"活账裁决含「{st}」", st in live2)
patch = (ROOT / 'rules' / 'v8.9.17-三轨判定补丁.md').read_text(encoding='utf-8')
check("三轨补丁含反例与正交说明", '反例必写' in patch and '两轴正交' in patch)
tags = json.loads((ROOT / '触发标签.json').read_text(encoding='utf-8'))['tags']
check("触发标签含 three-track", tags.get('three-track') == ['计划', '周期'])

print(f"\n{9 - len(fails)}/9 项通过" if not fails else f"\n失败：{fails}")
sys.exit(1 if fails else 0)
