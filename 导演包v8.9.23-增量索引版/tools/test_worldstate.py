#!/usr/bin/env python3
"""Regression tests for ULF 2.0 narrative-world continuity constraints."""
from pathlib import Path
import tempfile
import ledger
from worldstate import validate_world_state, validate_world_event

ROOT = Path(__file__).resolve().parent.parent
RESULTS = []


def check(name, fn):
    try:
        ok = bool(fn()); detail = ''
    except Exception as exc:
        ok = False; detail = f'{type(exc).__name__}: {exc}'
    RESULTS.append((name, ok, detail))


def baseline():
    return {
        'world_model': {
            'schema': 'ulf-world-v1',
            'tracked_dimensions': ['spatial', 'knowledge', 'memory', 'relationships', 'causality'],
            'tracked_characters': ['hero', 'witness'],
            'strict_spatial': True,
        },
        'characters': {
            'hero': {'location': {'place_id': 'home', 'certainty': 'known'}, 'knowledge': {}, 'memory': {}},
            'witness': {'location': {'place_id': 'home', 'certainty': 'known'}, 'knowledge': {}, 'memory': {}},
        },
        'items': {'key': {'holder': 'hero'}},
        'locations': {
            'home': {'name': '家', 'zones': ['room'], 'connections': {'street': True}},
            'street': {'name': '街口', 'zones': [], 'connections': {'home': True, 'square': True}},
            'square': {'name': '广场', 'zones': [], 'connections': {'street': True}},
        },
        'relationships': {},
        'debts': {}, 'tasks': {}, 'plot_threads': {},
        'timeline': {'world_clock': {'tick': 0, 'label': '起始时刻'}},
        'world_facts': {},
    }


def ev(eid, kind, path, before, after, anchor, causes=None, mode='triggered',
       explanation='前序事件引发本次明确状态变化。'):
    return {
        'id': eid, 'op': 'set', 'kind': kind, 'path': path,
        'before': before, 'after': after, 'reason': '按本章实际事件更新受追踪状态',
        'causality': {'mode': mode, 'caused_by': causes or [], 'explanation': explanation},
        'evidence': {'source': 'draft/ch0001.md', 'anchor': anchor},
    }


def full_world_chain_passes():
    state = baseline()
    events = [
        ev('ch0001-e001', 'state', '/world_facts/witness_statement', ledger.MISSING,
           {'actor': 'witness', 'claim': '保险柜密码是4821'}, '证人低声说出了保险柜密码',
           mode='autonomous', explanation='证人主动开口提供信息，构成本章后续认知变化的来源。'),
        ev('ch0001-e002', 'knowledge', '/characters/hero/knowledge/password', ledger.MISSING,
           {'claim': '证人声称保险柜密码是4821', 'learned_chapter': 1, 'source_type': 'testimony',
            'source_event_id': 'ch0001-e001', 'source_ref': '证人当面陈述密码', 'source_character_id': 'witness'},
           '主角听清了证人口中的数字', ['ch0001-e001']),
        ev('ch0001-e003', 'memory', '/characters/hero/memory/password_told', ledger.MISSING,
           {'content': '主角记住证人说出的密码', 'memory_of_event_id': 'ch0001-e001',
            'formed_chapter': 1, 'status': 'active'}, '主角把这串数字牢牢记在心里', ['ch0001-e001']),
        ev('ch0001-e004', 'movement', '/characters/hero/location',
           {'place_id': 'home', 'certainty': 'known'},
           {'place_id': 'street', 'certainty': 'known'}, '主角从家中走到了街口', ['ch0001-e001']),
        ev('ch0001-e005', 'relationship', '/relationships/hero_witness', ledger.MISSING,
           {'participants': ['hero', 'witness'], 'status': '暂时合作', 'trust': 10,
            'last_changed_chapter': 1, 'basis_event_ids': ['ch0001-e001']},
           '两人因此暂时建立了合作关系', ['ch0001-e001']),
        ev('ch0001-e006', 'time', '/timeline/world_clock/tick', 0, 1,
           '墙上的时钟又向前跳了一格', ['ch0001-e001']),
    ]
    text = ('证人低声说出了保险柜密码。主角听清了证人口中的数字。'
            '主角把这串数字牢牢记在心里。主角从家中走到了街口。'
            '两人因此暂时建立了合作关系。墙上的时钟又向前跳了一格。')
    doc = {'schema': 'ulf-events-v2', 'chapter': 1, 'no_change_reason': '',
           'view_change_reason': '', 'checked_dimensions': ['spatial', 'knowledge', 'memory', 'relationships', 'causality'], 'events': events}
    final, count = ledger.validate_and_apply_events(state, doc, 1, text, set(), 'draft/ch0001.md')
    return (count == 6 and final['characters']['hero']['location']['place_id'] == 'street'
            and 'password' in final['characters']['hero']['knowledge']
            and final['characters']['hero']['memory']['password_told']['status'] == 'active'
            and final['relationships']['hero_witness']['trust'] == 10
            and final['timeline']['world_clock']['tick'] == 1)

