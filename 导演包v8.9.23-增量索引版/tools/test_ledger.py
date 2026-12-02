#!/usr/bin/env python3
"""ULF deterministic continuity, provenance, sequence, and tamper tests."""
from pathlib import Path
import tempfile
import json
import ledger

ROOT = Path(__file__).resolve().parent.parent
TESTS = []

def check(name, fn):
    try:
        ok = bool(fn()); detail = ''
    except Exception as exc:
        ok = False; detail = f'{type(exc).__name__}: {exc}'
    TESTS.append((name, ok, detail))


def make_project(td):
    root = Path(td) / 'novel'; root.mkdir()
    (root/'draft').mkdir()
    (root/'chapters'/'vol01').mkdir(parents=True)
    state = {
        'world_model': {
            'schema': 'ulf-world-v1',
            'tracked_dimensions': ['spatial', 'knowledge', 'memory', 'relationships', 'causality'],
            'tracked_characters': ['hero', 'companion'],
            'strict_spatial': True,
        },
        'characters': {
            'hero': {'location': {'place_id': 'home', 'certainty': 'known'}, 'knowledge': {}, 'memory': {}, 'has_key': True},
            'companion': {'location': {'place_id': 'street', 'certainty': 'known'}, 'knowledge': {}, 'memory': {}},
        },
        'items': {'key': {'holder': 'hero'}},
        'locations': {
            'home': {'name': '家', 'zones': [], 'connections': {'street': True}},
            'street': {'name': '街口', 'zones': [], 'connections': {'home': True, 'square': True}},
            'square': {'name': '广场', 'zones': [], 'connections': {'street': True}},
        },
        'relationships': {}, 'debts': {}, 'tasks': {}, 'plot_threads': {},
        'timeline': {'world_clock': {'tick': 0}}, 'world_facts': {},
    }
    ledger.init_project(root, baseline_state=state)
    draft = root/'draft'/'ch0001.md'
    card = root/'draft'/'ch0001.card.md'
    draft.write_text('# 第0001章 出门\n主角从家中走到街口，把钥匙交给了同伴。\n', encoding='utf-8')
    card.write_text('# 单章卡\n第0001章\n', encoding='utf-8')
    events = {
        'schema': 'ulf-events-v2', 'chapter': 1, 'no_change_reason': '', 'view_change_reason': '', 'checked_dimensions': ['spatial', 'knowledge', 'memory', 'relationships', 'causality'],
        'events': [
            {'id': 'ch0001-e001', 'op': 'set', 'kind': 'movement', 'path': '/characters/hero/location',
             'before': {'place_id': 'home', 'certainty': 'known'},
             'after': {'place_id': 'street', 'certainty': 'known'}, 'reason': '人物实际移动到街口',
             'causality': {'mode': 'autonomous', 'caused_by': [], 'explanation': '主角主动离开家中前往街口，行动符合本章主动目标。'},
             'evidence': {'source': 'draft/ch0001.md', 'anchor': '主角从家中走到街口'}},
            {'id': 'ch0001-e002', 'op': 'set', 'kind': 'inventory', 'path': '/items/key/holder',
             'before': 'hero', 'after': 'companion', 'reason': '钥匙持有人发生转移',
             'causality': {'mode': 'triggered', 'caused_by': ['ch0001-e001'], 'explanation': '交钥匙行为发生在两人会面之后。'},
             'evidence': {'source': 'draft/ch0001.md', 'anchor': '把钥匙交给了同伴'}},
            {'id': 'ch0001-e003', 'op': 'set', 'kind': 'state', 'path': '/characters/hero/has_key',
             'before': True, 'after': False, 'reason': '人物不再持有钥匙',
             'causality': {'mode': 'triggered', 'caused_by': ['ch0001-e002'], 'explanation': '钥匙移交完成后主角不再持有该物品。'},
             'evidence': {'source': 'draft/ch0001.md', 'anchor': '把钥匙交给了同伴'}},
        ]
    }
    change = root/'ledger'/'ulf'/'changes'/'ch0001.json'
    ledger.write_json(change, events)
    return root, draft, card, change


