#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_isolation_8914 —— v8.9.14 修复隔离回归锁。

锁两件并入项：重排补丁第七节「正文与修复记录隔离」在册且含禁入清单；
活账补丁通读步含「修复痕迹」必查项；规则清单哈希新鲜（rulefind --check）。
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


replot = (ROOT / 'rules' / 'v8.9.13-重排优先补丁.md').read_text(encoding='utf-8')
check("重排补丁含隔离节", '正文与修复记录隔离' in replot)
for kw in ('合规声明', '对规则的解释', '替代本应发生的实际情节'):
    check(f"隔离节含「{kw}」", kw in replot)
live2 = (ROOT / 'rules' / 'v8.9.2-活账自更新补丁.md').read_text(encoding='utf-8')
check("活账通读必查修复痕迹", '通读必查项：修复痕迹' in live2 and '修复痕迹：' in live2)
r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'rulefind.py'), '--check'],
                   capture_output=True, text=True)
check("规则清单哈希新鲜", r.returncode == 0 and '索引新鲜' in r.stdout, (r.stdout + r.stderr)[-150:])

print(f"\n{6 - len(fails)}/6 项通过" if not fails else f"\n失败：{fails}")
sys.exit(1 if fails else 0)
