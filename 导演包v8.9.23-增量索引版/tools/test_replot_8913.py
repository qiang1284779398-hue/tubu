#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_replot_8913 —— v8.9.13 重排优先回归锁。

锁：补丁上限由 cardcheck 执法（同处补丁≥2 仍标补丁→报错；标重排无登记号
→报错；1 次补丁/已重排/无补丁账→放行）；新规入规则清单与触发标签；
重排登记模板存在；applicable 按预检标签能算出本条。
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('cc8913', ROOT / 'tools' / 'cardcheck.py')
cardcheck = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cardcheck
spec.loader.exec_module(cardcheck)

BASE = """# 单章执行卡
- 章号/标题：第0001章 门口的电话
- 视点/时间/地点：第三人称单视点｜上午｜公司门口
- 主角本章主动目标：拿到工资结算单
- 起始状态（位置/朝向/双手持有/伤势/疲劳）：主角站在公司门外，右手拿手机
- 视点人物已知/未知：已知工资被拖欠；未知老板是否会到场
- 本章必须发生的事件：主角当面索要结算单
- 允许动作/禁止结果/结束必须成立：允许协商和拒绝；不得凭空转账；结尾拿到盖章回执
- 到期P行：无到期行
- 关键道具状态链：无关键道具
- 步数账/场景路线：
  - 公司门口→公司门口｜0步
- 感知登记：无感知登记
- 节拍表（3–7拍）：
  - 拍1｜公司门口｜拿到结算单｜前台拒绝｜主角递交申请→被退回｜申请被退回｜OBS｜门口风声｜100
  - 拍2｜前台｜要求主管签字｜主管推诿｜主角打电话→主管到场｜主管到场｜FACT｜手机震动｜100
  - 拍3｜大厅｜拿到回执｜主管要求补材料｜主角补齐材料→盖章｜回执盖章｜FACT｜印泥气味｜100
- 字数骨架与填充维度：目标字数=300；三拍各100字
- 本章适用模块条款：M.5、S.11、硬线14
- 适用性扫描：通用条款=E.4；事件触发=索要工资；已启用模块=M/S；交叉引用/例外=无（核查本章引用，无额外例外）；不确定项=按适用读取
- 本章禁止事项：不得新增未登记关键实体
- 预期机检输入：lint.py chapter draft/ch0001.md；verify.py state 与 verify.py gate
- 章末状态：主角持有盖章回执，仍在公司大厅
- 来源索引：STATE、RESUME、plan/arc01/排期.md、bible/人物.md
{patch}
- 未解决缺口/阻塞：无
"""


def run(text):
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / 'card.md'
        p.write_text(text, encoding='utf-8')
        return cardcheck.run(p, 300, 300)[0]


def card(patch_block):
    return BASE.format(patch=patch_block)


fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"｜{extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


e = run(card(""))
check("无补丁账旧卡兼容", not any('补丁账' in x for x in e), str(e))
e = run(card("- 补丁账：无"))
check("补丁账写无放行", not any('补丁账' in x for x in e), str(e))
e = run(card("- 补丁账：\n  - 第3段｜1｜补丁｜无"))
check("1 次补丁放行", not any('补丁账' in x for x in e), str(e))
e = run(card("- 补丁账：\n  - 第3段｜2｜补丁｜无"))
check("2 次仍标补丁报错", any('补丁已达上限' in x for x in e), str(e))
e = run(card("- 补丁账：\n  - 第3段｜2｜重排｜log/重排_ch0001.md"))
check("已重排带登记号放行", not any('补丁账' in x for x in e), str(e))
e = run(card("- 补丁账：\n  - 第3段｜3｜重排｜无"))
check("重排无登记号报错", any('无登记号' in x for x in e), str(e))

man = json.loads((ROOT / '规则清单.json').read_text(encoding='utf-8'))
ids = [x['id'] for x in man['entries']]
check("规则清单含 replot-first", 'replot-first' in ids)
tags = json.loads((ROOT / '触发标签.json').read_text(encoding='utf-8'))['tags']
check("触发标签含 replot-first", tags.get('replot-first') == ['预检', '登记'])
check("重排登记模板存在", (ROOT / 'templates' / '重排登记.template.md').is_file())
r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'novelctl.py'), 'applicable', '--tags', '预检'],
                   capture_output=True, text=True)
check("applicable 预检含重排优先", '重排优先' in r.stdout, r.stdout[-200:])

print(f"\n{10 - len(fails)}/10 项通过" if not fails else f"\n失败：{fails}")
sys.exit(1 if fails else 0)
