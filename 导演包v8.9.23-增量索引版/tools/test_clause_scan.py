#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_clause_scan —— v8.9.22 子句复读探测回归锁。

口径：子句级（按标点切）＋rapidfuzz 阈值 85 跨章并案；段级/整句级
已实测抓不全（占比稀释、整句相似度仅 39–77）。只提示不拦截；无
rapidfuzz 降级逐字精确并案不抛栈；首章无历史自动跳过；预检挂载
命中发 CLAUSE_REPEAT_HINT 且不拦发布。
"""
import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
spec = importlib.util.spec_from_file_location('clause_scan', TOOLS / 'clause_scan.py')
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

fails = []
total = [0]


def check(name, cond, extra=""):
    total[0] += 1
    print(("PASS " if cond else "FAIL ") + name + (f"｜{extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


PATROL_1 = ('清晨六点半，仓库的灯刚全亮。他绕着仓库走了一圈：后门插销好好的，'
            '窗户关严了，铁柜的锁拽了拽，结实。他回到门口坐下。')
PATROL_2 = ('他起来把外套抖开穿上，绕着仓库走了一圈：后门插销好好的，'
            '铁柜的锁拽了拽，结实。走完这一圈，他坐回纸箱上。')
PATROL_3 = ('回到仓库，他先绕着仓库走了一圈：后门插销插好，窗户关严，'
            '铁柜的锁拽了拽，结实。他把烟盒掏出来。')

# 1) 阳性：巡仓式变体子句跨 3 章必须并案
r = cs.scan_texts([('ch0001.md', PATROL_1), ('ch0002.md', PATROL_2), ('ch0003.md', PATROL_3)])
patrol = [c for c in r['cases'] if '绕着仓库走了一圈' in c['representative']
          or any('绕着仓库走了一圈' in v for v in c['variants'])]
check("巡仓变体跨3章并案", len(patrol) == 1 and patrol[0]['chapters'] == 3, str(r['cases']))

# 2) 阴性：互不相关文本零案
r = cs.scan_texts([('ch0001.md', '海边的渔船清晨出港，渔民把网撒进浪花里，收获满舱银光。'),
                   ('ch0002.md', '法庭上律师提交了新的证据，法官敲下法槌，宣布休庭三日再审。')])
check("无复读文本零案", r['cases'] == [], str(r['cases']))

# 3) 同章内重复不并案（只管跨章）
r = cs.scan_texts([('ch0001.md', '他绕着仓库走了一圈，回到门口。他又绕着仓库走了一圈，还是回到门口。'),
                   ('ch0002.md', '镇上新开了一家面馆，门口排起了长队，老板忙得满头大汗。')])
check("同章重复不并案", r['cases'] == [], str(r['cases']))

# 4) 降级精确模式（fuzz=None）：逐字案能抓、变体案不并、不抛栈
clauses = []
for name, text in [('ch0001.md', '他把门关上，转身离开。屋里的人都松了口气。'),
                   ('ch0002.md', '他把门关上，转身离开。走廊尽头传来脚步声。'),
                   ('ch0003.md', '她轻轻把门带上，慢慢走开。楼道里安安静静。')]:
    clauses.extend(cs.extract_clauses(text, name))
cases = cs.cluster_cases(clauses, None)
exact = [c for c in cases if c['representative'] == '他把门关上']
check("降级精确并案抓逐字案", len(exact) == 1 and exact[0]['chapters'] == 2, str(cases))
check("降级模式不并变体案", all('把门带上' not in v for c in cases for v in c['variants']), str(cases))

# 5) 降级 CLI：DIRECTOR_EXTRAS_DISABLE=1 时不抛栈、打降级行、逐字案在列
with tempfile.TemporaryDirectory() as td:
    book = Path(td)
    (book / 'ch0001.md').write_text('# 第0001章\n他把门关上，转身离开。屋里的人都松了口气。\n', encoding='utf-8')
    (book / 'ch0002.md').write_text('# 第0002章\n他把门关上，转身离开。走廊尽头传来脚步声。\n', encoding='utf-8')
    env = dict(os.environ)
    env['DIRECTOR_EXTRAS_DISABLE'] = '1'
    p = subprocess.run([sys.executable, str(TOOLS / 'clause_scan.py'), '--book', td],
                       capture_output=True, text=True, env=env)
    out = p.stdout + p.stderr
    check("无库 CLI 降级不抛栈", p.returncode == 0 and 'Traceback' not in out
          and 'CLAUSE_SCAN_EXACT' in p.stdout and '共1案' in p.stdout, out[:200])

# 6) scan_chapter 首章无历史自动跳过
with tempfile.TemporaryDirectory() as td:
    r = cs.scan_chapter(Path(td), 1, PATROL_1)
    check("首章无历史跳过", r['cases'] == [] and r.get('skipped'), str(r))

# 7) scan_chapter 单章对历史：只报涉及本章的案
with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    pub = root / 'chapters' / 'vol01'
    pub.mkdir(parents=True)
    (pub / 'ch0001.md').write_text('# 第0001章 夜班\n' + PATROL_1 + '\n', encoding='utf-8')
    r = cs.scan_chapter(root, 2, PATROL_3)
    mine = [c for c in r['cases'] if 'ch0002.md' in c['files']]
    check("单章对历史命中本章案", len(mine) >= 1 and not r.get('skipped'), str(r['cases']))

# 8) 预检挂载冒烟：小项目跑 releasecheck prepublish，HINT 出现且不拦
CARD = """# 单章执行卡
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
- 未解决缺口/阻塞：无
"""

LINT_OK = '【字数】300\n【汇总】A类0｜B类超限0项｜结构超限0项｜感知未过0句\n'


def _load(name, fn):
    s = importlib.util.spec_from_file_location(name, TOOLS / fn)
    m = importlib.util.module_from_spec(s)
    sys.modules[name] = m
    s.loader.exec_module(m)
    return m


def smoke():
    release = _load('clause_test_releasecheck', 'releasecheck.py')
    ledger = _load('clause_test_ledger', 'ledger.py')
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / 'novel'
        root.mkdir()
        (root / 'pack').mkdir()
        (root / 'pack' / '导演包.md').write_bytes((ROOT / 'rules' / 'v7.6s-完整规则.md').read_bytes())
        (root / 'draft').mkdir()
        card1 = root / 'draft' / 'ch0001.card.md'
        card1.write_text(CARD, encoding='utf-8')
        draft1 = root / 'draft' / 'ch0001.md'
        draft1.write_text('# 第0001章 夜班\n' + PATROL_1 + '他把烟盒掏出来，看了一眼手机。\n',
                          encoding='utf-8')
        ledger.init_project(root, baseline_state={
            'world_model': {'schema': 'ulf-world-v1',
                            'tracked_dimensions': ['spatial', 'knowledge', 'memory', 'relationships', 'causality'],
                            'tracked_characters': ['hero'], 'strict_spatial': True},
            'characters': {'hero': {'location': {'place_id': 'gate', 'certainty': 'known'},
                                    'knowledge': {}, 'memory': {}}},
            'locations': {'gate': {'name': '公司门口', 'zones': [], 'connections': {}}},
            'items': {}, 'relationships': {}, 'timeline': {'world_clock': {'tick': 0}},
            'world_facts': {}, 'test': {'baseline': 'release-flow'}})
        chg = root / 'ledger' / 'ulf' / 'changes' / 'ch0001.json'
        doc = ledger.read_json(chg)
        doc['no_change_reason'] = '本测试章节没有额外状态变化，验证发布流程。'
        doc['checked_dimensions'] = ['spatial', 'knowledge', 'memory', 'relationships', 'causality']
        ledger.write_json(chg, doc)
        ledger.preflight(root, 1, draft1, card1, volume=1)
        final = root / 'chapters' / 'vol01' / 'ch0001.md'
        final.parent.mkdir(parents=True)
        final.write_bytes(draft1.read_bytes())
        ledger.finalize(root, 1)
        card2 = root / 'draft' / 'ch0002.card.md'
        card2.write_text(CARD.replace('第0001章', '第0002章'), encoding='utf-8')
        draft2 = root / 'draft' / 'ch0002.md'
        draft2.write_text('# 第0002章 夜班\n' + PATROL_3 + '\n', encoding='utf-8')
        chg2 = root / 'ledger' / 'ulf' / 'changes' / 'ch0002.json'
        if chg2.is_file():
            doc = ledger.read_json(chg2)
            if not doc.get('events') and not doc.get('no_change_reason'):
                doc['no_change_reason'] = '本测试章节没有额外状态变化，验证发布流程。'
                doc['checked_dimensions'] = ['spatial', 'knowledge', 'memory', 'relationships', 'causality']
                ledger.write_json(chg2, doc)

        def stub(command, cwd=None):
            if any(str(x).endswith('lint.py') for x in command):
                return 0, LINT_OK, ''
            stage = Path(command[command.index('--root') + 1])
            (stage / 'log').mkdir(exist_ok=True)
            gate = ('步数账：✓ 链条连续（1拍）\n感知：登记0条，断言通过0，未过0\n'
                    '机检：断言共3项，未过0项\n附录1：速查卡与本包版本✓ 一致（v7.6s 生成）\n')
            (stage / 'log' / '门禁_ch0002.md').write_text(gate, encoding='utf-8')
            return 0, 'ch0002 门禁已生成：未过0项\n', ''

        old = release.run_cmd
        release.run_cmd = stub
        buf = io.StringIO()
        try:
            a = SimpleNamespace(root=str(root), card=str(card2), draft=str(draft2), chapter=2,
                                volume=1, floor=1, ceil=1000, pack=None, urban=False,
                                underfloor_approved=False, deviation_ref='')
            with contextlib.redirect_stdout(buf):
                release.prepublish(a)
        finally:
            release.run_cmd = old
        return 'CLAUSE_REPEAT_HINT' in buf.getvalue() and '绕着仓库走了一圈' in buf.getvalue()


try:
    smoke_ok = smoke()
except SystemExit as e:
    smoke_ok = False
    print('冒烟 SystemExit：', e)
except Exception as e:
    smoke_ok = False
    print('冒烟异常：', type(e).__name__, e)
check("预检挂载 HINT 出现且不拦发布", smoke_ok)

print(f"\n{total[0] - len(fails)}/{total[0]} 项通过" if not fails else f"\n失败：{fails}")
sys.exit(1 if fails else 0)