def good_event_chain():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        one = ledger.preflight(root, 1, draft, card, volume=1)
        # Abort/re-run with identical inputs: deterministic same fingerprint.
        ledger.abort_pending(root, 1)
        two = ledger.preflight(root, 1, draft, card, volume=1)
        if one['root'] != two['root']:
            return False
        published = root/'chapters'/'vol01'/'ch0001.md'
        published.write_bytes(draft.read_bytes())
        result = ledger.finalize(root, 1)
        return (result['chapter'] == 1 and result['event_count'] == 3
                and result['state']['characters']['hero']['location']['place_id'] == 'street'
                and result['state']['items']['key']['holder'] == 'companion'
                and result['root'] != one['root']
                and len(result['root']) == 64
                and ledger.load_and_replay(root)['root'] == result['root'])

check('状态转移、事件来源、哈希链和单一全局指纹完整通过且可重复计算', good_event_chain)


def before_state_mismatch_blocks():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        doc = ledger.read_json(change)
        doc['events'][0]['before'] = 'wrong-place'
        ledger.write_json(change, doc)
        try: ledger.preflight(root, 1, draft, card)
        except ledger.LedgerError as exc: return '连续性失败' in str(exc)
        return False

check('事件before与前态不一致时阻塞', before_state_mismatch_blocks)


def auto_before_is_derived_and_persisted():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        doc = ledger.read_json(change)
        for event in doc['events']:
            event.pop('before', None)
        # Two ordered changes to the same path prove that the second before
        # comes from the first event's after, not from the chapter-start state.
        doc['events'].extend([
            {'id': 'ch0001-e004', 'op': 'set', 'kind': 'state',
             'path': '/world_facts/door_state', 'after': 'open',
             'reason': '记录门被打开的状态',
             'causality': {'mode': 'triggered', 'caused_by': ['ch0001-e001'],
                           'explanation': '主角到达街口后发现门已经打开并记录这一变化。'},
             'evidence': {'source': 'draft/ch0001.md', 'anchor': '把钥匙交给了同伴'}},
            {'id': 'ch0001-e005', 'op': 'set', 'kind': 'state',
             'path': '/world_facts/door_state', 'after': 'closed',
             'reason': '记录门随后恢复关闭状态',
             'causality': {'mode': 'triggered', 'caused_by': ['ch0001-e004'],
                           'explanation': '门在同一章后续动作中再次关闭，状态承接上一事件。'},
             'evidence': {'source': 'draft/ch0001.md', 'anchor': '把钥匙交给了同伴'}}
        ])
        ledger.write_json(change, doc)
        result = ledger.preflight(root, 1, draft, card, volume=1)
        resolved = ledger.read_json(change)
        events = resolved['events']
        expected = [
            {'place_id': 'home', 'certainty': 'known'}, 'hero', True,
            {'$ulf_missing': True}, 'open'
        ]
        actual = [event['before'] for event in events]
        if actual != expected:
            return False
        if not all(event.get('before_auto') is True for event in events):
            return False
        if result.get('auto_before_count') != 5:
            return False
        if ledger.sha256_file(change) != result['events_hash']:
            return False
        published = root/'chapters'/'vol01'/'ch0001.md'
        published.write_bytes(draft.read_bytes())
        final = ledger.finalize(root, 1)
        return (final['state']['world_facts']['door_state'] == 'closed'
                and ledger.load_and_replay(root)['root'] == final['root'])

check('程序自动推导并持久化before，且同路径连续事件按顺序承接', auto_before_is_derived_and_persisted)


def auto_before_recomputed_on_retry():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        doc = ledger.read_json(change)
        for event in doc['events']:
            event.pop('before', None)
        ledger.write_json(change, doc)
        first = ledger.preflight(root, 1, draft, card, volume=1)
        ledger.abort_pending(root, 1)
        doc = ledger.read_json(change)
        # Keep the marker but change the after-value; preflight must recompute
        # from HEAD rather than treating the previously resolved before as user data.
        doc['events'][0]['after'] = {'place_id': 'street', 'certainty': 'known'}
        ledger.write_json(change, doc)
        second = ledger.preflight(root, 1, draft, card, volume=1)
        resolved = ledger.read_json(change)
        return (first['auto_before_count'] == 3
                and second['auto_before_count'] == 3
                and resolved['events'][0]['before'] == {'place_id': 'home', 'certainty': 'known'}
                and second['events_hash'] == ledger.sha256_file(change))

