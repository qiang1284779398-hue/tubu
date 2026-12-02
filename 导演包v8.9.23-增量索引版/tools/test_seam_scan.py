#!/usr/bin/env python3
"""接缝倒带探测（tools/seam_scan.py，v8.9.8）回归测试。"""
from pathlib import Path
import importlib.util
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('v898_seam_tested', ROOT / 'tools' / 'seam_scan.py')
seam = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = seam
spec.loader.exec_module(seam)

# 案例A型（窑洞案压缩版）：上章末已站起身、转身离开；下章开头守尸再站一次
PREV_A = ("刀疤还在地上抽搐，声音越来越弱。陈烬没有去管他。他慢慢站起身，"
          "用刀背拍了拍刀疤的脸。\n\n"
          "“你的气数，我收了。”陈烬说，“这窑洞，归我了。”\n\n"
          "他转身走向窑洞深处，背影在烛光下显得格外单薄。\n\n他知道，这只是个开始。\n")
CURR_A = ("刀疤不动了。\n\n"
          "陈烬靠在土墙上，听着那具身体里最后一声嗬嗬响完。\n\n"
          "他等了很久。等到刀疤的胸腔彻底不再起伏。然后他站起来，弯腰去摸刀疤的脖颈，没有脉搏。\n")
# 案例B型（夺注v6.5第一二章压缩版）：上章末手指合下去，下章开头近原文重述
PREV_B = ("兽刨完了第四回地，前蹄停住，头压到最低。\n\n"
          "谢孤灯的手指合了下去，扣向那四个字里最重的两个。\n")
CURR_B = ("气数二字不滑。\n\n"
          "谢孤灯的手指合下去，先触到的是分量。两个字像浸了水的铜钱串子，沉，凉。\n")
# 正常承接：上章末对话收尾，下章换场景新动作
PREV_C = "“名单我收到了。”格雷说完，把电话挂了。\n\n屋里静了几秒。\n"
CURR_C = "凯恩在档案处翻到第三格抽屉，指尖沾了一层灰。\n\n他把登记簿抽出来，吹了吹封面。\n"
# 有意回环：本章首带强回忆标记，动作重演也豁免
CURR_D = ("那一年，陈烬还小，窑洞里也是这样冷。\n\n"
          "他慢慢站起身，用刀背拍了拍刀疤的脸，那是他第一次杀人。\n")

tests = []


def check(n, fn):
    try:
        ok = bool(fn())
        detail = ''
    except Exception as e:
        ok = False
        detail = f'{type(e).__name__}: {e}'
    tests.append((n, ok, detail))


check("案例A：站起重演被抓（同名同动作或无名锚）",
      lambda: any(c['anchor'] == '站起' for c in seam.scan_pair(PREV_A, CURR_A, ['陈烬', '刀疤'])['candidates']))
check("案例B：近原文重述被抓（共享长原文）",
      lambda: any(c['kind'] == '句面重合' for c in seam.scan_pair(PREV_B, CURR_B, ['谢孤灯', '柳三钱'])['candidates']))
check("无名模式：案例B靠句面信号仍被抓",
      lambda: len(seam.scan_pair(PREV_B, CURR_B, [])['candidates']) >= 1)
check("正常承接：不误报",
      lambda: seam.scan_pair(PREV_C, CURR_C, ['格雷', '凯恩'])['candidates'] == [])
check("有意回环：强回忆标记豁免",
      lambda: seam.scan_pair(PREV_A, CURR_D, ['陈烬', '刀疤']).get('exempt') == 'flashback')
check("弱标记不豁免：睡梦里不算回忆标记",
      lambda: seam.scan_pair(PREV_A, CURR_A.replace('土墙上', '睡梦里醒来靠着的土墙上'),
                             ['陈烬', '刀疤']).get('exempt') is None)


def ambient_verb_no_hint():
    prev = "格雷回头看了一眼走廊，脚步没停。\n"
    curr = "凯恩回头应了一声，继续往楼下走。\n"
    return seam.scan_pair(prev, curr, ['格雷', '凯恩'])['candidates'] == []


check("日常动作（回头）跨章复现：无名锚不收，不误报", ambient_verb_no_hint)


def cli_pair():
    with tempfile.TemporaryDirectory() as td:
        p1 = Path(td) / 'a.md'
        p2 = Path(td) / 'b.md'
        p1.write_text(PREV_A, encoding='utf-8')
        p2.write_text(CURR_A, encoding='utf-8')
        r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'seam_scan.py'),
                            '--pair', str(p1), str(p2), '--names', '陈烬,刀疤'],
                           capture_output=True, text=True)
        return r.returncode == 0 and '动作重演' in r.stdout


check("CLI配对回测：案例A出候选", cli_pair)

failed = 0
for name, ok, detail in tests:
    print(('PASS' if ok else 'FAIL') + '｜' + name + (('｜' + detail) if detail else ''))
    failed += not ok
print(f'接缝倒带探测测试：{len(tests) - failed}/{len(tests)} 通过；失败 {failed}')
sys.exit(1 if failed else 0)
