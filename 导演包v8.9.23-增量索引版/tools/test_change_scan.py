#!/usr/bin/env python3
"""Regression tests for deterministic prose-change candidate scanning/review."""
from pathlib import Path
import json
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import change_scan
import ledger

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
            'tracked_characters': ['hero'],
            'strict_spatial': True,
        },
        'characters': {
            'hero': {
                'name': '林远', 'aliases': ['小林'],
                'location': {'place_id': 'home', 'certainty': 'known'},
                'knowledge': {}, 'memory': {},
            }
        },
        'items': {'key': {'name': '铜钥匙', 'holder': 'hero'}},
        'locations': {
            'home': {'name': '旧屋', 'zones': [], 'connections': {'street': True}},
            'street': {'name': '街口', 'zones': [], 'connections': {'home': True}},
        },
        'relationships': {}, 'timeline': {'world_clock': {'tick': 0, 'label': '起点'}},
        'world_facts': {},
    }


def make_project(tmp: Path):
    (tmp / 'draft').mkdir(parents=True)
    state_path = tmp / 'baseline.json'
    state_path.write_text(json.dumps(baseline(), ensure_ascii=False), encoding='utf-8')
    ledger.init_project(tmp, 0, baseline(), '新书起点基线')
    draft = tmp / 'draft' / 'ch0001.md'
    draft.write_text('第1章 旧屋\n\n林远从旧屋走到了街口。\n林远把铜钥匙递给了守门人。\n', encoding='utf-8')
    return draft


def scan_detects_entities_and_state_cues():
    mentions, cues = change_scan._scan_sentence('林远把铜钥匙递给了守门人。', change_scan._entity_catalog(baseline()))
    return any(x['id'] == 'hero' for x in mentions) and any(x['id'] == 'key' for x in mentions) and 'inventory' in cues

check('可识别基线人物/物品，并发现物品交接线索', scan_detects_entities_and_state_cues)


def scan_writes_machine_and_readable_reviews():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        draft = make_project(tmp)
        result = change_scan.scan(tmp, draft, 1)
        doc = json.loads(result['json'].read_text(encoding='utf-8'))
        report = result['markdown'].read_text(encoding='utf-8')
        return result['count'] >= 2 and doc['schema'] == change_scan.SCHEMA and '林远' in report and '铜钥匙' in report

check('正文扫描会生成机器审阅JSON和可读报告', scan_writes_machine_and_readable_reviews)


def review_files_are_in_project_archive_views():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        draft = make_project(root)
        change_scan.scan(root, draft, 1)
        paths = {x['path'] for x in ledger.current_ledger_views_manifest(root)}
        return ('ledger/change_candidates/ch0001.json' in paths
                and 'ledger/change_candidates/ch0001.md' in paths)

check('候选审阅JSON和报告进入项目视图归档范围', review_files_are_in_project_archive_views)


def audit_passes_confirmed_event_links():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        draft = make_project(root)
        scanned = change_scan.scan(root, draft, 1)
        review = json.loads(scanned['json'].read_text(encoding='utf-8'))
        target = next(x for x in review['candidates'] if 'spatial' in x['dimensions'])
        target['decision'] = 'confirmed'
        target['event_ids'] = ['ch0001-e001']
        for item in review['candidates']:
            if item is not target:
                item['decision'] = 'dismissed'
                item['resolution_note'] = '此处只是叙述背景，没有发生持有人变化'
        review['dimension_review'] = {x: True for x in change_scan.DIMENSIONS}
        review['new_character_reviewed'] = True
        review['manual_review_note'] = '已逐项复核本章五维状态，未发现扫描器遗漏变化。'
        change_scan._write_json(scanned['json'], review)
        change_path = root / 'ledger' / 'ulf' / 'changes' / 'ch0001.json'
        event = {
            'id': 'ch0001-e001', 'kind': 'movement',
            'evidence': {'source': 'draft/ch0001.md', 'anchor': '林远从旧屋走到了街口'}
        }
        # Select a spatial candidate and make the evidence exactly match it.
        target['text'] = '林远从旧屋走到了街口。'
        target['anchor'] = '林远从旧屋走到了街口。'
        target['dimensions'] = ['spatial']
        target['entities'] = [{'type': 'character', 'id': 'hero', 'name': '林远'}]
        target['cues'] = {'spatial': ['走到了']}
        review['candidates'] = [target]
        change_scan._write_json(scanned['json'], review)
        event['evidence']['anchor'] = '林远从旧屋走到了街口'
        change_path.write_text(json.dumps({
            'schema': 'ulf-events-v2', 'chapter': 1, 'no_change_reason': '',
            'view_change_reason': '', 'checked_dimensions': list(change_scan.DIMENSIONS), 'events': [event]
        }, ensure_ascii=False), encoding='utf-8')
        result = change_scan.audit(root, draft, 1)
        return result['confirmed'] == 1 and result['event_count'] == 1

