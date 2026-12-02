#!/usr/bin/env python3
"""v8.9.3 注入实验：卡账同步三件——人设账、场景距离入账、建卡出生检查。

人设账：合法登记/有因解除放行；state直写、改mode、无因解除、空盯防词拦截。
场景距离：steps=0 的边在基线校验被拦；单章卡路线与地点图登记不符被对表抓出。
建卡出生检查：无出处、假锚句、出处章不早于建卡章、新地点不挂图、步数与图冲突、
人物主体未登记、复注册静默改值，全部拦截；合法建卡与带痕改卡放行；注册册篡改断链。
"""
import tempfile
from pathlib import Path

import cardbirth
import change_scan
import ledger
import livebook
import releasecheck

RESULTS = []


def check(name, fn):
    try:
        ok = bool(fn()); detail = ''
    except Exception as exc:
        ok = False; detail = f'{type(exc).__name__}: {exc}'
    RESULTS.append((name, ok, detail))


DIMS = ['spatial', 'knowledge', 'memory', 'relationships', 'causality']
TEXT = ('# 第一章\n周叙把酒杯推开，说自己从不喝酒。\n'
        '茶水间离他的工位只有几步。\n')


def baseline(steps=5):
    edge = {'enabled': True} if steps is None else {'enabled': True, 'steps': steps}
    return {
        'world_model': {'schema': 'ulf-world-v1', 'tracked_dimensions': DIMS,
                        'tracked_characters': ['hero'], 'strict_spatial': True},
        'characters': {'hero': {'name': '周叙',
                                'location': {'place_id': 'office', 'certainty': 'known'},
                                'knowledge': {}, 'memory': {}, 'persona': {}}},
        'items': {}, 'relationships': {}, 'debts': {}, 'tasks': {}, 'plot_threads': {},
        'locations': {
            'office': {'name': '办公室', 'zones': [], 'connections': {'tea_room': edge}},
            'tea_room': {'name': '茶水间', 'zones': [], 'connections': {'office': edge}}},
        'timeline': {'world_clock': {'tick': 0}}, 'world_facts': {},
    }


def caus():
    return {'mode': 'autonomous', 'caused_by': [],
            'explanation': '卡账同步注入实验：由人物卡建档与本章情节直接引起。'}


def persona_event(eid, after):
    return {'id': eid, 'op': 'set', 'kind': 'persona',
            'path': '/characters/hero/persona/no_alcohol',
            'after': after, 'reason': '人设账注入实验登记', 'causality': caus(),
            'evidence': {'anchor': '周叙把酒杯推开，说自己从不喝酒'}}


TABOO = {'desc': '滴酒不沾', 'mode': 'never',
         'behavior_terms': ['喝酒', '酒杯'], 'status': 'active'}


def run(events, **base_kwargs):
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / 'novel'
        root.mkdir()
        (root / 'draft').mkdir()
        (root / 'chapters' / 'vol01').mkdir(parents=True)
        ledger.init_project(root, baseline_state=baseline(**base_kwargs))
        draft = root / 'draft' / 'ch0001.md'
        card = root / 'draft' / 'ch0001.card.md'
        draft.write_text(TEXT, encoding='utf-8')
        card.write_text('# 单章卡\n第0001章\n', encoding='utf-8')
        for e in events:
            e['evidence']['source'] = 'draft/ch0001.md'
        doc = {'schema': 'ulf-events-v2', 'chapter': 1, 'no_change_reason': '',
               'view_change_reason': '', 'checked_dimensions': DIMS, 'events': events}
        ledger.write_json(root / 'ledger' / 'ulf' / 'changes' / 'ch0001.json', doc)
        try:
            ledger.preflight(root, 1, draft, card, volume=1)
            return True, ''
        except ledger.LedgerError as exc:
            return False, str(exc)


def expect_block(name, events, keyword, **kw):
    def fn():
        ok, err = run(events, **kw)
        return (not ok) and keyword in str(err)
    check(name, fn)


def expect_pass(name, events, **kw):
    def fn():
        ok, _ = run(events, **kw)
        return ok
    check(name, fn)


# ---- 人设账：事件层 ----
expect_pass('人设登记：禁忌条目首次登记放行', [persona_event('ch0001-e001', dict(TABOO))])
expect_block('人设登记：behavior_terms为空被拦',
             [persona_event('ch0001-e001', {**TABOO, 'behavior_terms': []})], 'behavior_terms')
expect_block('人设保护：state事件直写persona路径被拦',
             [{'id': 'ch0001-e001', 'op': 'set', 'kind': 'state',
               'path': '/characters/hero/persona/no_alcohol', 'after': dict(TABOO),
               'reason': '绕过人设账直写', 'causality': caus(),
               'evidence': {'anchor': '周叙把酒杯推开，说自己从不喝酒'}}], 'persona')
expect_block('人设保护：改mode（禁忌改习惯）被拦',
             [persona_event('ch0001-e001', dict(TABOO)),
              persona_event('ch0001-e002', {**TABOO, 'mode': 'always'})], '不得改写')