check('取消预检后修改事件，程序可安全重新推导before', auto_before_recomputed_on_retry)


def historical_replay_never_autofills_before():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        doc = ledger.read_json(change)
        for event in doc['events']:
            event.pop('before', None)
        state = ledger.read_json(root/'ledger'/'ulf'/'genesis.json')['state']
        try:
            ledger.validate_and_apply_events(
                state, doc, 1, draft.read_text(encoding='utf-8'), set(),
                expected_source='draft/ch0001.md', derive_auto_before=False)
        except ledger.LedgerError as exc:
            return '历史重放必须保留已解析before' in str(exc)
        return False

check('历史账本重放不得自动修补缺失before', historical_replay_never_autofills_before)


def missing_or_false_evidence_blocks():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        doc = ledger.read_json(change)
        doc['events'][0]['evidence']['anchor'] = '正文不存在的变化'
        ledger.write_json(change, doc)
        try: ledger.preflight(root, 1, draft, card)
        except ledger.LedgerError as exc: return '证据锚句未在对应章节正文中逐字出现' in str(exc)
        return False

check('状态变化没有正文逐字证据锚点时阻塞', missing_or_false_evidence_blocks)


def wrong_evidence_source_blocks():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        doc = ledger.read_json(change)
        doc['events'][0]['evidence']['source'] = 'summary/summary.md'
        ledger.write_json(change, doc)
        try: ledger.preflight(root, 1, draft, card)
        except ledger.LedgerError as exc: return 'evidence.source必须指向本章草稿' in str(exc)
        return False

check('事件证据来源必须指向本章草稿', wrong_evidence_source_blocks)


def chapter_skip_blocks():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        try: ledger.preflight(root, 2, draft, card)
        except ledger.LedgerError as exc: return '不允许跳章/倒序' in str(exc)
        return False

check('章节序号跳跃或倒序时阻塞', chapter_skip_blocks)


def duplicate_event_id_blocks_across_chapters():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        ledger.preflight(root, 1, draft, card)
        (root/'chapters'/'vol01'/'ch0001.md').write_bytes(draft.read_bytes())
        ledger.finalize(root, 1)
        # Make a second chapter whose event ID illegally reuses ch0001-e001.
        draft2 = root/'draft'/'ch0002.md'
        draft2.write_text('# 第0002章\n主角走到了广场。\n', encoding='utf-8')
        card2 = root/'draft'/'ch0002.card.md'; card2.write_text('第0002章', encoding='utf-8')
        doc2 = {'schema':'ulf-events-v2','chapter':2,'no_change_reason':'', 'view_change_reason':'', 'checked_dimensions':['spatial','knowledge','memory','relationships','causality'], 'events':[
            {'id':'ch0001-e001','op':'set','kind':'movement','path':'/characters/hero/location',
             'before':{'place_id':'street','certainty':'known'},'after':{'place_id':'square','certainty':'known'},
             'reason':'人物继续移动到广场',
             'causality':{'mode':'autonomous','caused_by':[],'explanation':'主角自主决定沿街道前往广场。'},
             'evidence':{'source':'draft/ch0002.md','anchor':'主角走到了广场'}}]}
        ledger.write_json(root/'ledger'/'ulf'/'changes'/'ch0002.json', doc2)
        try: ledger.preflight(root, 2, draft2, card2)
        except ledger.LedgerError as exc: return '全链重复' in str(exc)
        return False

check('跨章节重复事件ID时阻塞', duplicate_event_id_blocks_across_chapters)


