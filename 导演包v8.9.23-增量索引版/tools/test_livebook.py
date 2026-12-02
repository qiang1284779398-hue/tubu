#!/usr/bin/env python3
"""v8.9.2 活账自更新测试：周期裁决/升降级阶梯/防误降/立账验收/级别执行/改稿修订/全账重跑/周期门禁。"""
import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger
import livebook

DIMS = ['spatial', 'knowledge', 'memory', 'relationships', 'causality']
RESULTS = []


def check(name, fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        RESULTS.append((name, False, f'{type(exc).__name__}: {exc}'))
    else:
        RESULTS.append((name, True, ''))


def write_json(path: Path, value) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
    return path


def obs(label='空间步数对不上', desc='茶水间步数三章三个数，跨章复用地点没有钉死距离',
        chapter=3, anchor='他走到茶水间一共五步'):
    return [{'label': label, 'desc': desc,
             'evidence': [{'chapter': chapter, 'anchor': anchor}]}]


def verdict(decision='keep_observing', **kw):
    base = {'decision': decision, 'note': '证据不足先继续观察一个周期'}
    base.update(kw)
    return base


def run_cycle(root, cycle_no, observations, verdicts, hits=None, revisions=None):
    obs_file = write_json(root / f'_obs{cycle_no}.json', observations)
    filing = {'cycle': cycle_no, 'hits': hits or {}, 'verdicts': verdicts}
    if revisions is not None:
        filing['revisions'] = revisions
    filing_file = write_json(root / f'_filing{cycle_no}.json', filing)
    return livebook.file_cycle(root, obs_file, filing_file)


def level(root, key):
    return livebook.level_of(root, key)


def expect_livebook_error(fn, needle):
    try:
        fn()
    except livebook.LivebookError as exc:
        assert needle in str(exc), f'报错未含{needle!r}：{exc}'
        return
    raise AssertionError(f'应当拦截但放行了（期望报错含{needle!r}）')


# ---------- 第一层：纯登记册（无ULF项目） ----------

def t_cycle1_first_cycle_exemption():
    root = Path(tempfile.mkdtemp())
    livebook.init_livebook(root)
    report = run_cycle(root, 1, obs(), {'new:0': verdict()},
                       hits={'open_items': {'blocks': 0, 'hints': 0, 'opportunities': 5}})
    assert report['observations_added'] == 1
    assert level(root, 'open_items') == 'block'  # 首周期豁免，不降级
    transitions = {t['ledger']: t for t in report['transitions']}
    assert '豁免' in transitions['open_items']['reason']


def t_ladder_down_and_up():
    root = Path(tempfile.mkdtemp())
    livebook.init_livebook(root)
    run_cycle(root, 1, [], {}, hits={})
    run_cycle(root, 2, [], {}, hits={'open_items': {'blocks': 0, 'hints': 0, 'opportunities': 5},
                                     'deadlines': {'blocks': 0, 'hints': 0, 'opportunities': 0}})
    assert level(root, 'open_items') == 'hint'       # 零命中+有机会 → 降一级
    assert level(root, 'deadlines') == 'block'       # 零命中+无机会 → 无样本不降
    run_cycle(root, 3, [], {}, hits={'open_items': {'blocks': 0, 'hints': 0, 'opportunities': 5}})
    assert level(root, 'open_items') == 'observe'    # 再降一级
    run_cycle(root, 4, [], {}, hits={'open_items': {'blocks': 1, 'hints': 0, 'opportunities': 5}})
    assert level(root, 'open_items') == 'block'      # 命中真错 → 立即升回


def t_verdict_enforcement_and_fulfill():
    root = Path(tempfile.mkdtemp())
    livebook.init_livebook(root)
    expect_livebook_error(
        lambda: run_cycle(root, 1, obs(), {'new:0': verdict('new_ledger', target_ledger='步数账')}),
        '三问')
    expect_livebook_error(lambda: run_cycle(root, 1, obs(), {}), '裁决')
    expect_livebook_error(lambda: run_cycle(root, 2, [], {}), 'cycle必须是1')
    good = verdict('new_ledger', target_ledger='未结项账',
                   three_questions={'itemizable': True, 'anchorable': True, 'rule_writable': True})
    run_cycle(root, 1, obs(), {'new:0': good})
    registry = livebook.load_registry(root)
    builds = livebook.pending_builds(registry)
    assert len(builds) == 1 and builds[0]['target_ledger'] == '未结项账'
    livebook.fulfill(root, 'obs-0001', 'open_items')
    registry = livebook.load_registry(root)
    assert livebook.pending_builds(registry) == []
    assert registry['observations'][0]['status'] == 'built'


def t_registry_tamper_breaks_chain():
    root = Path(tempfile.mkdtemp())
    livebook.init_livebook(root)
    run_cycle(root, 1, obs(), {'new:0': verdict()})
    path = livebook.registry_path(root)
    data = json.loads(path.read_text(encoding='utf-8'))
    data['observations'][0]['desc'] = '被人改掉的问题描述文本'
    path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    expect_livebook_error(lambda: livebook.load_registry(root), '哈希链断裂')


def t_gate_function_level():
    root = Path(tempfile.mkdtemp())
    livebook.init_livebook(root)
    assert livebook.cycle_gate_check(root, 21) is not None  # 无证书 → 阻塞说明
    run_cycle(root, 1, [], {})
    assert livebook.cycle_gate_check(root, 21) is None      # 证书有效 → 放行
    assert livebook.cycle_gate_check(root, 22) is None      # 非周期首章不查
    assert livebook.cycle_gate_check(root, 41) is not None  # 第2周期未复盘 → 阻塞


# ---------- 第二层：级别执行（逾期门禁分级） ----------

def baseline_open_items():
    return {
        'world_model': {'schema': 'ulf-world-v1', 'tracked_dimensions': DIMS,
                        'tracked_characters': ['hero'], 'strict_spatial': False,
                        'open_items_strict': True, 'deadlines_strict': False},
        'characters': {'hero': {'location': {'place_id': 'home', 'certainty': 'known'},
                                'knowledge': {}, 'memory': {}}},
        'items': {}, 'relationships': {}, 'debts': {},
        'tasks': {'deposit1': {'status': 'open', 'opened_chapter': 1, 'due_chapter': 2}},
        'plot_threads': {},
        'locations': {'home': {'name': '家', 'zones': [], 'connections': {}}},
        'timeline': {'world_clock': {'tick': 0}}, 'world_facts': {}}


def empty_doc(chapter):
    return {'schema': 'ulf-events-v2', 'chapter': chapter,
            'no_change_reason': '本章经核查确无状态变化发生',
            'view_change_reason': '', 'checked_dimensions': DIMS, 'events': []}


def t_overdue_respects_levels():
    state = baseline_open_items()
    doc = empty_doc(3)
    warnings = []
    ledger.validate_and_apply_events(state, doc, 3, '本章正文没有变化。', set(),
                                     derive_auto_before=True,
                                     livebook_levels={'open_items': {'level': 'hint'}},
                                     livebook_warnings=warnings)
    assert len(warnings) == 1 and 'deposit1' in warnings[0]  # 降级：不拦，但逐条报告
    try:
        ledger.validate_and_apply_events(state, empty_doc(3), 3, '本章正文没有变化。', set(),
                                         derive_auto_before=True,
                                         livebook_levels={'open_items': {'level': 'block'}},
                                         livebook_warnings=[])
    except ledger.LedgerError as exc:
        assert '活账逾期未结' in str(exc)
    else:
        raise AssertionError('block级别应当拦截逾期')


# ---------- 第三层：真实ULF项目（改稿修订＋全账重跑＋门禁） ----------

def baseline_plain():
    base = baseline_open_items()
    base['world_model']['open_items_strict'] = False
    base['tasks'] = {}
    return base


def publish(root, chapter, text):
    draft = root / 'draft' / f'ch{chapter:04d}.md'
    card = root / 'draft' / f'ch{chapter:04d}.card.md'
    draft.parent.mkdir(parents=True, exist_ok=True)
    draft.write_text(text, encoding='utf-8')
    card.write_text('单章卡占位内容用于测试发布链', encoding='utf-8')
    changes = root / 'ledger' / 'ulf' / 'changes' / f'ch{chapter:04d}.json'
    write_json(changes, empty_doc(chapter))
    ledger.preflight(root, chapter, draft, card, volume=1)
    published = root / 'chapters' / 'vol01' / f'ch{chapter:04d}.md'
    published.parent.mkdir(parents=True, exist_ok=True)
    published.write_text(text, encoding='utf-8')
    ledger.finalize(root, chapter)
    return published


def t_revision_and_recheck_end_to_end():
    old_len = livebook.CYCLE_LEN
    livebook.CYCLE_LEN = 2
    try:
        root = Path(tempfile.mkdtemp())
        ledger.init_project(root, 0, baseline_plain())
        livebook.init_livebook(root)
        publish(root, 1, '第一章正文，主角在家中醒来，窗外下着小雨。')
        published2 = publish(root, 2, '第二章正文，他走到茶水间，一共二十二步，顺手接了杯水。')
        assert livebook.cycle_gate_check(root, 3) is not None  # 未复盘不得开第3章
        commit = json.loads((root / 'ledger' / 'ulf' / 'commits' / 'ch0002.json')
                            .read_text(encoding='utf-8'))
        old_hash = commit['chapter_hash']
        revised_text = '第二章正文，他走到茶水间，一共五步，顺手接了杯水。'
        published2.write_text(revised_text, encoding='utf-8')
        new_hash = hashlib.sha256(revised_text.encode('utf-8')).hexdigest()
        observations = [{'label': '空间步数跨章不一致',
                         'desc': '茶水间步数与前文钉死的距离对不上，通读时发现',
                         'evidence': [{'chapter': 2, 'anchor': '他走到茶水间，一共五步'}]}]
        revisions = [{'chapter': 2, 'old_sha256': old_hash, 'new_sha256': new_hash,
                      'fixes': ['new:0'], 'summary': '茶水间步数按空间表改回五步'}]
        report = run_cycle(root, 1, observations,
                           {'new:0': verdict('checklist', note='步数已改稿，列入空间审查清单')},
                           revisions=revisions)
        assert report['revisions'] == 1
        assert report['recheck']['replay'].startswith('PASS')
        assert livebook.cycle_gate_check(root, 3) is None  # 证书齐全，放行第3章
        replay = ledger.load_and_replay(root, check_live_views=False)
        assert replay['chapter'] == 2  # 修订稿按修订记录受验，重放通过
        # 无修订记录的静默改稿仍然被抓
        published1 = root / 'chapters' / 'vol01' / 'ch0001.md'
        published1.write_text('第一章正文，被人偷偷改掉的内容。', encoding='utf-8')
        try:
            ledger.load_and_replay(root, check_live_views=False)
        except ledger.LedgerError as exc:
            assert '哈希不一致' in str(exc)
        else:
            raise AssertionError('静默改稿应当被重放抓出')
        # 已修订的章改回原稿同样被抓（有修订只认最新修订哈希，防改稿被静默撤销）
        published1.write_text('第一章正文，主角在家中醒来，窗外下着小雨。', encoding='utf-8')
        published2.write_text('第二章正文，他走到茶水间，一共二十二步，顺手接了杯水。',
                              encoding='utf-8')
        try:
            ledger.load_and_replay(root, check_live_views=False)
        except ledger.LedgerError as exc:
            assert '哈希不一致' in str(exc)
        else:
            raise AssertionError('已修订章改回原稿应当被重放抓出')
        # 修订申报造假（旧哈希对不上提交）被拒
        expect_livebook_error(
            lambda: run_cycle(root, 2, [], {}, revisions=[
                {'chapter': 9, 'old_sha256': '0' * 64, 'new_sha256': '1' * 64,
                 'fixes': [], 'summary': '伪造的修订记录测试拦截'}]),
            'chapter必须在本周期')
    finally:
        livebook.CYCLE_LEN = old_len


def t_stop_loss_line():
    old_len = livebook.CYCLE_LEN
    livebook.CYCLE_LEN = 2
    try:
        # 负例：止损校验在落册前触发，不需要完整ULF项目。
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'novel'; root.mkdir()
            livebook.init_livebook(root)

            def file_with(**extra):
                obs_file = write_json(root / '_o.json', [])
                filing = {'cycle': 1, 'hits': {}, 'verdicts': {}, **extra}
                filing_file = write_json(root / '_f.json', filing)
                return lambda: livebook.file_cycle(root, obs_file, filing_file)

            expect_livebook_error(file_with(read_score=8.6), '同时填写')
            expect_livebook_error(file_with(read_score=7.5, revision_rounds=3), '不得超过2轮')
            expect_livebook_error(file_with(read_score=7.5, revision_rounds=2), '升级操作者裁决')
        # 正例：8.6一轮即过发证；7.5两轮带操作者裁决发证；证书均记分记轮次。
        for score, rounds, decision in (
                (8.6, 1, None), (7.5, 2, '操作者裁决：降线过，照常开下一周期')):
            with tempfile.TemporaryDirectory() as td:
                root = Path(td) / 'novel'; root.mkdir()
                ledger.init_project(root, baseline_state=baseline_plain())
                publish(root, 1, '第一章正文，清清爽爽的一章。')
                publish(root, 2, '第二章正文，清清爽爽的一章。')
                livebook.init_livebook(root)
                obs_file = write_json(root / '_o.json', [])
                filing = {'cycle': 1, 'hits': {}, 'verdicts': {},
                          'read_score': score, 'revision_rounds': rounds}
                if decision:
                    filing['operator_decision'] = decision
                filing_file = write_json(root / '_f.json', filing)
                livebook.file_cycle(root, obs_file, filing_file)
                cert = json.loads((livebook.livebook_dir(root) / 'cycles'
                                   / 'cycle0001.json').read_text(encoding='utf-8'))
                assert cert['read_score'] == score and cert['revision_rounds'] == rounds, cert
    finally:
        livebook.CYCLE_LEN = old_len


def main():
    check('首周期豁免降级', t_cycle1_first_cycle_exemption)
    check('修订止损线：8.5即过/两轮8.0过/超轮次与低分无裁决拦截', t_stop_loss_line)
    check('阶梯：降级两级、无样本不降、命中升回', t_ladder_down_and_up)
    check('裁决强制：三问/全覆盖/周期序号＋立账兑现', t_verdict_enforcement_and_fulfill)
    check('登记册篡改断链', t_registry_tamper_breaks_chain)
    check('周期门禁函数：无证阻塞、有证放行、非首章不查', t_gate_function_level)
    check('级别执行：逾期在hint级转报告、block级仍拦截', t_overdue_respects_levels)
    check('端到端：改稿修订入册＋全账重跑＋静默改稿被抓', t_revision_and_recheck_end_to_end)
    failed = 0
    for name, ok, detail in RESULTS:
        print(('PASS｜' if ok else 'FAIL｜') + name + (('｜' + detail) if detail else ''))
        failed += 0 if ok else 1
    print(f'活账自更新测试：{len(RESULTS) - failed}/{len(RESULTS)}通过；失败{failed}')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