expect_block('人设保护：无因解除（破戒不留痕）被拦',
             [persona_event('ch0001-e001', dict(TABOO)),
              persona_event('ch0001-e002', {**TABOO, 'status': 'lifted'})], 'cause')
expect_pass('人设解除：有因解除（changed_chapter+cause）放行',
            [persona_event('ch0001-e001', dict(TABOO)),
             persona_event('ch0001-e002', {**TABOO, 'status': 'lifted', 'changed_chapter': 1,
                                           'cause': '为救人破戒喝下解药酒'})])


# ---- 人设账：正文提示层 ----
def hint_state(status='active'):
    state = baseline()
    state['characters']['hero']['persona'] = {'no_alcohol': {**TABOO, 'status': status}}
    return state


check('正文提示：禁忌角色名+行为词同句出PERSONA_HINT',
      lambda: len(change_scan._persona_behavior_hints(
          '周叙端起酒杯一饮而尽。\n', hint_state(), [])) == 1)
check('正文提示：本章已登记破戒事件则不提示',
      lambda: change_scan._persona_behavior_hints(
          '周叙端起酒杯一饮而尽。\n', hint_state(),
          [{'kind': 'persona', 'path': '/characters/hero/persona/no_alcohol'}]) == [])
check('正文提示：禁忌已解除（lifted）不提示',
      lambda: change_scan._persona_behavior_hints(
          '周叙端起酒杯一饮而尽。\n', hint_state('lifted'), []) == [])
check('正文提示：句中无角色名不误报',
      lambda: change_scan._persona_behavior_hints(
          '老陈端起酒杯一饮而尽。\n', hint_state(), []) == [])


# ---- 场景距离：基线边校验 ----
def steps_zero_blocked():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / 'novel'
        root.mkdir()
        try:
            ledger.init_project(root, baseline_state=baseline(steps=0))
            return False
        except ledger.LedgerError as exc:
            return 'steps' in str(exc)


check('场景距离：steps=0的边在基线校验被拦', steps_zero_blocked)


# ---- 场景距离：预检对表 ----
def steps_gate():
    with tempfile.TemporaryDirectory() as td:
        card = Path(td) / 'card.md'
        state = baseline()
        card.write_text('- 步数账/场景路线：\n  - 办公室→茶水间｜5步\n', encoding='utf-8')
        good = releasecheck.scene_steps_check(card, state)
        card.write_text('- 步数账/场景路线：\n  - 办公室→茶水间｜22步\n', encoding='utf-8')
        bad = releasecheck.scene_steps_check(card, state)
        card.write_text('- 步数账/场景路线：\n  - 办公室→广场｜3步\n', encoding='utf-8')
        unreg = releasecheck.scene_steps_check(card, baseline(steps=None))
        return (good['checked'] == 1 and not good['mismatches']
                and bad['checked'] == 1 and len(bad['mismatches']) == 1
                and unreg['checked'] == 0)


check('场景距离：卡路线对表（符/不符/未登记不参与）', steps_gate)


def steps_gate_section_scope():
    """回归（随机测试F变体挖出）：步数账段落之后的 ### 段落里出现同格式行，
    不得被误当路线对表。"""
    with tempfile.TemporaryDirectory() as td:
        card = Path(td) / 'card.md'
        card.write_text('- 步数账/场景路线：\n  - 办公室→茶水间｜5步\n\n'
                        '### 感知登记\n- 办公室→茶水间｜99步\n', encoding='utf-8')
        result = releasecheck.scene_steps_check(card, baseline())
        return result['checked'] == 1 and not result['mismatches']


check('场景距离：对表只限步数账段落（后续段落同格式行不误抓）', steps_gate_section_scope)


# ---- 建卡出生检查 ----
ANCHOR = '靠窗摆着一张长桌'


def card_project():
    td = tempfile.TemporaryDirectory()
    root = Path(td.name) / 'novel'
    (root / 'ledger' / 'ulf' / 'snapshots').mkdir(parents=True)
    (root / 'chapters' / 'vol01').mkdir(parents=True)
    (root / 'plan' / 'arc01').mkdir(parents=True)
    ledger.write_json(root / 'ledger' / 'ulf' / 'snapshots' / 'ch0002.json', baseline())
    (root / 'chapters' / 'vol01' / 'ch0002.md').write_text(
        f'# 第二章\n{ANCHOR}，茶水间常年有茶渍味。\n', encoding='utf-8')
    (root / 'plan' / 'arc01' / '计划块.md').write_text('# 计划块\n', encoding='utf-8')
    return td, root


def filing(**over):
    base = {'card_id': 'scene-tea-room', 'kind': 'scene', 'place_id': 'tea_room',
            'subject_id': None, 'chapter': 3,
            'entries': [{'key': 'layout', 'value': '靠窗一张长桌', 'bearing': True,
                         'source': {'type': 'text', 'chapter': 2, 'anchor': ANCHOR}}],
            'connections': [{'to': 'office', 'steps': 5}], 'changes': []}
    base.update(over)
    return base