check('知识获取、记忆形成、因果引用、空间移动、关系更新和时间推进可统一重放', full_world_chain_passes)


def disconnected_movement_blocks():
    state = baseline()
    e = ev('ch0001-e001', 'movement', '/characters/hero/location',
           {'place_id': 'home', 'certainty': 'known'},
           {'place_id': 'square', 'certainty': 'known'}, '主角直接从家中走到了广场',
           mode='autonomous', explanation='主角自主决定前往广场，行动由自身目标驱动。')
    try:
        validate_world_event(state, e, 1, set())
    except ValueError as exc:
        return '没有启用的直接通路' in str(exc)
    return False

check('跨越未登记地点的瞬移式移动被阻断', disconnected_movement_blocks)


def future_or_unknown_cause_blocks():
    state = baseline()
    e = ev('ch0001-e002', 'relationship', '/relationships/hero_witness', ledger.MISSING,
           {'participants': ['hero', 'witness'], 'status': '合作', 'trust': 20,
            'last_changed_chapter': 1, 'basis_event_ids': ['ch0001-e001']},
           '两人开始合作', ['ch0001-e001'])
    try:
        validate_world_event(state, e, 1, set())
    except ValueError as exc:
        return '只能指向此前已发生事件' in str(exc)
    return False

check('因果边引用未来事件或未登记事件时阻断', future_or_unknown_cause_blocks)


def knowledge_without_source_blocks():
    state = baseline()
    e = ev('ch0001-e001', 'knowledge', '/characters/hero/knowledge/secret', ledger.MISSING,
           {'claim': '主角知道密室位置', 'learned_chapter': 1, 'source_type': 'testimony',
            'source_event_id': 'ch0001-e001', 'source_ref': '没有对应来源事件'},
           '主角突然知道了密室的位置', mode='autonomous',
           explanation='主角自主获得信息但没有交代任何获取渠道。')
    try:
        validate_world_event(state, e, 1, set())
    except ValueError as exc:
        return '非直接观察知识必须把来源事件列入caused_by' in str(exc)
    return False

check('没有先行来源事件的证言知识获得被阻断', knowledge_without_source_blocks)


def memory_forgetting_is_monotonic():
    state = baseline()
    state['characters']['hero']['memory']['old'] = {
        'content': '记得一次争吵', 'memory_of_event_id': 'ch0001-e001',
        'formed_chapter': 1, 'status': 'forgotten'
    }
    event = ev('ch0002-e001', 'memory', '/characters/hero/memory/old',
               state['characters']['hero']['memory']['old'],
               {'content': '记得一次争吵', 'memory_of_event_id': 'ch0001-e001',
                'formed_chapter': 1, 'status': 'active'},
               '主角重新想起了那次争吵', ['ch0001-e001'])
    try:
        validate_world_event(state, event, 2, {'ch0001-e001'})
    except ValueError as exc:
        return '记忆状态不能逆转' in str(exc)
    return False

check('已遗忘记忆不得原地逆转恢复', memory_forgetting_is_monotonic)


def relationship_requires_basis_events():
    state = baseline()
    event = ev('ch0001-e001', 'relationship', '/relationships/hero_witness', ledger.MISSING,
               {'participants': ['hero', 'witness'], 'status': '挚友', 'trust': 100,
                'last_changed_chapter': 1, 'basis_event_ids': []},
               '两人突然成为了挚友', mode='autonomous', explanation='关系无具体互动依据但发生了剧烈变化。')
    try:
        validate_world_event(state, event, 1, set())
    except ValueError as exc:
        return '必须列出属于caused_by的basis_event_ids' in str(exc)
    return False

