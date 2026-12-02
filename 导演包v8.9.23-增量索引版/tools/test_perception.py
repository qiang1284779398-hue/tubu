#!/usr/bin/env python3
"""v8.9 注入实验：感知账与特征账。

埋入违规样本（超距读字、无能力远听、不可达目击、证言不在场、证言无资格、
文件够不着、公开记录异地、偷改不可变特征、无原因改可变特征、改特征分级），
要求全部拦截；合法样本要求全部放行；未开感知账的旧项目要求行为不变。
"""
import tempfile
from pathlib import Path

import ledger

RESULTS = []


def check(name, fn):
    try:
        ok = bool(fn()); detail = ''
    except Exception as exc:
        ok = False; detail = f'{type(exc).__name__}: {exc}'
    RESULTS.append((name, ok, detail))


DIMS = ['spatial', 'knowledge', 'memory', 'relationships', 'causality']
RULES = {'version': 'v8.9-1',
         'caps': {'see_action': 2, 'see_content': 0, 'hear_action': 1,
                  'hear_content': 0, 'read_action': 0, 'read_content': 0},
         'ability_bonuses': {'far_sight': {'see_action': 3, 'see_content': 1},
                             'far_hearing': {'hear_action': 2, 'hear_content': 1}}}
TEXT = ('# 第一章\n他看见同伴手里拿着钥匙。\n他眯眼望向街口的人影。\n'
        '他听见街口传来的喊话声。\n同伴告诉他明天会下雨。\n他展开纸条看了一遍。\n'
        '他翻开桌上的那封信。\n他想去查广场公告栏。\n他左手食指的疤在灯下发白。\n他把头发剪短了些。\n')


def baseline(strict=True, hero_abilities=None, companion_place='home', with_features=False):
    model = {'schema': 'ulf-world-v1', 'tracked_dimensions': DIMS,
             'tracked_characters': ['hero', 'companion'], 'strict_spatial': True}
    if strict:
        model['perception_strict'] = True
        model['perception_rules'] = RULES
    hero = {'location': {'place_id': 'home', 'certainty': 'known'}, 'knowledge': {}, 'memory': {}}
    if hero_abilities:
        hero['abilities'] = hero_abilities
    if with_features:
        hero['features'] = {
            'scar': {'desc': '左手食指有疤', 'mutability': 'immutable', 'keywords': ['疤']},
            'hair': {'desc': '短发', 'mutability': 'mutable'}}
    companion = {'location': {'place_id': companion_place, 'certainty': 'known'},
                 'knowledge': {'fact-rain': {'claim': '明天会下雨', 'learned_chapter': 0,
                                             'source_type': 'baseline', 'baseline_ref': '开书设定',
                                             'source_event_id': ''}},
                 'memory': {}}
    return {
        'world_model': model,
        'characters': {'hero': hero, 'companion': companion},
        'items': {'letter': {'location': {'place_id': 'square', 'certainty': 'known'}},
                  'note': {'holder': 'hero'}},
        'relationships': {}, 'debts': {}, 'tasks': {}, 'plot_threads': {},
        'locations': {
            'home': {'name': '家', 'zones': [], 'connections': {'street': True}},
            'street': {'name': '街口', 'zones': [], 'connections': {'home': True, 'square': True}},
            'square': {'name': '广场', 'zones': [], 'connections': {'street': True}},
            'vault': {'name': '地窖', 'zones': [], 'connections': {}}},
        'timeline': {'world_clock': {'tick': 0}}, 'world_facts': {},
    }


def caus(cb=None):
    return {'mode': 'triggered' if cb else 'autonomous', 'caused_by': cb or [],
            'explanation': '注入实验事件：由正文明确动作直接引起，顺序在本章前序事件之后。'}


def run(events, **base_kwargs):
    """返回 (ok, error_text)：ok=True 表示预检放行。"""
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
            result = ledger.preflight(root, 1, draft, card, volume=1)
            return True, result
        except ledger.LedgerError as exc:
            return False, str(exc)


def knowledge(eid, after, cb=None):
    return {'id': eid, 'op': 'set', 'kind': 'knowledge',
            'path': '/characters/hero/knowledge/' + eid.split('-')[-1] + 'f',
            'after': after, 'reason': '注入实验知识登记', 'causality': caus(cb),
            'evidence': {'anchor': after.pop('_anchor')}}


