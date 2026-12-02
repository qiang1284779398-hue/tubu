#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_suite_8921 —— v8.9.21 全库增强回归锁。

覆盖：_extras 委派机制（系统 python 无库时能借 extras 环境跑通）、
graph_scan 对合成快照的结构报告、drift_scan 对植入变点序列的定位、
voice_scan 严归属抽取、semantic_search 小语料建索引＋查询命中。
重型库缺失（且无 extras 环境）时相关项记 NOTE 跳过，不算失败。
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
fails = []
total = [0]


def check(name, cond, extra=""):
    total[0] += 1
    print(("PASS " if cond else "FAIL ") + name + (f"｜{extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


def note(msg):
    print('NOTE', msg)


def run(tool, *args):
    r = subprocess.run([sys.executable, str(TOOLS / tool), *args],
                       capture_output=True, text=True)
    return r.stdout + r.stderr


spec = importlib.util.spec_from_file_location('_extras', TOOLS / '_extras.py')
extras = importlib.util.module_from_spec(spec)
spec.loader.exec_module(extras)
has_env = extras.venv_python() is not None or extras.probe('networkx')
check("extras 环境可达（本机已装或委派可用）", has_env)

# graph：合成快照——孤点人物＋悬空线
with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    snap_dir = root / 'ledger' / 'ulf' / 'snapshots'
    snap_dir.mkdir(parents=True)
    state = {
        'characters': {'a': {'name': '甲'}, 'b': {'name': '乙'}, 'c': {'name': '丙'}},
        'relationships': {'a__b': {'participants': ['a', 'b'], 'type': '同僚'}},
        'locations': {'x': {'name': '老宅', 'connections': {'y': True}},
                      'y': {'name': '码头', 'connections': {'x': True}},
                      'z': {'name': '孤岛', 'connections': {}}},
        'plot_threads': {'P01': {'label': '旧信下落', 'opened_chapter': 1, 'status': 'open'},
                         'P02': {'label': '新线', 'opened_chapter': 29, 'status': 'open'}},
    }
    (snap_dir / 'ch0030.json').write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
    out = run('graph_scan.py', '--root', td)
    check("图分析报孤点人物丙", '丙' in out and 'GRAPH_REL_ISOLATE' in out, out[:200])
    check("图分析报悬空线 P01", 'P01' in out and 'GRAPH_THREAD' in out, out[:200])
    check("图分析报不可达地点孤岛", '孤岛' in out, out[:200])

# drift：植入变点（前 8 章短、后 8 章长）
with tempfile.TemporaryDirectory() as td:
    src = Path(td)
    for i in range(16):
        body = '他走进房间，坐下，看着窗外。' * (30 if i < 8 else 90)
        (src / f'ch{i + 1:04d}.md').write_text(body, encoding='utf-8')
    out = run('drift_scan.py', '--src', td)
    check("变点检测跑完16章", 'DRIFT_DONE' in out, out[:200])
    check("变点落在第9章附近", '第9章起变档' in out or '第8章起变档' in out or '第10章起变档' in out, out[:300])

# voice：严归属抽取
spec2 = importlib.util.spec_from_file_location('voice_scan', TOOLS / 'voice_scan.py')
vs = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(vs)
lines = vs.extract_lines('格雷说：“把门关上。”凯恩点点头。芬奇问：“现在走吗？”', ['格雷', '凯恩', '芬奇'])
speakers = {s for s, _ in lines}
check("严归属抽出格雷与芬奇", speakers == {'格雷', '芬奇'}, str(lines))

# semantic：小语料（需 fastembed 环境）
if extras.venv_python() or extras.probe('fastembed'):
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / 'book'
        src.mkdir()
        (src / 'ch0001.md').write_text(
            '柜子里锁着一封没有署名的信，他一直没有拆开看过。\n\n'
            '码头上的船鸣笛了，水手们开始往船上搬运木箱和麻袋。\n\n'
            '那封无名信在抽屉里躺了三年，纸角已经微微发黄。', encoding='utf-8')
        idx = str(Path(td) / 'idx')
        out = run('semantic_search.py', 'build', '--src', str(src), '--index', idx)
        check("语义索引建成", 'SEM_INDEX' in out, out[:200])
        out = run('semantic_search.py', 'query', '--index', idx, '--q', '一封多年没拆的匿名信件', '--top', '1')
        check("语义查询首位命中信件段", 'SEM_HIT' in out and ('抽屉' in out or '柜子' in out), out[:200])
else:
    note('无 fastembed 环境：语义项跳过')

# 降级：完全无 extras 环境时，四件重工具必须打印提示并以 0 退出（不许抛栈）
import os as _os
_env = dict(_os.environ)
_env['DIRECTOR_EXTRAS_DISABLE'] = '1'
for tool, args in [('semantic_search.py', ['query', '--index', '/tmp/none', '--q', '测试']),
                   ('voice_scan.py', ['--src', '/tmp', '--names', '甲,乙']),
                   ('graph_scan.py', ['--root', '/tmp']),
                   ('drift_scan.py', ['--src', '/tmp'])]:
    r = subprocess.run([sys.executable, str(TOOLS / tool), *args],
                       capture_output=True, text=True, env=_env)
    check(f"无库降级 {tool}", r.returncode == 0 and 'EXTRAS_MISSING' in r.stdout
          and 'Traceback' not in r.stderr, (r.stdout + r.stderr)[:160])

print(f"\n{total[0] - len(fails)}/{total[0]} 项通过" if not fails else f"\n失败：{fails}")
sys.exit(1 if fails else 0)