def published_text_tampering_blocks():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        ledger.preflight(root, 1, draft, card)
        pub = root/'chapters'/'vol01'/'ch0001.md'; pub.write_bytes(draft.read_bytes())
        ledger.finalize(root, 1)
        pub.write_text('# 第0001章\n被事后改写\n', encoding='utf-8')
        try: ledger.load_and_replay(root)
        except ledger.LedgerError as exc: return '正文哈希不一致' in str(exc)
        return False

check('历史正文被事后修改时全链重放阻塞', published_text_tampering_blocks)


def event_ledger_tampering_blocks():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        ledger.preflight(root, 1, draft, card)
        pub = root/'chapters'/'vol01'/'ch0001.md'; pub.write_bytes(draft.read_bytes())
        ledger.finalize(root, 1)
        doc = ledger.read_json(change); doc['events'][0]['after'] = 'hidden'
        ledger.write_json(change, doc)
        try: ledger.load_and_replay(root)
        except ledger.LedgerError as exc: return '事件文件SHA256不一致' in str(exc)
        return False

check('历史事件账本被改写时全链重放阻塞', event_ledger_tampering_blocks)


def snapshot_tampering_blocks():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        ledger.preflight(root, 1, draft, card)
        pub = root/'chapters'/'vol01'/'ch0001.md'; pub.write_bytes(draft.read_bytes())
        ledger.finalize(root, 1)
        ledger.write_json(root/'ledger'/'ulf'/'snapshots'/'ch0001.json', {'forged': True})
        try: ledger.load_and_replay(root)
        except ledger.LedgerError as exc: return '快照与事件重放结果不一致' in str(exc)
        return False

check('派生快照与事件重放结果不一致时阻塞', snapshot_tampering_blocks)



def empty_baseline_rejected():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / 'novel'
        try: ledger.init_project(root, baseline_state={})
        except ledger.LedgerError as exc: return '没有任何已登记的事实' in str(exc)
        return False

check('全空基线不能冒充有效起始状态', empty_baseline_rejected)


def genesis_replacement_detected():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        head = ledger.read_json(root/'ledger'/'ulf'/'HEAD.json')
        genesis = ledger.read_json(root/'ledger'/'ulf'/'genesis.json')
        genesis['state']['characters']['hero']['location'] = {'place_id': 'elsewhere', 'certainty': 'known'}
        ledger.write_json(root/'ledger'/'ulf'/'genesis.json', genesis)
        try: ledger.load_and_replay(root)
        except ledger.LedgerError as exc: return 'HEAD与genesis不匹配' in str(exc)
        return False

check('基线文件被替换时HEAD锚定检查阻塞', genesis_replacement_detected)


def post_preflight_card_change_blocks():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        ledger.preflight(root, 1, draft, card)
        card.write_text('被修改的单章卡', encoding='utf-8')
        pub = root/'chapters'/'vol01'/'ch0001.md'; pub.write_bytes(draft.read_bytes())
        try: ledger.finalize(root, 1)
        except ledger.LedgerError as exc: return '单章卡缺失或SHA256发生变化' in str(exc)
        return False

check('预检后单章卡被修改时发布提交阻塞', post_preflight_card_change_blocks)


def live_view_drift_blocks():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        (root/'state').mkdir()
        state_file = root/'state'/'STATE.md'
        state_file.write_text('第1章之前的状态视图\n', encoding='utf-8')
        ledger.preflight(root, 1, draft, card)
        (root/'chapters'/'vol01'/'ch0001.md').write_bytes(draft.read_bytes())
        ledger.finalize(root, 1)
        state_file.write_text('有人在提交后偷偷改了状态视图\n', encoding='utf-8')
        try: ledger.load_and_replay(root)
        except ledger.LedgerError as exc: return '视图与最近一次提交快照不一致' in str(exc)
        return False

check('发布后活动账本视图漂移时全链状态检查阻塞', live_view_drift_blocks)


