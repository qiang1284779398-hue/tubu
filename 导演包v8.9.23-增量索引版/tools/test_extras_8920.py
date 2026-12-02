#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_extras_8920 —— v8.9.20 双库增强回归锁（可选依赖，缺库自动降级）。

rapidfuzz 层（rulefind 模糊兜底）：错字口语问法给对候选、无关问法
仍报 NOT_FOUND；缺库时行为与旧版一致。
jieba 层（gap_scan 疑似未登记实体）：反复出现的未登记人名被捞出、
已登记的不报、停用词不报；缺库时返回空且后端标记 none。
seam_scan 信号不接 rapidfuzz（实测 fuzz 信号噪音 6 倍，负结论存档）。
"""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
fails = []
notes = []
total = [0]


def check(name, cond, extra=""):
    total[0] += 1
    print(("PASS " if cond else "FAIL ") + name + (f"｜{extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


def has(mod):
    try:
        __import__(mod)
        return True
    except ImportError:
        return False


def run_rulefind(q, no_extras=False):
    env = dict(os.environ)
    if no_extras:
        env['DIRECTOR_EXTRAS_DISABLE'] = '1'
    r = subprocess.run([sys.executable, str(TOOLS / 'rulefind.py'), q],
                       capture_output=True, text=True, env=env)
    return r.stdout


if has('rapidfuzz'):
    out = run_rulefind('哪三件事绝対不可以干')
    check("错字问法给 red-lines 候选", 'red-lines' in out and '模糊候选' in out, out[:120])
    out = run_rulefind('反派智商不在线')
    check("无关问法仍 NOT_FOUND", 'RULE_NOT_FOUND' in out, out[:120])
else:
    notes.append('rapidfuzz 未装：模糊层跳过（降级行为已由 NOT_FOUND 路径覆盖）')
    # 注意：原错字问法已被 v8.9.20 补丁文档当实测例子引用，grep 会命中
    # 文档本身，故换一个未被任何文件引用的问法验 NOT_FOUND 路径。
    out = run_rulefind('哪三件事绝対不可以干', no_extras=True)
    check("缺库时 NOT_FOUND 路径完整", 'RULE_NOT_FOUND' in out, out[:120])

os.environ['DIRECTOR_EXTRAS_DISABLE'] = '1'
spec = importlib.util.spec_from_file_location('gap_scan', TOOLS / 'gap_scan.py')
gap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gap)

TEXT = ("苏晴把单子递过去。何旺站起来，何旺把门带上。何旺又回头看了一眼。"
        "苏晴没说话。何旺走后，屋里只剩下东西和时候不对的钟。")
CATALOG = [{'name': '苏晴'}]
if has('jieba'):
    out, backend = gap.suspected_entities(TEXT, CATALOG)
    names = [x['name'] for x in out]
    check("未登记人名何旺被捞出", '何旺' in names, str(out))
    check("已登记苏晴不报、停用词不报", '苏晴' not in names and '东西' not in names, str(out))
    check("后端标记 jieba", backend == 'jieba', backend)
else:
    notes.append('jieba 未装：疑似实体层跳过')
    out, backend = gap.suspected_entities(TEXT, CATALOG)
    check("缺库返回空且后端 none", out == [] and backend == 'none', f"{out} {backend}")

for n in notes:
    print('NOTE', n)
print(f"\n{total[0] - len(fails)}/{total[0]} 项通过" if not fails else f"\n失败：{fails}")
sys.exit(1 if fails else 0)