def obs_fact(channel, granularity, **target):
    after = {'claim': '目标处发生了变化', 'learned_chapter': 1, 'source_type': 'observation',
             'source_event_id': 'ch0001-e001', 'source_ref': '亲身感知',
             'perception': {'channel': channel, 'granularity': granularity},
             '_anchor': '他看见同伴手里拿着钥匙'}
    after.update(target)
    return after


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


# ---- 观察型 ----
expect_pass('合法观察：同地点看清内容放行',
            [knowledge('ch0001-e001', obs_fact('see', 'content', target_character_id='companion'))])
expect_block('超距读字：两跳外看清内容被拦',
             [knowledge('ch0001-e001', obs_fact('see', 'content', target_place_id='square'))], '感知失败')
expect_block('无能力远听：一跳外听清说话被拦',
             [knowledge('ch0001-e001', obs_fact('hear', 'content', target_place_id='street'))], '感知失败')
expect_block('不可达目击：无通路地点被拦',
             [knowledge('ch0001-e001', obs_fact('see', 'action', target_place_id='vault'))], '感知失败')
expect_pass('登记千里眼后：一跳外看清内容放行',
            [knowledge('ch0001-e001', obs_fact('see', 'content', target_character_id='companion'))],
            hero_abilities={'perception': {'far_sight': True}}, companion_place='street')
expect_block('感知声明缺失被拦',
             [knowledge('ch0001-e001', {k: v for k, v in obs_fact('see', 'content', target_character_id='companion').items()
                                        if k != 'perception'})], 'perception')

# ---- 证言型 ----
def testimony(speaker_fact='fact-rain'):
    e1 = {'id': 'ch0001-e001', 'op': 'set', 'kind': 'state', 'path': '/world_facts/weather_said',
          'after': True, 'reason': '记录当面谈话内容', 'causality': caus(),
          'evidence': {'anchor': '同伴告诉他明天会下雨'}}
    after = {'claim': '明天会下雨', 'learned_chapter': 1, 'source_type': 'testimony',
             'source_event_id': 'ch0001-e001', 'source_ref': '当面听说',
             'source_character_id': 'companion', 'speaker_fact_id': speaker_fact,
             'perception': {'channel': 'hear', 'granularity': 'content'},
             '_anchor': '同伴告诉他明天会下雨'}
    e2 = knowledge('ch0001-e002', after, cb=['ch0001-e001'])
    return [e1, e2]

expect_pass('合法证言：同场且说话者有资格放行', testimony())
expect_block('证言不在场：说话者在另一地点被拦', testimony(), '感知失败', companion_place='street')
expect_block('证言无资格：说话者知识账无此事实被拦', testimony(speaker_fact='fact-none'), '感知失败')

# ---- 文件型 ----
def document(item_id, anchor):
    e1 = {'id': 'ch0001-e001', 'op': 'set', 'kind': 'state', 'path': '/world_facts/doc_read',
          'after': True, 'reason': '记录阅读文件动作', 'causality': caus(),
          'evidence': {'anchor': anchor}}
    after = {'claim': '文件上写着约定内容', 'learned_chapter': 1, 'source_type': 'document',
             'source_event_id': 'ch0001-e001', 'source_ref': '亲手阅读',
             'document_item_id': item_id,
             'perception': {'channel': 'read', 'granularity': 'content'}, '_anchor': anchor}
    return [e1, knowledge('ch0001-e002', after, cb=['ch0001-e001'])]

expect_pass('合法文件：文件在阅读者手中放行', document('note', '他展开纸条看了一遍'))
expect_block('文件够不着：文件在异地被拦', document('letter', '他翻开桌上的那封信'), '感知失败')

# ---- 公开记录型 ----
def public_record():
    e1 = {'id': 'ch0001-e001', 'op': 'set', 'kind': 'state', 'path': '/world_facts/notice_seen',
          'after': True, 'reason': '记录查阅公告动作', 'causality': caus(),
          'evidence': {'anchor': '他想去查广场公告栏'}}
    after = {'claim': '公告栏贴着征召令', 'learned_chapter': 1, 'source_type': 'public_record',
             'source_event_id': 'ch0001-e001', 'source_ref': '公告栏', 'target_place_id': 'square',
             'perception': {'channel': 'read', 'granularity': 'content'}, '_anchor': '他想去查广场公告栏'}
    return [e1, knowledge('ch0001-e002', after, cb=['ch0001-e001'])]

expect_block('公开记录异地查阅被拦', public_record(), '感知失败')