def declared_view_change_can_continue():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        (root/'state').mkdir()
        state_file = root/'state'/'STATE.md'
        state_file.write_text('第1章前的状态记录\n', encoding='utf-8')
        ledger.preflight(root, 1, draft, card)
        (root/'chapters'/'vol01'/'ch0001.md').write_bytes(draft.read_bytes())
        ledger.finalize(root, 1)
        state_file.write_text('第2章接续后的状态记录\n', encoding='utf-8')
        draft2 = root/'draft'/'ch0002.md'
        draft2.write_text('# 第0002章\n主角继续处理眼前事务。\n', encoding='utf-8')
        card2 = root/'draft'/'ch0002.card.md'
        card2.write_text('# 单章卡\n第0002章\n', encoding='utf-8')
        change2 = root/'ledger'/'ulf'/'changes'/'ch0002.json'
        ledger.write_json(change2, {'schema':'ulf-events-v2','chapter':2,
            'no_change_reason':'逐项核查人物位置物品债务关系任务伏笔，确认本章无状态变化',
            'view_change_reason':'本章接续并同步更新状态记录', 'checked_dimensions':['spatial','knowledge','memory','relationships','causality'], 'events':[]})
        ledger.preflight(root, 2, draft2, card2)
        (root/'chapters'/'vol01'/'ch0002.md').write_bytes(draft2.read_bytes())
        result = ledger.finalize(root, 2)
        return result['chapter'] == 2 and ledger.load_and_replay(root)['root'] == result['root']

check('项目账本视图变化有明确说明且预检绑定后可连续提交', declared_view_change_can_continue)


def post_preflight_view_change_blocks():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        (root/'state').mkdir()
        state_file = root/'state'/'STATE.md'
        state_file.write_text('预检前状态\n', encoding='utf-8')
        ledger.preflight(root, 1, draft, card)
        state_file.write_text('预检之后被替换的状态\n', encoding='utf-8')
        (root/'chapters'/'vol01'/'ch0001.md').write_bytes(draft.read_bytes())
        try: ledger.finalize(root, 1)
        except ledger.LedgerError as exc: return '预检后项目账本/状态/计划' in str(exc)
        return False

check('预检后修改项目状态文件时正式发布提交阻塞', post_preflight_view_change_blocks)


def archive_tampering_blocks():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        (root/'state').mkdir()
        source = root/'state'/'STATE.md'
        source.write_text('状态快照原文\n', encoding='utf-8')
        ledger.preflight(root, 1, draft, card)
        (root/'chapters'/'vol01'/'ch0001.md').write_bytes(draft.read_bytes())
        ledger.finalize(root, 1)
        archived = root/'ledger'/'ulf'/'archive'/'ch0001'/'files'/'state'/'STATE.md'
        archived.write_text('篡改归档内容\n', encoding='utf-8')
        try: ledger.load_and_replay(root)
        except ledger.LedgerError as exc: return '归档文件缺失或被修改' in str(exc)
        return False

check('历史账本归档文件被篡改时全链重放阻塞', archive_tampering_blocks)


def pending_views_hash_tampering_blocks():
    with tempfile.TemporaryDirectory() as td:
        root, draft, card, change = make_project(td)
        (root/'state').mkdir()
        (root/'state'/'STATE.md').write_text('稳定状态\n', encoding='utf-8')
        ledger.preflight(root, 1, draft, card)
        pending_path = root/'ledger'/'ulf'/'pending'/'ch0001.json'
        pending = ledger.read_json(pending_path)
        pending['views_hash'] = '0' * 64
        ledger.write_json(pending_path, pending)
        (root/'chapters'/'vol01'/'ch0001.md').write_bytes(draft.read_bytes())
        try: ledger.finalize(root, 1)
        except ledger.LedgerError as exc: return '预检后项目账本/状态/计划' in str(exc) or '根指纹' in str(exc)
        return False

check('待发布证书中的项目视图指纹被篡改时提交阻塞', pending_views_hash_tampering_blocks)

failed = 0
for name, ok, detail in TESTS:
    print(('PASS' if ok else 'FAIL') + '｜' + name + (('｜'+detail) if detail else ''))
    failed += not ok
print(f'ULF连续账本引擎测试：{len(TESTS)-failed}/{len(TESTS)}通过；失败{failed}')
raise SystemExit(1 if failed else 0)
