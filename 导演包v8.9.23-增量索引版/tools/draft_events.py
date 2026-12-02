#!/usr/bin/env python3
"""v8.9 事件文件减负：脚本起草事件骨架，执行者只审增量与签字。

两路供料：
1. 计划编译：结构化章计划（templates/章事件计划.template.json）逐项编译为
   事件骨架——编号、before_auto、因果结构、checked_dimensions、观察型知识的
   source_event_id 自指、learned_chapter 等可推导字段全部由脚本填好。
2. 锚点匹配：按计划里的 anchor_hint 在正文中定位整句作为 evidence.anchor；
   找不到的事件在报告中标为待人工处理（其 anchor 故意写成 TODO 占位，
   预检必然拦下，逼人工只看异常处——分层审核）。

写手在计划里只需给：kind/path/after/reason/anchor_hint（及可选的
caused_by_index、explanation）。已存在且已有事件的事件文件拒绝覆盖（--force 除外）。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

PLAN_SCHEMA = 'ulf-chapter-plan-v1'
DIMS = ['spatial', 'knowledge', 'memory', 'relationships', 'causality']
SENTENCE_END = re.compile(r'(?<=[。！？!?；;\n])')


class DraftError(ValueError):
    pass


def _load_ledger():
    path = Path(__file__).resolve().parent / 'ledger.py'
    spec = importlib.util.spec_from_file_location('draft_events_ledger', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _find_anchor(text: str, hint: str) -> str | None:
    """按 hint 在正文中定位所在整句作为锚点；找不到返回 None。"""
    if not hint:
        return None
    idx = text.find(hint)
    if idx == -1:
        return None
    start = 0
    for match in SENTENCE_END.finditer(text, 0, idx + 1):
        start = match.end()
    end_match = SENTENCE_END.search(text, idx)
    end = end_match.end() if end_match else len(text)
    sentence = text[start:end].strip()
    if len(sentence) >= 6 and sentence == sentence.strip():
        return sentence
    window = text[max(0, idx - 10): idx + len(hint) + 10].strip()
    return window if len(window) >= 6 else None


def build(root: Path, chapter: int, plan: dict, draft_text: str,
          state_before: dict | None = None) -> tuple[dict, dict]:
    """把结构化章计划编译为 ULF 事件文件内容；返回 (事件文档, 起草报告)。"""
    if not isinstance(plan, dict) or plan.get('schema') != PLAN_SCHEMA:
        raise DraftError(f'章计划schema必须是{PLAN_SCHEMA}')
    if plan.get('chapter') != chapter:
        raise DraftError(f'章计划章号{plan.get("chapter")}与目标章号{chapter}不一致')
    planned = plan.get('events')
    if not isinstance(planned, list) or not planned:
        raise DraftError('章计划events必须是非空数组；本章确无变化时请手写no_change_reason，不要用空计划起草')
    events = []
    todos = []
    warnings = []
    ids = [f'ch{chapter:04d}-e{i + 1:03d}' for i in range(len(planned))]
    characters = (state_before or {}).get('characters', {})
    items = (state_before or {}).get('items', {})
    for index, entry in enumerate(planned):
        if not isinstance(entry, dict):
            raise DraftError(f'章计划第{index + 1}项必须是对象')
        for field in ('kind', 'path', 'after', 'reason'):
            if field not in entry:
                raise DraftError(f'章计划第{index + 1}项缺少{field}')
        event_id = ids[index]
        after = json.loads(json.dumps(entry['after'], ensure_ascii=False))
        # 可推导字段自动补齐：观察型知识的来源自指、学习章号。
        if entry['kind'] == 'knowledge' and isinstance(after, dict):
            if after.get('source_type') == 'observation' and not after.get('source_event_id'):
                after['source_event_id'] = event_id
            if 'learned_chapter' not in after:
                after['learned_chapter'] = chapter
        caused_by_index = entry.get('caused_by_index')
        if caused_by_index is not None:
            if not isinstance(caused_by_index, int) or not 0 <= caused_by_index < index:
                raise DraftError(f'章计划第{index + 1}项caused_by_index必须指向更早的计划项序号')
            causality = {'mode': 'triggered', 'caused_by': [ids[caused_by_index]],
                         'explanation': entry.get('explanation') or entry['reason']}
        else:
            causality = {'mode': 'autonomous', 'caused_by': [],
                         'explanation': entry.get('explanation') or entry['reason']}
        if len(causality['explanation'].strip()) < 8:
            causality['explanation'] = causality['explanation'] + '（按章计划登记执行）'
        anchor = _find_anchor(draft_text, entry.get('anchor_hint', ''))
        if anchor is None:
            anchor = f'TODO锚点未匹配：{entry.get("anchor_hint", "")}'
            todos.append({'event_id': event_id, 'issue': '锚点未在正文中按hint找到，须人工指定evidence.anchor',
                          'anchor_hint': entry.get('anchor_hint', '')})
        path = entry['path']
        if isinstance(path, str) and path.startswith('/characters/'):
            char_id = path.split('/')[2] if len(path.split('/')) > 2 else ''
            if state_before is not None and char_id and char_id not in characters:
                warnings.append({'event_id': event_id, 'issue': f'路径角色{char_id}不在当前状态中（新角色须先走character事件）'})
        if isinstance(path, str) and path.startswith('/items/'):
            item_id = path.split('/')[2] if len(path.split('/')) > 2 else ''
            if state_before is not None and item_id and item_id not in items:
                warnings.append({'event_id': event_id, 'issue': f'路径物品{item_id}不在当前状态中'})
        events.append({
            'id': event_id,
            'op': entry.get('op', 'set'),
            'kind': entry['kind'],
            'path': path,
            'before_auto': True,
            'after': after,
            'reason': entry['reason'],
            'causality': causality,
            'evidence': {'source': entry.get('source', ''), 'anchor': anchor},
        })
    doc = {'schema': 'ulf-events-v2', 'chapter': chapter, 'no_change_reason': '',
           'view_change_reason': plan.get('view_change_reason', ''),
           'checked_dimensions': DIMS, 'events': events}
    report = {'events': len(events), 'anchors_matched': len(events) - len(todos),
              'todos': todos, 'warnings': warnings}
    return doc, report


def draft(root: Path, chapter: int, plan_path: Path, draft_path: Path,
          force: bool = False) -> dict:
    root = root.expanduser().resolve()
    ledger = _load_ledger()
    replay = ledger.load_and_replay(root, check_live_views=False)
    if chapter != replay['chapter'] + 1:
        raise DraftError(f'当前ULF HEAD为第{replay["chapter"]}章；起草目标应为下一章第{replay["chapter"] + 1}章')
    plan = json.loads(plan_path.read_text(encoding='utf-8'))
    draft_text = draft_path.read_text(encoding='utf-8')
    try:
        draft_rel = draft_path.expanduser().resolve().relative_to(root).as_posix()
    except ValueError:
        draft_rel = None
    doc, report = build(root, chapter, plan, draft_text, state_before=replay['state'])
    for event in doc['events']:
        if not event['evidence']['source']:
            event['evidence']['source'] = draft_rel or ''
    change_path = root / 'ledger' / 'ulf' / 'changes' / f'ch{chapter:04d}.json'
    if change_path.is_file() and not force:
        existing = json.loads(change_path.read_text(encoding='utf-8'))
        if isinstance(existing, dict) and existing.get('events'):
            raise DraftError('本章事件文件已有事件，拒绝覆盖；确认要以计划重起草时加 --force')
    change_path.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_json(change_path, doc)
    report['change_path'] = str(change_path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description='v8.9 事件文件脚本起草')
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('draft', help='按结构化章计划起草本章事件文件骨架')
    p.add_argument('--root', required=True)
    p.add_argument('--chapter', type=int, required=True)
    p.add_argument('--plan', required=True)
    p.add_argument('--draft', required=True)
    p.add_argument('--force', action='store_true')
    args = parser.parse_args()
    try:
        report = draft(Path(args.root), args.chapter, Path(args.plan), Path(args.draft),
                       force=args.force)
    except Exception as exc:
        print(f'DRAFT_FAIL｜{exc}', file=sys.stderr)
        return 1
    print(f'DRAFT_EVENTS｜事件={report["events"]}条｜锚点自动匹配={report["anchors_matched"]}条｜待人工={len(report["todos"])}条')
    for todo in report['todos']:
        print(f'DRAFT_TODO｜{todo["event_id"]}｜{todo["issue"]}｜hint={todo["anchor_hint"]}')
    for warning in report['warnings']:
        print(f'DRAFT_WARN｜{warning["event_id"]}｜{warning["issue"]}')
    print(f'DRAFT_FILE｜{report["change_path"]}')
    print('下一步：只处理 DRAFT_TODO 与计划外增量，其余字段已由脚本填好；处理完运行 releasecheck prepublish。')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