# ---- 向后兼容：未开感知账 ----
def legacy_obs():
    after = {'claim': '目标处发生了变化', 'learned_chapter': 1, 'source_type': 'observation',
             'source_event_id': 'ch0001-e001', 'source_ref': '亲眼看见',
             '_anchor': '他看见同伴手里拿着钥匙'}
    return [knowledge('ch0001-e001', after)]

expect_pass('未开感知账的旧项目行为不变', legacy_obs(), strict=False)

# ---- 特征账 ----
def feature_event(after, anchor='他左手食指的疤在灯下发白'):
    return {'id': 'ch0001-e001', 'op': 'set', 'kind': 'feature',
            'path': '/characters/hero/features/scar', 'after': after,
            'reason': '注入实验特征事件', 'causality': caus(), 'evidence': {'anchor': anchor}}

expect_pass('特征首次登记放行',
            [{'id': 'ch0001-e001', 'op': 'set', 'kind': 'feature',
              'path': '/characters/hero/features/tattoo',
              'after': {'desc': '右臂有纹身', 'mutability': 'mutable'},
              'reason': '注入实验特征登记', 'causality': caus(),
              'evidence': {'anchor': '他左手食指的疤在灯下发白'}}], with_features=True)
expect_block('不可变特征变更被拦',
             [feature_event({'desc': '左手食指无疤', 'mutability': 'immutable'})],
             '不可变', with_features=True)
expect_block('特征分级篡改（不可变改可变）被拦',
             [feature_event({'desc': '左手食指有疤', 'mutability': 'mutable'})],
             '不得更改', with_features=True)
expect_block('普通state事件偷改特征被拦',
             [{'id': 'ch0001-e001', 'op': 'set', 'kind': 'state',
               'path': '/characters/hero/features/scar',
               'after': {'desc': '左手食指无疤', 'mutability': 'immutable'},
               'reason': '注入实验偷改特征', 'causality': caus(),
               'evidence': {'anchor': '他左手食指的疤在灯下发白'}}], '专用维度', with_features=True)

def hair_event(after):
    return {'id': 'ch0001-e001', 'op': 'set', 'kind': 'feature',
            'path': '/characters/hero/features/hair', 'after': after,
            'reason': '注入实验特征事件', 'causality': caus(),
            'evidence': {'anchor': '他把头发剪短了些'}}

expect_pass('可变特征带原因变更放行',
            [hair_event({'desc': '寸头', 'mutability': 'mutable',
                         'changed_chapter': 1, 'cause': '入伍前理发'})], with_features=True)
expect_block('可变特征无原因变更被拦',
             [hair_event({'desc': '寸头', 'mutability': 'mutable'})],
             'changed_chapter', with_features=True)

# ---- 特征否定扫描提示（change_scan 快路径） ----
def scan_hints(text, events):
    import change_scan
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / 'novel'
        (root / 'draft').mkdir(parents=True)
        (root / 'ledger' / 'ulf' / 'changes').mkdir(parents=True)
        draft = root / 'draft' / 'ch0001.md'
        draft.write_text(text, encoding='utf-8')
        doc = {'schema': 'ulf-events-v2', 'chapter': 1, 'no_change_reason': '',
               'view_change_reason': '', 'checked_dimensions': DIMS, 'events': events}
        ledger.write_json(root / 'ledger' / 'ulf' / 'changes' / 'ch0001.json', doc)
        result = change_scan.quick_check(root, draft, 1, state=baseline(with_features=True))
        return [h for h in result['hints'] if h.get('missing_dimensions') == ['feature']]


def negation_hint_fires():
    return len(scan_hints('他摊开左手，食指光洁无疤。\n', [])) == 1


def plain_mention_no_hint():
    return len(scan_hints('他左手食指的疤在灯下发白。\n', [])) == 0


def covered_feature_no_hint():
    events = [{'id': 'ch0001-e001', 'kind': 'feature',
               'path': '/characters/hero/features/scar'}]
    return len(scan_hints('他摊开左手，食指光洁无疤。\n', events)) == 0


check('特征否定表述出提示：光洁无疤被盯防', negation_hint_fires)
check('特征正常提及不出提示', plain_mention_no_hint)
check('本章已有feature事件时不再提示', covered_feature_no_hint)

failed = 0
for name, ok, detail in RESULTS:
    print(('PASS' if ok else 'FAIL') + '｜' + name + (('｜' + detail) if detail else ''))
    failed += not ok
print(f'感知账与特征账注入实验：{len(RESULTS) - failed}/{len(RESULTS)}通过；失败{failed}')
raise SystemExit(1 if failed else 0)
