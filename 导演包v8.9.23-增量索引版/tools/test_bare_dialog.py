#!/usr/bin/env python3
"""裸对白探测（tools/bare_dialog.py，v8.9.6）回归测试。"""
from pathlib import Path
import importlib.util
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('v896_bare_tested', ROOT / 'tools' / 'bare_dialog.py')
bare = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = bare
spec.loader.exec_module(bare)

BASE = """第一章 渡口
老周把船绳系在桩子上，抬头看了一眼天色。
“你来了。”他说。
码头上堆着昨夜卸下的货，麻袋摞得比人还高。
“坐吧，茶在壶里。”老周指了指棚子。
风从江面吹过来，带着水汽和柴油味。
他把账本摊在桌上，一页一页翻给来人看。
"""


def kinds(text):
    return [c['kind'] for c in bare.scan_text(text)]


tests = []


def check(n, fn):
    try:
        ok = bool(fn())
        detail = ''
    except Exception as e:
        ok = False
        detail = f'{type(e).__name__}: {e}'
    tests.append((n, ok, detail))


check("负控：全引号对白＋干净叙述无候选",
      lambda: kinds(BASE) == [])
check("形态A：交代＋冒号引出无引号被报",
      lambda: '引出无引号' in kinds(BASE + "临走时他交代：渡口的船夜里不要动。\n"))
check("形态A：说＋冒号引出无引号被报",
      lambda: '引出无引号' in kinds(BASE + "老周说：你来了，坐吧。\n"))
check("形态A负控：冒号后有引号不报",
      lambda: kinds(BASE + "老周说：“你来了，坐吧。”\n") == [])
check("形态B：逗号＋归属收尾无引号被报",
      lambda: kinds(BASE + "这批货今晚必须装完，老周说。\n你到底想怎么样，他问。\n").count('归属无引号') == 2)
check("形态B负控：无逗号的叙述收尾不报",
      lambda: kinds(BASE + "他把今天的事从头到尾说。\n") == [])
check("形态B负控：地＋归属（副词收尾）不报",
      lambda: kinds(BASE + "他想起母亲的话，心里默默地说。\n") == [])
check("形态B正控：段中句归属收尾被报",
      lambda: '归属无引号' in kinds(BASE + "他把门推开。你来了，他说。屋里没人应声。\n"))
# 《死频道》卷一实测挖出的误报型（叙述以说/问/道收尾），逐条钉死：
check("形态B负控：什么也没说（否定收尾）",
      lambda: kinds(BASE + "他摇摇头，什么也没说。\n") == [])
check("形态B负控：不愿意说（否定收尾）",
      lambda: kinds(BASE + "这活没有意思，他做了十六年，久到他不愿意说。\n") == [])
check("形态B负控：他早知道（知道的名词性道）",
      lambda: kinds(BASE + "凯恩也不去问他，问了也白问，他早知道。\n") == [])
check("形态B负控：划下第三道（量词性的道）",
      lambda: kinds(BASE + "看花眼了，他划下第三道。\n") == [])
check("形态B负控：什么也没问（否定收尾）",
      lambda: kinds(BASE + "老头看了一眼他这张表，又低头去对盒脊上的号，什么也没问。\n") == [])
check("形态A负控：据说＋冒号不报",
      lambda: kinds(BASE + "据说：他已经走了。\n") == [])
# 《死频道》卷一全卷实测第二轮挖出的误报型，逐条钉死：
check("形态B负控：浅浅一道（量词性的道）",
      lambda: kinds(BASE + "袖口的蓝，蹭在布面上，浅浅一道。\n") == [])
check("形态B负控：以备查问（公文收尾）",
      lambda: kinds(BASE + "底下还印着一行小字，请携带本席本年度工作记录，以备查问。\n") == [])
check("形态B负控：现在就说（时间副词收尾）",
      lambda: kinds(BASE + "他得告诉格雷，现在就说。\n") == [])
check("形态B负控：咕咕地叫（带地收尾）",
      lambda: kinds(BASE + "窗外是雾，雾里有鸽子落在窗台上，咕咕地叫。\n") == [])
check("负控：跨句长对白内的句子不报",
      lambda: kinds(BASE + "“这说明什么，你说。要是查不出来呢？”她问。\n") == [])
check("形态B正控：真实裸对白（死频道卷一第35章原型）",
      lambda: '归属无引号' in kinds(BASE + "还有一层，她说。\n"))
check("混合章：有引号对白时裸对白仍被报",
      lambda: '引出无引号' in kinds(BASE + "老周说：你来了，坐吧。\n"))


def cli():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / 'ch.md'
        p.write_text(BASE + "还有一层，她说。\n", encoding='utf-8')
        r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'bare_dialog.py'), str(p)],
                           capture_output=True, text=True)
        return r.returncode == 0 and 'BARE_DIALOG_HINT' in r.stdout and '归属无引号' in r.stdout


check("CLI单独运行可看全量候选", cli)

failed = 0
for name, ok, detail in tests:
    print(('PASS' if ok else 'FAIL') + '｜' + name + (('｜' + detail) if detail else ''))
    failed += not ok
print(f'裸对白探测测试：{len(tests) - failed}/{len(tests)} 通过；失败 {failed}')
sys.exit(1 if failed else 0)
