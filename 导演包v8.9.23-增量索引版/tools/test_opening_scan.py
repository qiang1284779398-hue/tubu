#!/usr/bin/env python3
"""章首轮换探测（tools/opening_scan.py，v8.9.7）回归测试。"""
from pathlib import Path
import importlib.util
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('v897_opening_tested', ROOT / 'tools' / 'opening_scan.py')
opening = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = opening
spec.loader.exec_module(opening)

ACTION = "格雷把眼镜推回鼻梁，盯着那行字看了很久。\n正文第二段。\n"
DIALOG = "“名单呢？”凯恩把门带上，声音压得很低。\n正文第二段。\n"
TIME_WD = "周三清晨，邮局的车还没到。\n正文第二段。\n"
TIME_DAY = "第二天，他先去了趟邮局。\n正文第二段。\n"


def make_project(td, chapters):
    root = Path(td)
    vol = root / 'chapters' / 'vol01'
    vol.mkdir(parents=True)
    for ch, text in chapters.items():
        (vol / f'ch{ch:04d}.md').write_text(text, encoding='utf-8')
    return root


tests = []


def check(n, fn):
    try:
        ok = bool(fn())
        detail = ''
    except Exception as e:
        ok = False
        detail = f'{type(e).__name__}: {e}'
    tests.append((n, ok, detail))


check("分类：周三领起判时间",
      lambda: opening.classify(TIME_WD)['type'] == '时间')
check("分类：第二天领起判时间",
      lambda: opening.classify(TIME_DAY)['type'] == '时间')
check("分类：清晨领起判时间",
      lambda: opening.classify("清晨的雾还没散，码头上已经有人在卸货。\n")['type'] == '时间')
check("分类：日期领起（号式，死频道卷一实测型）判时间",
      lambda: opening.classify("十一月一号，周五。\n")['type'] == '时间')
check("分类：日期领起（日式）判时间",
      lambda: opening.classify("十月二十三日，星期三。\n")['type'] == '时间')
check("分类：动作领起不判时间",
      lambda: opening.classify(ACTION)['type'] is None)
check("分类：对话领起不判时间",
      lambda: opening.classify(DIALOG)['type'] is None)
check("分类：标题行不算首句",
      lambda: opening.classify("第一章 夜邮\n" + TIME_WD)['lead'] == '周三')


def repeat_within_window():
    with tempfile.TemporaryDirectory() as td:
        root = make_project(td, {1: TIME_WD, 2: ACTION, 3: TIME_DAY, 4: ACTION})
        r = opening.scan(root, 5, TIME_WD)
        return len(r['hints']) == 1 and r['hints'][0]['chapters'] == [1, 3, 5]


check("窗口内超两次：近5章第3次时间领起被提示", repeat_within_window)


def exactly_twice_no_hint():
    with tempfile.TemporaryDirectory() as td:
        root = make_project(td, {1: TIME_WD, 2: ACTION, 3: DIALOG, 4: ACTION})
        r = opening.scan(root, 5, TIME_DAY)
        return r['hints'] == [] and r['time_chapters'] == [1, 5]


check("窗口内恰两次：不提示（报警线为超过两次）", exactly_twice_no_hint)


def no_repeat():
    with tempfile.TemporaryDirectory() as td:
        root = make_project(td, {1: ACTION, 2: DIALOG, 3: ACTION, 4: DIALOG})
        r = opening.scan(root, 5, TIME_WD)
        return r['hints'] == [] and r['time_chapters'] == [5]


check("窗口内首次时间领起不提示", no_repeat)


def repeat_outside_window():
    with tempfile.TemporaryDirectory() as td:
        root = make_project(td, {1: TIME_WD, 2: ACTION, 3: DIALOG, 4: ACTION, 5: DIALOG})
        r = opening.scan(root, 6, TIME_DAY)
        return r['hints'] == []


check("窗口外重复：相隔5章的时间领起不提示", repeat_outside_window)


def current_not_time():
    with tempfile.TemporaryDirectory() as td:
        root = make_project(td, {1: TIME_WD, 2: TIME_DAY, 3: ACTION, 4: DIALOG})
        r = opening.scan(root, 5, ACTION)
        return r['hints'] == []


check("本章非时间领起：旧章再多也不提示本章", current_not_time)


def cli_book():
    with tempfile.TemporaryDirectory() as td:
        root = make_project(td, {1: TIME_WD, 2: ACTION, 3: TIME_DAY})
        r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'opening_scan.py'),
                            '--book', str(root / 'chapters' / 'vol01')],
                           capture_output=True, text=True)
        return r.returncode == 0 and '时间领起2章' in r.stdout and '周X领起1章' in r.stdout


check("CLI整卷回测：计数与周X分项正确", cli_book)

failed = 0
for name, ok, detail in tests:
    print(('PASS' if ok else 'FAIL') + '｜' + name + (('｜' + detail) if detail else ''))
    failed += not ok
print(f'章首轮换探测测试：{len(tests) - failed}/{len(tests)} 通过；失败 {failed}')
sys.exit(1 if failed else 0)
