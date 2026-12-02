#!/usr/bin/env python3
"""v8.9 弧末大扫门禁测试：无证书不开新弧、证书签发与复核、签发后篡改被发现。"""
import hashlib
import json
import tempfile
from pathlib import Path

import change_scan

RESULTS = []
DIMS = ('spatial', 'knowledge', 'memory', 'relationships', 'causality')


def check(name, fn):
    try:
        ok = bool(fn()); detail = ''
    except Exception as exc:
        ok = False; detail = f'{type(exc).__name__}: {exc}'
    RESULTS.append((name, ok, detail))


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def build_project(td, unresolved=False):
    root = Path(td) / 'novel'
    (root / 'chapters' / 'vol01').mkdir(parents=True)
    texts = {1: '# 第一章\n正文内容第一章。\n', 2: '# 第二章\n正文内容第二章。\n'}
    for chapter, text in texts.items():
        (root / 'chapters' / 'vol01' / f'ch{chapter:04d}.md').write_text(text, encoding='utf-8')
        write_json(root / 'ledger' / 'ulf' / 'changes' / f'ch{chapter:04d}.json',
                   {'schema': 'ulf-events-v2', 'chapter': chapter, 'events': []})
        candidates = []
        if chapter == 2:
            item = {'id': 'c0001', 'origin': 'scanner', 'decision': 'dismissed',
                    'resolution_note': '扫描误报：此处只是比喻说法', 'event_ids': []}
            if unresolved:
                item = {'id': 'c0001', 'origin': 'scanner'}
            candidates = [item]
        write_json(root / 'ledger' / 'change_candidates' / f'ch{chapter:04d}.json', {
            'schema': 'ulf-change-candidates-v1', 'chapter': chapter,
            'draft': f'draft/ch{chapter:04d}.md',
            'draft_sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(),
            'dimension_review': {d: True for d in DIMS},
            'new_character_reviewed': True,
            'manual_review_note': '已逐条核对扫描候选与正文变化',
            'candidates': candidates})
    write_json(root / 'ledger' / 'ulf' / 'arcs.json', {
        'schema': 'ulf-arcs-v1',
        'arcs': [{'arc': 1, 'from_chapter': 1, 'to_chapter': 2},
                 {'arc': 2, 'from_chapter': 3, 'to_chapter': 4}]})
    return root


def gate_flow():
    with tempfile.TemporaryDirectory() as td:
        root = build_project(td)
        # 非首章不触发门禁
        if change_scan.arc_gate_check(root, 2) is not None:
            return False
        # 无证书时新弧首章被拦
        try:
            change_scan.arc_gate_check(root, 3)
            return False
        except change_scan.ScanError:
            pass
        # 签发后放行
        cert = change_scan.certify_arc(root, 1)
        if cert['unresolved'] != 0 or cert['chapters'][1]['dismissed'] != 1:
            return False
        gate = change_scan.arc_gate_check(root, 3)
        if not gate or gate['arc'] != 1:
            return False
        # 签发后改动候选清单 → 复核失败
        path = root / 'ledger' / 'change_candidates' / 'ch0001.json'
        doc = json.loads(path.read_text(encoding='utf-8'))
        doc['manual_review_note'] = '事后被改动的复核说明文字'
        path.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        try:
            change_scan.arc_gate_check(root, 3)
            return False
        except change_scan.ScanError:
            return True


def unresolved_blocks_certify():
    with tempfile.TemporaryDirectory() as td:
        root = build_project(td, unresolved=True)
        try:
            change_scan.certify_arc(root, 1)
            return False
        except change_scan.ScanError:
            return True


def no_arcs_no_gate():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / 'novel'
        root.mkdir()
        return change_scan.arc_gate_check(root, 5) is None


check('弧门禁全流程：缺证书拦、签发放行、事后篡改被发现', gate_flow)
check('候选未处置完毕不得签发证书', unresolved_blocks_certify)
check('未声明弧界时门禁停用', no_arcs_no_gate)

failed = 0
for name, ok, detail in RESULTS:
    print(('PASS' if ok else 'FAIL') + '｜' + name + (('｜' + detail) if detail else ''))
    failed += not ok
print(f'弧末大扫门禁测试：{len(RESULTS) - failed}/{len(RESULTS)}通过；失败{failed}')
raise SystemExit(1 if failed else 0)