check('候选确认、事件ID、kind和正文锚点可通过审计', audit_passes_confirmed_event_links)


def audit_blocks_stale_draft_hash():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        draft = make_project(root)
        change_scan.scan(root, draft, 1)
        draft.write_text(draft.read_text(encoding='utf-8') + '林远又想起了那件事。\n', encoding='utf-8')
        try:
            change_scan.audit(root, draft, 1)
        except change_scan.ScanError as exc:
            return 'SHA256' in str(exc)
        return False

check('正文修改后旧扫描清单会被判定过期', audit_blocks_stale_draft_hash)


def rescan_resets_old_decisions_and_preserves_manual_candidates():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        draft = make_project(root)
        first = change_scan.scan(root, draft, 1)
        doc = json.loads(first['json'].read_text(encoding='utf-8'))
        doc['candidates'][0]['decision'] = 'confirmed'
        doc['candidates'][0]['event_ids'] = ['ch0001-e001']
        doc['candidates'].append({
            'id': 'manual-0001', 'origin': 'manual', 'line': 4,
            'text': '林远没有回头。', 'anchor': '林远没有回头', 'entities': [],
            'dimensions': ['causality'], 'cues': {'manual': ['人工补充']},
            'decision': 'confirmed', 'event_ids': ['ch0001-e002'], 'resolution_note': ''
        })
        change_scan._write_json(first['json'], doc)
        draft.write_text(draft.read_text(encoding='utf-8') + '林远没有回头。\n', encoding='utf-8')
        second = change_scan.scan(root, draft, 1)
        rescanned = json.loads(second['json'].read_text(encoding='utf-8'))
        manual = next((x for x in rescanned['candidates'] if x['id'] == 'manual-0001'), None)
        return (manual is not None and manual['decision'] == 'pending' and manual['event_ids'] == []
                and all(x['decision'] == 'pending' for x in rescanned['candidates']))

check('正文任何改动都会重置语义确认，并保留仍存在的人工候选待复核', rescan_resets_old_decisions_and_preserves_manual_candidates)


def audit_blocks_unreviewed_and_missing_event_link():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        draft = make_project(root)
        scanned = change_scan.scan(root, draft, 1)
        doc = json.loads(scanned['json'].read_text(encoding='utf-8'))
        doc['dimension_review'] = {x: True for x in change_scan.DIMENSIONS}
        doc['new_character_reviewed'] = True
        doc['manual_review_note'] = '完成全维度人工核查，没有遗漏。'
        change_scan._write_json(scanned['json'], doc)
        try:
            change_scan.audit(root, draft, 1)
        except change_scan.ScanError as exc:
            return '尚未审阅' in str(exc)
        return False

check('未逐条审阅候选项会被阻断', audit_blocks_unreviewed_and_missing_event_link)


def audit_blocks_event_without_candidate():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        draft = make_project(root)
        scanned = change_scan.scan(root, draft, 1)
        doc = json.loads(scanned['json'].read_text(encoding='utf-8'))
        doc['dimension_review'] = {x: True for x in change_scan.DIMENSIONS}
        doc['new_character_reviewed'] = True
        doc['manual_review_note'] = '完成五维人工核查，没有机器未识别变化。'
        for item in doc['candidates']:
            item['decision'] = 'dismissed'
            item['resolution_note'] = '此处没有发生实际状态改变'
        change_scan._write_json(scanned['json'], doc)
        event = {'id': 'ch0001-e001', 'kind': 'movement', 'evidence': {'source': 'draft/ch0001.md', 'anchor': '林远从旧屋走到了街口'}}
        (root / 'ledger' / 'ulf' / 'changes' / 'ch0001.json').write_text(json.dumps({
            'schema': 'ulf-events-v2', 'chapter': 1, 'no_change_reason': '', 'view_change_reason': '',
            'checked_dimensions': list(change_scan.DIMENSIONS), 'events': [event]
        }, ensure_ascii=False), encoding='utf-8')
        try:
            change_scan.audit(root, draft, 1)
        except change_scan.ScanError as exc:
            return '没有关联到候选' in str(exc)
        return False

check('未挂接任何候选审阅项的事件会被要求补充人工候选', audit_blocks_event_without_candidate)