check('关系变化缺乏互动依据事件时阻断', relationship_requires_basis_events)


def time_cannot_reverse_silently():
    state = baseline()
    event = ev('ch0001-e001', 'time', '/timeline/world_clock/tick', 0, 0,
               '时间回到更早时刻', mode='autonomous', explanation='时间在没有纠错机制时突然倒退。')
    # Make an actually decreasing value to exercise the monotonicity rule.
    event['before'] = 5
    event['after'] = 2
    try:
        validate_world_event(state, event, 1, set())
    except ValueError as exc:
        return '时间不可无因倒退' in str(exc)
    return False

check('时间轴不得无因倒退', time_cannot_reverse_silently)


def generic_state_cannot_bypass_knowledge():
    state = baseline()
    event = ev('ch0001-e001', 'state', '/characters/hero/knowledge/secret', ledger.MISSING,
               {'claim': '知道密码', 'learned_chapter': 1, 'source_type': 'observation',
                'source_event_id': 'ch0001-e001', 'source_ref': '旁观观察'},
               '主角知道了密码', mode='autonomous', explanation='以普通状态事件试图绕开知识来源校验。')
    try:
        validate_world_event(state, event, 1, set())
    except ValueError as exc:
        return '必须使用movement/inventory/knowledge/memory/relationship/time事件kind' in str(exc)
    return False

check('普通state事件不能绕过知识与记忆专用校验', generic_state_cannot_bypass_knowledge)


def legacy_migration_preserves_old_root():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / 'novel'; (root/'ledger'/'ulf'/'changes').mkdir(parents=True)
        old_state = {'characters': {'hero': {'location': 'home'}}, 'notes': {'base': 'old'}}
        genesis = {'schema': 'ulf-genesis-v1', 'base_chapter': 0,
                   'baseline_attestation': 'v8.4旧项目原始基线', 'state': old_state}
        gh = ledger.hash_object(genesis)
        ledger.write_json(root/'ledger'/'ulf'/'genesis.json', genesis)
        ledger.write_json(root/'ledger'/'ulf'/'HEAD.json', {
            'schema': 'ulf-head-v1', 'base_chapter': 0, 'chapter': 0,
            'genesis_hash': gh, 'root': ledger.genesis_root(gh),
            'state_hash': ledger.state_hash(old_state)})
        for folder in ('commits', 'snapshots', 'pending'):
            (root/'ledger'/'ulf'/folder).mkdir()
        exported = ledger.export_state(root, Path('migration/legacy-state.json'))
        if not exported.is_file() or ledger.read_json(exported) != old_state:
            return False
        try:
            ledger.export_state(root, Path('ledger/unsafe-export.json'))
            return False
        except ledger.LedgerError:
            pass
        new_state = baseline()
        new_state['characters']['hero']['location'] = {'place_id': 'home', 'certainty': 'known'}
        new_state['notes'] = {'base': 'old'}
        result = ledger.migrate_world(root, new_state,
            '已对照已发布正文和人物档案核定知识记忆位置关系，作为新连续性起点。')
        return ((root/'ledger'/'ulf_legacy_v1'/'genesis.json').is_file()
                and ledger.load_and_replay(root)['base_chapter'] == 0
                and result['legacy_root'] == ledger.read_json(root/'ledger'/'ulf_legacy_v1'/'HEAD.json')['root'])

check('v8.4旧链迁移时保留原链目录与原全局指纹', legacy_migration_preserves_old_root)



