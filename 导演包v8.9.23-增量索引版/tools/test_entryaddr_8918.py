#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_entryaddr_8918 —— v8.9.18 按节寻址回归锁。

锁：任何入口文档不得再要求整读先给Agent.md；red-lines 条目可按节加载
且远短于全文；startup-a/chapter-c 按节加载均短于全文。
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"｜{extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


full = len((ROOT / '先给Agent.md').read_text(encoding='utf-8'))
for f in ('AGENT.md', '操作说明_极速执行.md', '极速启动词.md'):
    t = (ROOT / f).read_text(encoding='utf-8')
    check(f"{f} 无整读先给Agent要求", '先给Agent.md（完整一次）' not in t and '仍须完整读一次' not in t)


def load(eid):
    r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'novelctl.py'), 'load', eid],
                       capture_output=True, text=True)
    return r.stdout


for eid in ('startup-a', 'red-lines', 'chapter-c', 'batch-b'):
    out = load(eid)
    check(f"load {eid} 按节且短于全文", 200 < len(out) < full, f"{len(out)} vs {full}")

print(f"\n{7 - len(fails)}/7 项通过" if not fails else f"\n失败：{fails}")
sys.exit(1 if fails else 0)