def quick_check_needs_no_review_files_and_reports_only_uncovered_cues():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        draft = make_project(root)
        change_path = root / 'ledger' / 'ulf' / 'changes' / 'ch0001.json'
        change_path.write_text(json.dumps({
            'schema': 'ulf-events-v2', 'chapter': 1, 'no_change_reason': '',
            'view_change_reason': '', 'checked_dimensions': list(change_scan.DIMENSIONS),
            'events': [{
                'id': 'ch0001-e001', 'kind': 'movement', 'path': '/characters/hero/location',
                'evidence': {'source': 'draft/ch0001.md', 'anchor': '林远从旧屋走到了街口'}
            }]
        }, ensure_ascii=False), encoding='utf-8')
        result = change_scan.quick_check(root, draft, 1)
        # Movement is matched automatically; the separate inventory cue is
        # surfaced as one hint, with no review JSON/markdown created.
        return (result['candidate_count'] >= 2 and result['covered_count'] == 1
                and len(result['hints']) == 1
                and 'inventory' in result['hints'][0]['missing_dimensions']
                and not (root / 'ledger' / 'change_candidates').exists())

check('快路径无需候选审阅文件，已挂账线索自动匹配，只提示未挂账项', quick_check_needs_no_review_files_and_reports_only_uncovered_cues)


def quick_check_is_advisory_for_false_positive_sentences():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        draft = make_project(root)
        change_path = root / 'ledger' / 'ulf' / 'changes' / 'ch0001.json'
        change_path.write_text(json.dumps({
            'schema': 'ulf-events-v2', 'chapter': 1, 'no_change_reason': '',
            'view_change_reason': '', 'checked_dimensions': list(change_scan.DIMENSIONS),
            'events': []
        }, ensure_ascii=False), encoding='utf-8')
        result = change_scan.quick_check(root, draft, 1)
        # A prose cue can be hypothetical or negated. The quick pass reports
        # it but does not mutate files or declare it a fact.
        before = draft.read_bytes()
        return (len(result['hints']) > 0 and draft.read_bytes() == before
                and not (root / 'ledger' / 'change_candidates').exists())

check('未挂账线索仅作只读提示，不自动认定事实也不生成重复表', quick_check_is_advisory_for_false_positive_sentences)



def quick_check_does_not_match_event_for_wrong_entity():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        draft = make_project(root)
        change_path = root / 'ledger' / 'ulf' / 'changes' / 'ch0001.json'
        change_path.write_text(json.dumps({
            'schema': 'ulf-events-v2', 'chapter': 1, 'no_change_reason': '',
            'view_change_reason': '', 'checked_dimensions': list(change_scan.DIMENSIONS),
            'events': [{
                'id': 'ch0001-e001', 'kind': 'movement', 'path': '/characters/someone_else/location',
                'evidence': {'source': 'draft/ch0001.md', 'anchor': '林远从旧屋走到了街口'}
            }]
        }, ensure_ascii=False), encoding='utf-8')
        result = change_scan.quick_check(root, draft, 1, state=baseline())
        spatial_hint = next((x for x in result['hints'] if 'spatial' in x['missing_dimensions']), None)
        return spatial_hint is not None

check('同句但登记的是别的人物时，不得误判为空间变化已挂账', quick_check_does_not_match_event_for_wrong_entity)

def quick_check_reuses_preflight_state_without_replaying_history():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        draft = make_project(root)
        change_path = root / 'ledger' / 'ulf' / 'changes' / 'ch0001.json'
        change_path.write_text(json.dumps({
            'schema': 'ulf-events-v2', 'chapter': 1, 'no_change_reason': '',
            'view_change_reason': '', 'checked_dimensions': list(change_scan.DIMENSIONS),
            'events': []
        }, ensure_ascii=False), encoding='utf-8')
        old_loader = change_scan._load_ledger
        change_scan._load_ledger = lambda: (_ for _ in ()).throw(AssertionError('不应重复重放历史'))
        try:
            result = change_scan.quick_check(root, draft, 1, state=baseline())
            return result['candidate_count'] >= 2
        finally:
            change_scan._load_ledger = old_loader

check('快速对照复用ULF预检已读取的状态，不重复重放历史链', quick_check_reuses_preflight_state_without_replaying_history)

if __name__ == '__main__':
    for name, ok, detail in RESULTS:
        print(('PASS｜' if ok else 'FAIL｜') + name + (f'｜{detail}' if detail else ''))
    failed = sum(1 for _, ok, _ in RESULTS if not ok)
    print(f'正文变化扫描与快路径测试：{len(RESULTS)-failed}/{len(RESULTS)}通过')
    raise SystemExit(1 if failed else 0)
