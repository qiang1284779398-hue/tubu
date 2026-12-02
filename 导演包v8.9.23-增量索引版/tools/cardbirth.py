#!/usr/bin/env python3
"""v8.9.3 卡账同步：建卡出生检查与卡注册册。

总纲（v8.9.3 李哥定）：卡即标准，从第一张建起生效；后文与卡冲突默认后文错；
改卡走变化记录留痕；首访先建卡再写正文，不许正文先行、卡后补。

本工具管「建卡那一刻」：一张卡（场景卡/地点卡/人物卡的机器可读注册件）在成为
真值源之前，必须过出生检查三查——
  1. 撞登记：卡引用的地点/人物必须已在 ULF 状态登记；新地点必须经 connections
     挂上既有地点图；卡上登记的 steps 不得与地点图已登记边冲突。
  2. 出处锚点：每个承重条目（bearing=true）必须带出处——正文出处（已发布章号＋
     逐字锚句，工具回原文验存在）或计划出处（计划文件路径，工具验文件存在）
     或基线出处（baseline_ref）。无出处条目不得当既定事实入卡。
  3. 卡组对表：同一 card_id 复注册时，已有条目值不得静默改动；改动必须在
     changes 里留痕（key＋至少8字原因＋变更章号=本次注册章号）。
三查全过才入册。入册记录进 ledger/cards/registry.json 哈希链，事后改册断链，
releasecheck 预检验链。注册册位于 ULF 视图归档范围内，入册属视图变更，
下一章事件文件须以 view_change_reason 承接（与活账登记册同口径）。

边界（不许假装）：本工具验的是卡与已登记事实、出处原文、既有卡组之间的一致性；
卡里条目的语义对错（这个场景「应该」长什么样）机器判不了，靠周期通读抽查。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

GENESIS = 'cards-genesis'
SCHEMA = 'ulf-cards-v1'
FILING_SCHEMA = 'ulf-card-filing-v1'
CARD_KINDS = {'scene', 'place', 'person'}


class CardError(ValueError):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise CardError(message)


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8')


def _entry_hash(prev: str, record: dict) -> str:
    body = {k: v for k, v in record.items() if k != 'entry_hash'}
    return hashlib.sha256(prev.encode('utf-8') + canonical_bytes(body)).hexdigest()


def cards_dir(root: Path) -> Path:
    return root / 'ledger' / 'cards'


def registry_path(root: Path) -> Path:
    return cards_dir(root) / 'registry.json'


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_bytes(value) + b'\n')


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding='utf-8'))


def init_registry(root: Path) -> dict:
    path = registry_path(root)
    _need(not path.exists(), '卡注册册已存在，不得重复初始化')
    registry = {'schema': SCHEMA, 'head_hash': GENESIS, 'cards': []}
    _write_json(path, registry)
    return registry


def load_registry(root: Path) -> dict | None:
    path = registry_path(root)
    if not path.is_file():
        return None
    registry = _read_json(path)
    _need(isinstance(registry, dict) and registry.get('schema') == SCHEMA,
          '卡注册册格式非法')
    head = GENESIS
    for record in registry.get('cards', []):
        head = _entry_hash(head, record)
        _need(record.get('entry_hash') == head, '卡注册册哈希链断裂：登记内容被事后修改')
    _need(registry.get('head_hash') == head, '卡注册册head_hash不一致')
    return registry


def verify_registry(root: Path) -> str | None:
    """releasecheck 入口：返回问题字符串；无注册册或链完好返回 None。"""
    if not registry_path(root).is_file():
        return None
    try:
        load_registry(root)
    except (CardError, ValueError, OSError) as exc:
        return str(exc)
    return None


def current_cards(registry: dict) -> dict:
    """按入册顺序折叠出每张卡的现行条目视图（后注册的同 key 条目覆盖先前值，
    覆盖合法性已在注册时由变化记录把关）。"""
    view: dict[str, dict] = {}
    for record in registry.get('cards', []):
        card = view.setdefault(record['card_id'], {
            'kind': record['kind'], 'place_id': record.get('place_id'),
            'subject_id': record.get('subject_id'), 'entries': {},
            'filed_chapters': []})
        card['filed_chapters'].append(record['chapter'])
        for entry in record.get('entries', []):
            card['entries'][entry['key']] = entry.get('value')
    return view


def _load_state(root: Path) -> dict:
    """取当前 ULF 状态：优先最新快照，其次 genesis 基线。"""
    snapshots = sorted((root / 'ledger' / 'ulf' / 'snapshots').glob('ch*.json'))
    if snapshots:
        data = _read_json(snapshots[-1])
        if isinstance(data, dict):
            return data
    genesis = root / 'ledger' / 'ulf' / 'genesis.json'
    if genesis.is_file():
        data = _read_json(genesis)
        if isinstance(data, dict):
            state = data.get('state')
            return state if isinstance(state, dict) else data
    return {}


def _published_text(root: Path, chapter: int) -> str | None:
    for path in sorted(root.glob(f'chapters/vol*/ch{chapter:04d}.md')):
        return path.read_text(encoding='utf-8')
    return None


def _graph_steps(locations: dict, a: str, b: str) -> int | None:
    loc = locations.get(a)
    if isinstance(loc, dict):
        edge = (loc.get('connections') or {}).get(b)
        if isinstance(edge, dict) and isinstance(edge.get('steps'), int):
            return edge['steps']
    return None


def _validate_filing(raw: Any) -> dict:
    _need(isinstance(raw, dict), '卡注册件必须是对象')
    _need(isinstance(raw.get('card_id'), str) and raw['card_id'].strip(),
          '卡注册件缺少card_id')
    _need(raw.get('kind') in CARD_KINDS, f"卡注册件kind必须是{sorted(CARD_KINDS)}之一")
    _need(isinstance(raw.get('chapter'), int) and raw['chapter'] >= 1,
          '卡注册件chapter必须是≥1的整数（建卡所在章，首访章）')
    entries = raw.get('entries')
    _need(isinstance(entries, list) and entries, '卡注册件entries必须是非空数组')
    for idx, entry in enumerate(entries):
        _need(isinstance(entry, dict) and isinstance(entry.get('key'), str)
              and entry['key'].strip(), f'条目{idx + 1}缺少key')
        _need('value' in entry, f"条目{entry['key']!r}缺少value")
    changes = raw.get('changes', [])
    _need(isinstance(changes, list), '卡注册件changes必须是数组')
    for change in changes:
        _need(isinstance(change, dict) and isinstance(change.get('key'), str),
              '变化记录每条必须含key')
        _need(isinstance(change.get('reason'), str) and len(change['reason'].strip()) >= 8,
              f"变化记录{change.get('key')!r}的reason至少8字（为什么改卡）")
        _need(change.get('chapter') == raw['chapter'],
              f"变化记录{change.get('key')!r}的chapter必须等于本次注册章号（改卡当章留痕）")
    if raw['kind'] in {'scene', 'place'}:
        _need(isinstance(raw.get('place_id'), str) and raw['place_id'].strip(),
              '场景/地点卡必须给place_id')
    if raw['kind'] == 'person':
        _need(isinstance(raw.get('subject_id'), str) and raw['subject_id'].strip(),
              '人物卡必须给subject_id')
    return raw


def _check_provenance(root: Path, filing: dict) -> None:
    """出处查：承重条目必须有出处，且出处可验。"""
    for entry in filing['entries']:
        if not entry.get('bearing'):
            continue
        key = entry['key']
        source = entry.get('source')
        _need(isinstance(source, dict), f'承重条目{key!r}缺少出处source（无出处不得入卡当真值）')
        stype = source.get('type')
        if stype == 'text':
            chapter = source.get('chapter')
            anchor = source.get('anchor')
            _need(isinstance(chapter, int) and isinstance(anchor, str) and anchor.strip(),
                  f'承重条目{key!r}的正文出处必须含chapter与anchor')
            _need(chapter < filing['chapter'],
                  f'承重条目{key!r}的正文出处章（第{chapter}章）必须早于建卡章'
                  f"（第{filing['chapter']}章）：首访先建卡，出处只能引已发布正文或计划")
            text = _published_text(root, chapter)
            _need(text is not None, f'承重条目{key!r}的出处章第{chapter}章未发布，无法验锚')
            _need(anchor in text, f'承重条目{key!r}的锚句在第{chapter}章正文中不存在（出处造假或记错）')
        elif stype == 'plan':
            ref = source.get('ref')
            _need(isinstance(ref, str) and ref.strip(),
                  f'承重条目{key!r}的计划出处必须含ref路径')
            _need((root / ref).is_file(), f'承重条目{key!r}的计划出处文件不存在：{ref}')
        elif stype == 'baseline':
            _need(isinstance(source.get('ref'), str) and source['ref'].strip(),
                  f'承重条目{key!r}的基线出处必须含ref')
        else:
            _need(False, f'承重条目{key!r}的出处type非法：{stype!r}（须为text/plan/baseline）')


def _check_registration(state: dict, filing: dict) -> None:
    """撞登记查：引用对象须已登记；新地点须挂图；steps 不得与图上已登记边冲突。"""
    locations = state.get('locations', {})
    characters = state.get('characters', {})
    if filing['kind'] == 'person':
        _need(filing['subject_id'] in characters,
              f"人物卡主体{filing['subject_id']!r}未在ULF登记（先登记角色再建卡）")
        return
    place_id = filing['place_id']
    connections = filing.get('connections') or []
    _need(isinstance(connections, list), 'connections必须是数组')
    if place_id in locations:
        for conn in connections:
            _need(isinstance(conn, dict) and conn.get('to') in locations,
                  f"连接目标{conn.get('to')!r}未登记")
    else:
        _need(connections,
              f'地点{place_id!r}未登记且未给connections：新地点建卡必须声明与既有地点的连接（挂上地点图）')
        for conn in connections:
            _need(isinstance(conn, dict) and conn.get('to') in locations,
                  f"新地点{place_id!r}的连接目标{conn.get('to')!r}未登记（新地点只能挂在已登记地点上）")
    for conn in connections:
        steps = conn.get('steps')
        if steps is None:
            continue
        _need(isinstance(steps, int) and steps > 0,
              f"连接{place_id!r}→{conn.get('to')!r}的steps必须是正整数")
        for a, b in ((place_id, conn['to']), (conn['to'], place_id)):
            registered = _graph_steps(locations, a, b)
            _need(registered is None or registered == steps,
                  f'步数冲突：卡上登记{a}→{b}为{steps}步，地点图已登记{registered}步'
                  '（卡与图冲突，先裁决再建卡）')


def _check_card_group(registry: dict, filing: dict) -> None:
    """卡组对表查：同卡复注册不得静默改值；改值必须有当章变化记录。"""
    view = current_cards(registry)
    existing = view.get(filing['card_id'])
    change_keys = {c['key'] for c in filing.get('changes', [])}
    if existing is None:
        _need(not filing.get('changes'),
              '新卡不得携带变化记录（无旧值可改）；变化记录只用于既有卡改值')
        return
    _need(existing['kind'] == filing['kind']
          and existing.get('place_id') == filing.get('place_id')
          and existing.get('subject_id') == filing.get('subject_id'),
          f"卡{filing['card_id']!r}的kind/place_id/subject_id与既有注册不一致（同一张卡不得换主体）")
    for entry in filing['entries']:
        old = existing['entries'].get(entry['key'])
        if entry['key'] in existing['entries'] and old != entry.get('value'):
            _need(entry['key'] in change_keys,
                  f"条目{entry['key']!r}的值由{old!r}改为{entry.get('value')!r}但无变化记录"
                  '（改卡必须留痕：changes写明原因与当章章号）')


def register_card(root: Path, filing: dict) -> dict:
    """出生检查三查全过后入册，返回入册记录。任一查不过抛 CardError，不落盘。"""
    filing = _validate_filing(filing)
    registry = load_registry(root)
    if registry is None:
        registry = init_registry(root)
    state = _load_state(root)
    _check_registration(state, filing)
    _check_provenance(root, filing)
    _check_card_group(registry, filing)
    record = {
        'card_id': filing['card_id'],
        'kind': filing['kind'],
        'place_id': filing.get('place_id'),
        'subject_id': filing.get('subject_id'),
        'chapter': filing['chapter'],
        'entries': filing['entries'],
        'connections': filing.get('connections') or [],
        'changes': filing.get('changes') or [],
    }
    record['entry_hash'] = _entry_hash(registry['head_hash'], record)
    registry['cards'].append(record)
    registry['head_hash'] = record['entry_hash']
    _write_json(registry_path(root), registry)
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='v8.9.3 建卡出生检查与卡注册册')
    sub = parser.add_subparsers(dest='cmd', required=True)
    p_init = sub.add_parser('init')
    p_init.add_argument('--root', required=True)
    p_reg = sub.add_parser('register')
    p_reg.add_argument('--root', required=True)
    p_reg.add_argument('--filing', required=True)
    p_status = sub.add_parser('status')
    p_status.add_argument('--root', required=True)
    args = parser.parse_args(argv)
    root = Path(args.root)
    try:
        if args.cmd == 'init':
            init_registry(root)
            print('CARD_REGISTRY_INIT｜卡注册册已建立')
        elif args.cmd == 'register':
            filing = json.loads(Path(args.filing).read_text(encoding='utf-8'))
            record = register_card(root, filing)
            print(f"CARD_BIRTH_PASS｜卡{record['card_id']}已过出生检查三查并入册"
                  f"｜条目={len(record['entries'])}｜入册章=第{record['chapter']}章")
        elif args.cmd == 'status':
            registry = load_registry(root)
            if registry is None:
                print('CARD_REGISTRY｜未启用（无卡注册册）')
            else:
                view = current_cards(registry)
                print(f"CARD_REGISTRY｜注册记录={len(registry['cards'])}条｜卡={len(view)}张"
                      f"｜head={registry['head_hash'][:12]}")
    except (CardError, ValueError, OSError) as exc:
        print(f'阻塞：建卡出生检查未通过：{exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