def new_character_is_registered_into_tracking():
    state = baseline()
    state['characters'].pop('witness')
    state['world_model']['tracked_characters'] = ['hero']
    text = '一个穿灰色外套的证人走进房间。'
    event = ev('ch0001-e001', 'character', '/characters/witness', ledger.MISSING,
               {'name': '证人', 'location': {'place_id': 'home', 'certainty': 'known'},
                'knowledge': {}, 'memory': {}, 'status': 'alive'},
               '一个穿灰色外套的证人走进房间', mode='autonomous',
               explanation='证人作为新人物首次进入当前场景并被主角看见。')
    doc = {'schema': 'ulf-events-v2', 'chapter': 1, 'no_change_reason': '',
           'view_change_reason': '', 'checked_dimensions': ['spatial', 'knowledge', 'memory', 'relationships', 'causality'], 'events': [event]}
    final, count = ledger.validate_and_apply_events(state, doc, 1, text, set(), 'draft/ch0001.md')
    return count == 1 and 'witness' in final['world_model']['tracked_characters'] and 'witness' in final['characters']

check('新人物可通过character事件登记，并自动纳入五维连续追踪', new_character_is_registered_into_tracking)


def zone_transition_requires_local_edge():
    state = baseline()
    state['locations']['home']['zones'] = ['room', 'hall']
    state['locations']['home']['zone_connections'] = {'room': ['hall']}
    state['characters']['hero']['location'] = {'place_id': 'home', 'zone_id': 'room', 'certainty': 'known'}
    good = ev('ch0001-e001', 'movement', '/characters/hero/location',
              state['characters']['hero']['location'],
              {'place_id': 'home', 'zone_id': 'hall', 'certainty': 'known'},
              '主角从房间走进了走廊', mode='autonomous', explanation='主角决定离开房间前往走廊。')
    validate_world_event(state, good, 1, set())
    bad = dict(good)
    bad['after'] = {'place_id': 'home', 'zone_id': 'basement', 'certainty': 'known'}
    try:
        validate_world_event(state, bad, 1, set())
    except ValueError as exc:
        return '没有登记的zone通路' in str(exc) or '未在地点' in str(exc)
    return False

check('同一地点内部的zone移动必须沿已登记局部通路', zone_transition_requires_local_edge)


def grid_jump_requires_stepwise_events():
    state = baseline()
    state['characters']['hero']['location'] = {
        'place_id': 'home', 'zone_id': 'room', 'position': {'x': 0, 'y': 0}, 'certainty': 'known'}
    event = ev('ch0001-e001', 'movement', '/characters/hero/location',
               state['characters']['hero']['location'],
               {'place_id': 'home', 'zone_id': 'room', 'position': {'x': 2, 'y': 0}, 'certainty': 'known'},
               '主角穿过房间走到了另一侧', mode='autonomous', explanation='主角朝房间另一侧移动了两个网格单位。')
    try:
        validate_world_event(state, event, 1, set())
    except ValueError as exc:
        return '必须逐格登记' in str(exc)
    return False

check('同一zone内网格移动超过一格时必须拆分为逐格事件', grid_jump_requires_stepwise_events)


def v1_cannot_bypass_world_model():
    state = baseline()
    doc = {'schema': 'ulf-events-v1', 'chapter': 1, 'no_change_reason': '本章没有任何受追踪状态发生变化',
           'view_change_reason': '', 'events': []}
    try:
        ledger.validate_and_apply_events(state, doc, 1, '正文没有变化。', set(), 'draft/ch0001.md')
    except Exception as exc:
        return '仍使用v1事件格式' in str(exc)
    return False

check('启用世界模型后旧v1事件格式不能绕过专项校验', v1_cannot_bypass_world_model)


def all_world_dimensions_must_be_checked():
    doc = {'schema': 'ulf-events-v2', 'chapter': 1, 'no_change_reason': '本章没有新增受追踪状态变化',
           'view_change_reason': '', 'checked_dimensions': ['spatial', 'knowledge'], 'events': []}
    try:
        from worldstate import validate_event_document_schema
        validate_event_document_schema(doc, 1, require_v2=True)
    except ValueError as exc:
        return '必须逐项声明已检查五个连续性维度' in str(exc)
    return False

check('即使本章没有事件，也必须提交五维核查清单', all_world_dimensions_must_be_checked)

failed = 0
for name, ok, detail in RESULTS:
    print(('PASS' if ok else 'FAIL') + '｜' + name + (('｜' + detail) if detail else ''))
    failed += not ok
print(f'叙事世界连续性测试：{len(RESULTS)-failed}/{len(RESULTS)}通过；失败{failed}')
raise SystemExit(1 if failed else 0)
