#!/usr/bin/env python3
"""v8.9.4 漏登记探测（差集）测试：金额抽取口径、差集判定、覆盖率、端到端。

口径：正文金额/实体出场（抽出集）vs 本章事件登记（登记集），差集＝候选。
只读提示、永不拦截；提及不出场也会进候选（由执行者签字），测试按此口径断言。
"""
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gap_scan
import ledger

RESULTS = []


def check(name, fn):
    try:
        ok = bool(fn()); detail = ''
    except Exception as exc:  # noqa: BLE001
        ok = False; detail = f'{type(exc).__name__}: {exc}'
    RESULTS.append((name, ok, detail))


STATE = {
    'characters': {'jianghui': {'name': '姜晦'}, 'wenjibai': {'name': '闻既白'}},
    'items': {'hook': {'name': '铁钩'}},
    'locations': {'dukou': {'name': '沉沙渡'}},
}


def t_amount_extraction():
    text = ('他卖了三百元，又收了2万元定金，零头450块钱抹掉。\n'
            '三天之后走了五步，第三章的事没人再提，一行十二人。\n'
            '那笔三万的账，是三万人的队伍讹传的。')
    values = [item['value'] for item in gap_scan.extract_amounts(text)]
    return values == [300.0, 20000.0, 450.0, 30000.0]


def t_registered_amounts_parse():
    events = [{'after': {'price': 300, 'note': '2万', 'nested': {'fee': '三百'}}}]
    values = gap_scan.registered_amounts(events)
    return 300.0 in values and 20000.0 in values and values.count(300.0) == 2


def _events():
    return [
        {'kind': 'movement', 'path': '/characters/jianghui/location',
         'after': {'place_id': 'dukou'}},
        {'kind': 'state', 'path': '/world_facts/sale1',
         'after': {'price': 300}},
    ]


def t_diff_core():
    text = ('姜晦站在沉沙渡边，手里攥着铁钩。\n'
            '闻既白递过来八百元，又说起那三百元的旧账。')
    result = gap_scan.scan_chapter(Path('/nonexistent'), 1, text, STATE, events=_events())
    unreg = [item['value'] for item in result['amounts']['unregistered']]
    uncovered = {item['id'] for item in result['entities']['uncovered']}
    return (unreg == [800.0] and uncovered == {'wenjibai', 'hook'}
            and result['coverage']['amounts'] == 0.5
            and result['entities']['covered'] == 2)


def t_relationship_participants_cover():
    events = _events() + [{'kind': 'relationship', 'path': '/relationships/r1',
                           'after': {'participants': ['jianghui', 'wenjibai']}}]
    text = '闻既白远远站着，没有说话。'
    result = gap_scan.scan_chapter(Path('/nonexistent'), 1, text, STATE, events=events)
    return result['entities']['uncovered'] == []


def t_empty_chapter_full_coverage_none():
    result = gap_scan.scan_chapter(Path('/nonexistent'), 1, '清清爽爽一章。',
                                   STATE, events=[])
    return result['coverage']['overall'] is None and result['amounts']['found'] == 0


DIMS = ['spatial', 'knowledge', 'memory', 'relationships', 'causality']


def _baseline():
    return {
        'world_model': {'schema': 'ulf-world-v1', 'tracked_dimensions': DIMS,
                        'tracked_characters': ['jianghui', 'wenjibai'],
                        'strict_spatial': True},
        'characters': {
            'jianghui': {'name': '姜晦', 'location': {'place_id': 'dukou', 'certainty': 'known'},
                         'knowledge': {}, 'memory': {}, 'persona': {}},
            'wenjibai': {'name': '闻既白', 'location': {'place_id': 'dukou', 'certainty': 'known'},
                         'knowledge': {}, 'memory': {}, 'persona': {}}},
        'items': {'hook': {'name': '铁钩', 'holder': 'jianghui',
                           'location': {'place_id': 'dukou', 'certainty': 'known'}}},
        'relationships': {}, 'debts': {}, 'tasks': {}, 'plot_threads': {},
        'locations': {'dukou': {'name': '沉沙渡', 'zones': [], 'connections': {}}},
        'timeline': {'world_clock': {'tick': 0}}, 'world_facts': {},
    }


def _publish_ch1(root: Path):
    (root / 'draft').mkdir()
    (root / 'chapters' / 'vol01').mkdir(parents=True)
    ledger.init_project(root, baseline_state=_baseline())
    draft = root / 'draft' / 'ch0001.md'
    card = root / 'draft' / 'ch0001.card.md'
    text = '姜晦站在沉沙渡边。'
    draft.write_text(text, encoding='utf-8')
    card.write_text('# 单章卡\n第0001章\n', encoding='utf-8')
    doc = {'schema': 'ulf-events-v2', 'chapter': 1, 'no_change_reason': '开篇建档，本章无状态变化',
           'view_change_reason': '', 'checked_dimensions': DIMS, 'events': []}
    changes = root / 'ledger' / 'ulf' / 'changes' / 'ch0001.json'
    changes.parent.mkdir(parents=True, exist_ok=True)
    import json as _json
    changes.write_text(_json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    ledger.preflight(root, 1, draft, card, volume=1)
    published = root / 'chapters' / 'vol01' / 'ch0001.md'
    published.write_text(text, encoding='utf-8')
    ledger.finalize(root, 1)


def t_end_to_end_cli():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / 'novel'
        root.mkdir()
        _publish_ch1(root)
        draft2 = root / 'draft' / 'ch0002.md'
        draft2.write_text('闻既白把铁钩卖了八百元，姜晦一句话没说。', encoding='utf-8')
        import json as _json
        doc2 = {'schema': 'ulf-events-v2', 'chapter': 2, 'no_change_reason': '',
                'view_change_reason': '', 'checked_dimensions': DIMS,
                'events': [{'id': 'ch0002-e001', 'op': 'set', 'kind': 'state',
                            'path': '/world_facts/note', 'after': {'seen': True},
                            'reason': '占位事件', 'before_auto': True,
                            'causality': {'mode': 'autonomous', 'caused_by': [],
                                          'explanation': '漏登记探测端到端测试占位。'},
                            'evidence': {'source': 'draft/ch0002.md',
                                         'anchor': '姜晦一句话没说'}}]}
        (root / 'ledger' / 'ulf' / 'changes' / 'ch0002.json').write_text(
            _json.dumps(doc2, ensure_ascii=False), encoding='utf-8')
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).with_name('gap_scan.py')),
             str(root), '2'], capture_output=True, text=True)
        out = proc.stdout
        return (proc.returncode == 0 and '金额未登记' in out and '八百元' in out
                and '实体出场未登记' in out and 'GAP_COVERAGE' in out)


def main():
    check('金额抽取：货币单位命中、序数/数量词排除', t_amount_extraction)
    check('已登记数额：数值与数值字符串都认', t_registered_amounts_parse)
    check('差集核心：未登记金额与未触及实体进候选、覆盖率正确', t_diff_core)
    check('关系事件参与者算触及', t_relationship_participants_cover)
    check('空章：覆盖率为空口径不报错', t_empty_chapter_full_coverage_none)
    check('端到端：真实ULF项目CLI跑通并报候选', t_end_to_end_cli)
    failed = 0
    for name, ok, detail in RESULTS:
        print(('PASS｜' if ok else 'FAIL｜') + name + (('｜' + detail) if detail else ''))
        failed += 0 if ok else 1
    print(f'漏登记探测测试：{len(RESULTS) - failed}/{len(RESULTS)}通过；失败{failed}')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
