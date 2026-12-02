#!/usr/bin/env python3
"""v8.9 事件起草测试：计划编译骨架、可推导字段自动补齐、锚点匹配与TODO分层。"""
import json
import tempfile
from pathlib import Path

import draft_events
import ledger

RESULTS = []
DIMS = ['spatial', 'knowledge', 'memory', 'relationships', 'causality']
RULES = {'version': 'v8.9-1',
         'caps': {'see_action': 2, 'see_content': 0, 'hear_action': 1,
                  'hear_content': 0, 'read_action': 0, 'read_content': 0},
         'ability_bonuses': {'far_sight': {'see_action': 3, 'see_content': 1},
                             'far_hearing': {'hear_action': 2, 'hear_content': 1}}}
TEXT = '# 第一章\n他走出家门，沿着小路往街口去。同伴站在街口，手里拿着铜钥匙。\n'


def check(name, fn):
    try:
        ok = bool(fn()); detail = ''
    except Exception as exc:
        ok = False; detail = f'{type(exc).__name__}: {exc}'
    RESULTS.append((name, ok, detail))


def baseline():
    return {
        'world_model': {'schema': 'ulf-world-v1', 'tracked_dimensions': DIMS,
                        'tracked_characters': ['hero', 'companion'], 'strict_spatial': True,
                        'perception_strict': True, 'perception_rules': RULES},
        'characters': {
            'hero': {'location': {'place_id': 'home', 'certainty': 'known'}, 'knowledge': {}, 'memory': {}},
            'companion': {'location': {'place_id': 'street', 'certainty': 'known'}, 'knowledge': {}, 'memory': {}}},
        'items': {}, 'relationships': {}, 'debts': {}, 'tasks': {}, 'plot_threads': {},
        'locations': {
            'home': {'name': '家', 'zones': [], 'connections': {'street': True}},
            'street': {'name': '街口', 'zones': [], 'connections': {'home': True}}},
        'timeline': {'world_clock': {'tick': 0}}, 'world_facts': {},
    }


def plan(second_hint='拿着铜钥匙'):
    return {'schema': 'ulf-chapter-plan-v1', 'chapter': 1, 'view_change_reason': '', 'events': [
        {'kind': 'movement', 'path': '/characters/hero/location',
         'after': {'place_id': 'street', 'certainty': 'known'},
         'reason': '主角出门去街口等人', 'anchor_hint': '走出家门', 'caused_by_index': None,
         'explanation': '开场建立位置：主角按约出门，独立起因，无先行事件。'},
        {'kind': 'knowledge', 'path': '/characters/hero/knowledge/fact_key',
         'after': {'claim': '同伴手里拿着铜钥匙', 'source_type': 'observation',
                   'source_ref': '亲眼看见',
                   'perception': {'channel': 'see', 'granularity': 'content'},
                   'target_character_id': 'companion'},
         'reason': '主角到街口后看见同伴手中的钥匙', 'anchor_hint': second_hint,
         'caused_by_index': 0,
         'explanation': '主角移动到街口后才具备观察位置，由前一移动事件引起。'}]}


def setup(td):
    root = Path(td) / 'novel'
    root.mkdir()
    (root / 'draft').mkdir()
    (root / 'chapters' / 'vol01').mkdir(parents=True)
    ledger.init_project(root, baseline_state=baseline())
    draft = root / 'draft' / 'ch0001.md'
    card = root / 'draft' / 'ch0001.card.md'
    draft.write_text(TEXT, encoding='utf-8')
    card.write_text('# 单章卡\n第0001章\n', encoding='utf-8')
    return root, draft, card


def full_flow():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card = setup(td)
        plan_path = root / 'draft' / 'plan.json'
        plan_path.write_text(json.dumps(plan(), ensure_ascii=False), encoding='utf-8')
        report = draft_events.draft(root, 1, plan_path, draft)
        if report['events'] != 2 or report['anchors_matched'] != 2 or report['todos']:
            return False
        doc = json.loads((root / 'ledger' / 'ulf' / 'changes' / 'ch0001.json').read_text(encoding='utf-8'))
        e1, e2 = doc['events']
        if e1['id'] != 'ch0001-e001' or e2['id'] != 'ch0001-e002':
            return False
        if e1.get('before_auto') is not True or e2.get('before_auto') is not True:
            return False
        # 可推导字段：观察来源自指与学习章号已自动补齐
        if e2['after'].get('source_event_id') != 'ch0001-e002':
            return False
        if e2['after'].get('learned_chapter') != 1:
            return False
        if e2['causality'].get('caused_by') != ['ch0001-e001']:
            return False
        if '拿着铜钥匙' not in e2['evidence']['anchor']:
            return False
        # 起草结果直接过 ULF 预检（含感知账）
        result = ledger.preflight(root, 1, draft, card, volume=1)
        return result['consistency'] == 'PASS' and result.get('perception_records') == 1


def todo_flow():
    with tempfile.TemporaryDirectory() as td:
        root, draft, _card = setup(td)
        plan_path = root / 'draft' / 'plan.json'
        plan_path.write_text(json.dumps(plan(second_hint='正文里根本没有的句子'), ensure_ascii=False),
                             encoding='utf-8')
        report = draft_events.draft(root, 1, plan_path, draft)
        if len(report['todos']) != 1 or report['anchors_matched'] != 1:
            return False
        doc = json.loads((root / 'ledger' / 'ulf' / 'changes' / 'ch0001.json').read_text(encoding='utf-8'))
        return doc['events'][1]['evidence']['anchor'].startswith('TODO锚点未匹配')


def overwrite_guard():
    with tempfile.TemporaryDirectory() as td:
        root, draft, _card = setup(td)
        plan_path = root / 'draft' / 'plan.json'
        plan_path.write_text(json.dumps(plan(), ensure_ascii=False), encoding='utf-8')
        draft_events.draft(root, 1, plan_path, draft)
        try:
            draft_events.draft(root, 1, plan_path, draft)
            return False
        except draft_events.DraftError:
            return True


check('计划编译全流程：骨架/自指/因果自动生成且直接过预检', full_flow)
check('锚点未匹配标为TODO待人工（分层审核）', todo_flow)
check('已有事件的事件文件拒绝覆盖', overwrite_guard)

failed = 0
for name, ok, detail in RESULTS:
    print(('PASS' if ok else 'FAIL') + '｜' + name + (('｜' + detail) if detail else ''))
    failed += not ok
print(f'事件文件减负测试：{len(RESULTS) - failed}/{len(RESULTS)}通过；失败{failed}')
raise SystemExit(1 if failed else 0)