def card_block(name, make, keyword):
    def fn():
        td, root = card_project()
        with td:
            try:
                cardbirth.register_card(root, make())
                return False
            except cardbirth.CardError as exc:
                return keyword in str(exc)
    check(name, fn)


def card_pass(name, make):
    def fn():
        td, root = card_project()
        with td:
            cardbirth.register_card(root, make())
            return cardbirth.verify_registry(root) is None
    check(name, fn)


card_pass('建卡：已有地点+正文出处+步数与图一致，放行入册', filing)
card_block('建卡：承重条目无出处被拦',
           lambda: filing(entries=[{'key': 'layout', 'value': '靠窗一张长桌',
                                    'bearing': True}]), '出处')
card_block('建卡：锚句不在正文（假出处）被拦',
           lambda: filing(entries=[{'key': 'layout', 'value': '靠窗一张长桌', 'bearing': True,
                                    'source': {'type': 'text', 'chapter': 2,
                                               'anchor': '正文里根本没有这句话'}}]), '不存在')
card_block('建卡：出处章不早于建卡章被拦',
           lambda: filing(entries=[{'key': 'layout', 'value': '靠窗一张长桌', 'bearing': True,
                                    'source': {'type': 'text', 'chapter': 3,
                                               'anchor': ANCHOR}}]), '早于建卡章')
card_block('建卡：步数与地点图冲突被拦',
           lambda: filing(connections=[{'to': 'office', 'steps': 9}]), '步数冲突')
card_block('建卡：新地点不挂图被拦',
           lambda: filing(card_id='scene-roof', place_id='roof', connections=[]), '挂上地点图')
card_block('建卡：人物卡主体未登记被拦',
           lambda: filing(card_id='person-ghost', kind='person', place_id=None,
                          subject_id='ghost',
                          entries=[{'key': 'temper', 'value': '冷淡', 'bearing': True,
                                    'source': {'type': 'plan',
                                               'ref': 'plan/arc01/计划块.md'}}],
                          connections=[]), '未在ULF登记')
card_pass('建卡：人物卡主体已登记+计划出处放行',
          lambda: filing(card_id='person-hero', kind='person', place_id=None,
                         subject_id='hero',
                         entries=[{'key': 'no_alcohol', 'value': '滴酒不沾', 'bearing': True,
                                   'source': {'type': 'plan',
                                              'ref': 'plan/arc01/计划块.md'}}],
                         connections=[]))


def refile_silent_blocked():
    td, root = card_project()
    with td:
        cardbirth.register_card(root, filing())
        changed = filing(chapter=9, entries=[
            {'key': 'layout', 'value': '长桌已撤走', 'bearing': True,
             'source': {'type': 'plan', 'ref': 'plan/arc01/计划块.md'}}])
        try:
            cardbirth.register_card(root, changed)
            return False
        except cardbirth.CardError as exc:
            return '变化记录' in str(exc)


def refile_with_change_passes():
    td, root = card_project()
    with td:
        cardbirth.register_card(root, filing())
        changed = filing(chapter=9, entries=[
            {'key': 'layout', 'value': '长桌已撤走', 'bearing': True,
             'source': {'type': 'plan', 'ref': 'plan/arc01/计划块.md'}}],
            changes=[{'key': 'layout', 'chapter': 9,
                      'reason': '第9章茶水间改造，长桌撤走换成吧台'}])
        cardbirth.register_card(root, changed)
        view = cardbirth.current_cards(cardbirth.load_registry(root))
        return view['scene-tea-room']['entries']['layout'] == '长桌已撤走'


def registry_tamper_detected():
    td, root = card_project()
    with td:
        cardbirth.register_card(root, filing())
        path = cardbirth.registry_path(root)
        data = ledger.read_json(path)
        data['cards'][0]['entries'][0]['value'] = '被事后篡改的值'
        ledger.write_json(path, data)
        return cardbirth.verify_registry(root) is not None


check('建卡：复注册静默改值被拦（改卡必须留痕）', refile_silent_blocked)
check('建卡：复注册带当章变化记录放行且视图更新', refile_with_change_passes)
check('建卡：注册册事后篡改断链被验出', registry_tamper_detected)


# ---- 活账第15本 ----
check('活账：persona已入LEDGER_KEYS且有中文名',
      lambda: 'persona' in livebook.LEDGER_KEYS
      and livebook.LEDGER_NAMES.get('persona') == '人设账'
      and len(livebook.LEDGER_KEYS) >= 15)


def main():
    failed = [r for r in RESULTS if not r[1]]
    for name, ok, detail in RESULTS:
        print(('PASS' if ok else 'FAIL'), name, detail)
    print(f'{len(RESULTS) - len(failed)}/{len(RESULTS)} passed')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
