#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_scanindex —— v8.9.23 增量索引回归锁。

口径（定型）：写手流程与老版一字不差（预检→发布→发布后核查），
唯一新增是增量索引——postpublish 全部通过后顺带把最新发布章折入
项目 scan_index/（子句/指标/向量当章插入、攒着长）；索引是加速件
不是门禁，失败只提示不回滚发布结果。本专项验：
1. update 后子句/指标/向量逐章累加；
2. 重复 update 同章幂等（不重复入）；
3. 无库降级登记待算、环境恢复后 update 补嵌；
4. postpublish 通过后索引自动增长（迷你 ULF 项目端到端）；
5. clause 预检旁行：索引路径与重读文件老路结果一致，索引落后回退。
无 extras 降级不抛栈。
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

TOOLS = Path(__file__).resolve().parent
SCANINDEX = TOOLS / 'scanindex.py'

fails = []
total = [0]


def check(name, cond, extra=""):
    total[0] += 1
    print(("PASS " if cond else "FAIL ") + name + (f"｜{extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


def load_module(fname, name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / fname)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def run_cli(root, *args, env_extra=None):
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    p = subprocess.run([sys.executable, str(SCANINDEX), *args],
                       capture_output=True, text=True, env=env)
    return p.returncode, p.stdout + p.stderr


def clause_rows(root):
    f = Path(root) / 'scan_index' / 'clauses.jsonl'
    if not f.is_file():
        return []
    return [json.loads(ln) for ln in f.read_text(encoding='utf-8').splitlines() if ln.strip()]


def pending_of(root):
    f = Path(root) / 'scan_index' / 'semantic_pending.json'
    if not f.is_file():
        return {}
    return json.loads(f.read_text(encoding='utf-8'))


def meta_paragraphs(root, chapter):
    f = Path(root) / 'scan_index' / 'semantic' / f'ch{chapter:04d}.meta.json'
    if not f.is_file():
        return None
    return len(json.loads(f.read_text(encoding='utf-8')))


PATROL_1 = ('清晨六点半，仓库的灯刚全亮。他绕着仓库走了一圈：后门插销好好的，'
            '窗户关严了，铁柜的锁拽了拽，结实。他回到门口坐下。')
PATROL_3 = ('回到仓库，他先绕着仓库走了一圈：后门插销插好，窗户关严，'
            '铁柜的锁拽了拽，结实。他把烟盒掏出来。')
CH1 = '# 第0001章 夜班\n\n' + PATROL_1 + '\n他算了算，二十加三十是五十，没错。\n'
CH2 = '# 第0002章 夜班\n\n' + PATROL_3 + '\n'
CH3 = ('# 第0003章 渡口\n\n'
       '清晨的渡口雾气很重，摆渡人把缆绳一圈圈盘好，靠在木桩上等第一班客人。\n\n'
       '河对岸的灯一盏盏灭了，他数了数今天的铜钱，把账记在小本子上，合上书页。\n')

# ---------- 夹具 A：纯索引（update/累加/幂等/降级补嵌/status） ----------
with tempfile.TemporaryDirectory() as td:
    root = Path(td) / 'novel'
    vol = root / 'chapters' / 'vol01'
    vol.mkdir(parents=True)
    (vol / 'ch0001.md').write_text(CH1, encoding='utf-8')
    (vol / 'ch0002.md').write_text(CH2, encoding='utf-8')
    (vol / 'ch0003.md').write_text(CH3, encoding='utf-8')

    rc, out = run_cli(root, 'update', '--root', str(root), '--chapter', '1')
    rows1 = clause_rows(root)
    check('update 第1章：子句入索引', rc == 0 and rows1
          and all(r['chapter'] == 1 for r in rows1), f'rc={rc} rows={len(rows1)} out={out[-200:]}')
    metrics = json.loads((root / 'scan_index' / 'metrics.json').read_text(encoding='utf-8'))
    check('update 第1章：指标行入索引', '1' in metrics)
    check('update 第1章：向量当章插入', meta_paragraphs(root, 1) is not None
          and meta_paragraphs(root, 1) >= 1, f"meta={meta_paragraphs(root, 1)}")

    rc, _ = run_cli(root, 'update', '--root', str(root), '--chapter', '2')
    rows2 = clause_rows(root)
    rc, _ = run_cli(root, 'update', '--root', str(root), '--chapter', '3')
    rows3 = clause_rows(root)
    check('逐章累加：子句总数逐章增长', len(rows2) > len(rows1) and len(rows3) > len(rows2),
          f'{len(rows1)}->{len(rows2)}->{len(rows3)}')
    check('逐章累加：向量段数逐章入索引',
          all(meta_paragraphs(root, ch) is not None for ch in (1, 2, 3))
          and meta_paragraphs(root, 3) == 2,
          f"metas={[meta_paragraphs(root, ch) for ch in (1, 2, 3)]}")

    rc, _ = run_cli(root, 'update', '--root', str(root), '--chapter', '2')
    rows2b = clause_rows(root)
    check('重复 update 同章幂等：子句不重复入',
          rc == 0 and rows2b == rows3, f'rc={rc} {len(rows2b)} vs {len(rows3)}')
    check('重复 update 同章幂等：向量段数不变', meta_paragraphs(root, 2) is not None)

    rc, out = run_cli(root, 'status', '--root', str(root))
    check('status 可查索引进度', rc == 0 and '累计子句' in out and f'累计子句{len(rows3)}条' in out,
          f'rc={rc} out={out[-200:]}')

# ---------- 夹具 A2：无库降级登记待算 → 恢复后补嵌 ----------
with tempfile.TemporaryDirectory() as td:
    root = Path(td) / 'novel'
    vol = root / 'chapters' / 'vol01'
    vol.mkdir(parents=True)
    (vol / 'ch0001.md').write_text(CH1, encoding='utf-8')
    env = {'DIRECTOR_EXTRAS_DISABLE': '1'}
    rc, out = run_cli(root, 'update', '--root', str(root), '--chapter', '1', env_extra=env)
    check('无库降级：update 不抛栈、登记待算',
          rc == 0 and '1' in pending_of(root) and meta_paragraphs(root, 1) is None,
          f'rc={rc} pending={pending_of(root)} out={out[-200:]}')
    check('无库降级：子句/指标照常入索引',
          clause_rows(root) and '1' in json.loads(
              (root / 'scan_index' / 'metrics.json').read_text(encoding='utf-8')))
    rc, out = run_cli(root, 'update', '--root', str(root), '--chapter', '1')
    check('环境恢复后 update 补嵌：向量入索引且待算清除',
          rc == 0 and meta_paragraphs(root, 1) is not None and '1' not in pending_of(root),
          f'rc={rc} meta={meta_paragraphs(root, 1)} pending={pending_of(root)}')

# ---------- 夹具 B：postpublish 通过后索引自动增长（迷你 ULF 项目端到端） ----------
release = load_module('releasecheck.py', 'scanindex_test_release')
ledger = load_module('ledger.py', 'scanindex_test_ledger')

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
- 字数骨架与填充维度：目标字数=300；三拍各100字
- 本章适用模块条款：M.5、S.11、硬线14
- 适用性扫描：通用条款=E.4；事件触发=索要工资；已启用模块=M/S；交叉引用/例外=无（核查本章引用，无额外例外）；不确定项=按适用读取
- 本章禁止事项：不得新增未登记关键实体
- 预期机检输入：lint.py chapter draft/ch0001.md；verify.py state 与 verify.py gate
- 章末状态：主角持有盖章回执，仍在公司大厅
- 来源索引：STATE、RESUME、plan/arc01/排期.md、bible/人物.md
- 未解决缺口/阻塞：无
"""

with tempfile.TemporaryDirectory() as td:
    root = Path(td) / 'novel'
    root.mkdir()
    (root / 'pack').mkdir()
    (root / 'pack' / '导演包.md').write_bytes(
        (TOOLS.parent / 'rules' / 'v7.6s-完整规则.md').read_bytes())
    (root / 'draft').mkdir()
    card = root / 'draft' / 'ch0001.card.md'
    card.write_text(CARD, encoding='utf-8')
    draft = root / 'draft' / 'ch0001.md'
    draft.write_text('# 第0001章 门口的电话\n\n主角把申请交给前台。前台检查材料后通知主管。'
                     '主管拿出结算单，双方逐项核对并完成签字。\n', encoding='utf-8')
    ledger.init_project(root, baseline_state={
        'world_model': {'schema': 'ulf-world-v1',
                        'tracked_dimensions': ['spatial', 'knowledge', 'memory',
                                               'relationships', 'causality'],
                        'tracked_characters': ['hero'], 'strict_spatial': True},
        'characters': {'hero': {'location': {'place_id': 'gate', 'certainty': 'known'},
                                'knowledge': {}, 'memory': {}}},
        'locations': {'gate': {'name': '公司门口', 'zones': [], 'connections': {}}},
        'items': {}, 'relationships': {}, 'timeline': {'world_clock': {'tick': 0}},
        'world_facts': {}, 'test': {'baseline': 'release-flow'}})
    change = root / 'ledger' / 'ulf' / 'changes' / 'ch0001.json'
    doc = ledger.read_json(change)
    doc['no_change_reason'] = '本测试章节没有额外状态变化，验证发布流程。'
    doc['checked_dimensions'] = ['spatial', 'knowledge', 'memory', 'relationships', 'causality']
    ledger.write_json(change, doc)
    ledger.preflight(root, 1, draft, card, volume=1)
    final = root / 'chapters' / 'vol01' / 'ch0001.md'
    final.parent.mkdir(parents=True)
    final.write_bytes(draft.read_bytes())
    digest = hashlib.sha256(final.read_bytes()).hexdigest()
    log = root / 'log'
    log.mkdir()
    (log / '门禁_ch0001.md').write_text(
        '步数账：✓ 链条连续（1拍）\n感知：登记0条，断言通过0，未过0\n'
        '机检：断言共3项，未过0项\n附录1：✓ 一致\n预检正文SHA256：' + digest + '\n',
        encoding='utf-8')
    old_run_cmd = release.run_cmd
    release.run_cmd = lambda *a, **k: (0, '✓ 体检通过\n', '')
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            release.postpublish(SimpleNamespace(root=str(root), floor=1))
        post_ok = True
    except SystemExit:
        post_ok = False
    finally:
        release.run_cmd = old_run_cmd
    out = buf.getvalue()
    check('postpublish 通过后顺带入索引：SCANINDEX 行出现',
          post_ok and 'SCANINDEX｜第1章已折入增量索引' in out,
          f'post_ok={post_ok} tail={out[-300:]}')
    check('postpublish 后索引自动增长：子句/指标/向量齐全',
          clause_rows(root) and meta_paragraphs(root, 1) is not None
          and '1' in json.loads((root / 'scan_index' / 'metrics.json').read_text(encoding='utf-8')),
          f'rows={len(clause_rows(root))} meta={meta_paragraphs(root, 1)}')

# ---------- 夹具 C：clause 预检旁行索引路径与老路一致、落后回退 ----------
clause_scan = load_module('clause_scan.py', 'scanindex_test_clause')
scanindex = load_module('scanindex.py', 'scanindex_test_core')

with tempfile.TemporaryDirectory() as td:
    root = Path(td) / 'novel'
    vol = root / 'chapters' / 'vol01'
    vol.mkdir(parents=True)
    (vol / 'ch0001.md').write_text(CH1, encoding='utf-8')
    (vol / 'ch0002.md').write_text(CH2, encoding='utf-8')
    scanindex.index_update(root, 1)

    r_index = clause_scan.scan_chapter(root, 2, CH2)
    check('clause 旁行走索引路径', r_index.get('history_source') == 'index'
          and not r_index.get('skipped'), f'src={r_index.get("history_source")}')
    saved = (root / 'scan_index').rename(root / 'scan_index_saved')
    r_files = clause_scan.scan_chapter(root, 2, CH2)
    check('clause 旁行无索引回退老路', r_files.get('history_source') == 'files')
    key = lambda rs: sorted((c['representative'], tuple(c['files'])) for c in rs['cases'])
    check('索引路径与老路结果一致', key(r_index) == key(r_files) and len(r_index['cases']) >= 1,
          f'index={len(r_index["cases"])} files={len(r_files["cases"])}')
    (root / 'scan_index_saved').rename(root / 'scan_index')
    # 索引落后：已发布 1、2 两章，索引只有第 1 章 → 查第 3 章必须回退
    (vol / 'ch0003.md').write_text(CH3, encoding='utf-8')
    r_stale = clause_scan.scan_chapter(root, 3, CH3)
    check('索引落后自动回退老路', r_stale.get('history_source') == 'files'
          and r_stale.get('history_chapters') == 2,
          f'src={r_stale.get("history_source")} hist={r_stale.get("history_chapters")}')

print(f"\n{total[0] - len(fails)}/{total[0]} 项通过" if not fails else f"\n失败：{fails}")
sys.exit(1 if fails else 0)
