#!/usr/bin/env python3
"""v8.9 表达账：重复语句、比喻与句式骨架记账，AI 味通病底库，限额拦截。

设计要点（与钱账的区别）：味账是统计账不是精确账——记骨架不记原句，
用限额不用禁令（题材土话用一次是味、反复用才是病）。三档执行：
首次使用登记入库，累计达 warn_at 提醒，达 block_at 且本章仍在使用则拦截。

注册表位于 <root>/ledger/expression/registry.json：它在 ULF 视图归档范围
（ledger 目录、非 ledger/ulf）内，每章 views_hash 把注册表当前哈希绑进
章节 root，发布后归档冻结；注册表自身另带 prev_hash/hash 链。
releasecheck 在 ULF 预检之前调用 stage（幂等按章替换），使新注册表状态
随本章一并入链；abort 后重跑预检不会重复计数。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA = 'ulf-expression-v1'
REGISTRY_REL = Path('ledger') / 'expression' / 'registry.json'

SEED_PHRASES = [
    '仿佛', '不禁', '竟然', '微微', '缓缓', '深吸一口气', '嘴角上扬', '勾起一抹',
    '眼中闪过', '心中一震', '倒吸一口凉气', '空气仿佛凝固', '时间仿佛静止',
    '与此同时', '值得一提的是', '总而言之', '不由得', '下意识地', '若有若无', '一丝',
]
SEED_PATTERNS = [
    {'key': 'pat-not-but', 'label': '不是……而是……', 'regex': r'不是[^。！？；\n]{0,40}而是'},
    {'key': 'pat-dash-pair', 'label': '破折号连发', 'regex': r'——[^。！？；\n]{0,30}——'},
]
DEFAULT_BUDGETS = {
    'phrase': {'warn_at': 8, 'block_at': 15},
    'pattern': {'warn_at': 2, 'block_at': 4},
    'metaphor': {'warn_at': 2, 'block_at': 3},
    'skeleton': {'warn_at': 3, 'block_at': 6},
}
FUNC_CHARS = set('的了着过就也都还又在把被向从到对与和而但却已将得地之其为所是')
SENTENCE_SPLIT = re.compile(r'(?<=[。！？!?；;])')


class ExprError(ValueError):
    pass


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8')


def _hash_object(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def registry_path(root: Path) -> Path:
    return root / REGISTRY_REL


def _seal(registry: dict) -> dict:
    body = {k: v for k, v in registry.items() if k not in ('hash',)}
    registry['hash'] = _hash_object(body)
    return registry


def _verify_chain(registry: dict) -> None:
    body = {k: v for k, v in registry.items() if k != 'hash'}
    if registry.get('hash') != _hash_object(body):
        raise ExprError('表达账注册表哈希不匹配：注册表内容可能被事后修改')


def new_registry() -> dict:
    items = {}
    for phrase in SEED_PHRASES:
        items[f'phrase:{phrase}'] = {'type': 'phrase', 'label': phrase, 'match': phrase,
                                     'total': 0, 'chapters': []}
    for pattern in SEED_PATTERNS:
        items[pattern['key']] = {'type': 'pattern', 'label': pattern['label'],
                                 'match': pattern['regex'], 'total': 0, 'chapters': []}
    registry = {'schema': SCHEMA, 'budgets': json.loads(json.dumps(DEFAULT_BUDGETS)),
                'items': items, 'skeletons': {}, 'chapter_uses': {}, 'prev_hash': ''}
    return _seal(registry)


def load_registry(root: Path) -> dict | None:
    path = registry_path(root)
    if not path.is_file():
        return None
    registry = json.loads(path.read_text(encoding='utf-8'))
    if registry.get('schema') != SCHEMA:
        raise ExprError('表达账注册表schema错误')
    _verify_chain(registry)
    return registry


def save_registry(root: Path, registry: dict) -> None:
    path = registry_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    registry['prev_hash'] = registry.get('hash', '')
    _seal(registry)
    path.write_text(json.dumps(registry, ensure_ascii=False, indent=1, sort_keys=True) + '\n',
                    encoding='utf-8')


def init_registry(root: Path) -> dict:
    if registry_path(root).is_file():
        raise ExprError('表达账注册表已存在，拒绝覆盖')
    registry = new_registry()
    path = registry_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(registry, ensure_ascii=False, indent=1, sort_keys=True) + '\n',
                    encoding='utf-8')
    return registry


def register_item(root: Path, key: str, item_type: str, label: str, match: str,
                  warn_at: int | None = None, block_at: int | None = None) -> dict:
    registry = load_registry(root)
    if registry is None:
        raise ExprError('表达账未启用：先运行 expression.py init')
    if item_type not in ('phrase', 'pattern', 'metaphor'):
        raise ExprError('register仅支持phrase/pattern/metaphor；skeleton由扫描自动登记')
    entry = {'type': item_type, 'label': label, 'match': match, 'total': 0, 'chapters': []}
    if warn_at is not None:
        entry['warn_at'] = warn_at
    if block_at is not None:
        entry['block_at'] = block_at
    registry['items'][key] = entry
    save_registry(root, registry)
    return registry


def _sentences(text: str) -> list[str]:
    out = []
    for raw_line in text.splitlines():
        for part in SENTENCE_SPLIT.split(raw_line):
            sentence = part.strip()
            if len(sentence) >= 6:
                out.append(sentence)
    return out


def _skeleton(sentence: str) -> str:
    chars = []
    for ch in sentence:
        if ch in FUNC_CHARS:
            chars.append(ch)
        elif ch in '，、':
            chars.append('，')
    return ''.join(chars)


def scan_text(registry: dict, text: str) -> tuple[dict, dict, dict]:
    """返回 (item_uses, skeleton_uses, rhythm)。纯函数，不改注册表。"""
    item_uses: dict[str, int] = {}
    for key, item in registry['items'].items():
        if item['type'] == 'pattern':
            count = len(re.findall(item['match'], text))
        else:
            count = text.count(item['match'])
        if count:
            item_uses[key] = count
    skeleton_uses: dict[str, dict] = {}
    for sentence in _sentences(text):
        if len(sentence) < 10:
            continue
        skeleton = _skeleton(sentence)
        if len(skeleton) < 5:
            continue
        slot = skeleton_uses.setdefault(skeleton, {'count': 0, 'sample': sentence})
        slot['count'] += 1
    sentences = _sentences(text)
    lengths = [len(s) for s in sentences] or [0]
    dialogue_chars = sum(len(m) for m in re.findall(r'“[^”]*”', text))
    rhythm = {
        'sentence_count': len(sentences),
        'avg_sentence_len': round(sum(lengths) / len(lengths), 1),
        'short_sentence_ratio': round(sum(1 for n in lengths if n < 10) / len(lengths), 3),
        'dialogue_ratio': round(dialogue_chars / max(1, len(text)), 3),
    }
    return item_uses, skeleton_uses, rhythm


def _budget_for(registry: dict, item: dict) -> tuple[int, int]:
    budget = registry['budgets'].get(item['type'], {'warn_at': 2, 'block_at': 4})
    return item.get('warn_at', budget['warn_at']), item.get('block_at', budget['block_at'])


def evaluate(registry: dict, item_uses: dict, skeleton_uses: dict) -> dict:
    """按累计口径评估本章使用：new / warnings / blocks（blocks 需拦截）。"""
    new_items, warnings, blocks = [], [], []
    for key, uses in sorted(item_uses.items()):
        item = registry['items'][key]
        projected = item['total'] + uses
        warn_at, block_at = _budget_for(registry, item)
        if item['total'] == 0:
            new_items.append({'key': key, 'label': item['label'], 'uses': uses})
        if projected >= block_at:
            blocks.append({'key': key, 'label': item['label'], 'uses': uses,
                           'projected_total': projected, 'block_at': block_at})
        elif projected >= warn_at:
            warnings.append({'key': key, 'label': item['label'], 'uses': uses,
                             'projected_total': projected, 'warn_at': warn_at})
    skel_budget = registry['budgets'].get('skeleton', {'warn_at': 3, 'block_at': 6})
    for skeleton, slot in sorted(skeleton_uses.items()):
        known = registry['skeletons'].get(skeleton, {'total': 0})
        projected = known['total'] + slot['count']
        if projected >= skel_budget['block_at'] and slot['count'] >= 2:
            blocks.append({'key': f'skeleton:{skeleton}', 'label': f'句式骨架「{skeleton}」',
                           'uses': slot['count'], 'projected_total': projected,
                           'block_at': skel_budget['block_at'], 'sample': slot['sample']})
        elif projected >= skel_budget['warn_at'] and slot['count'] >= 2:
            warnings.append({'key': f'skeleton:{skeleton}', 'label': f'句式骨架「{skeleton}」',
                             'uses': slot['count'], 'projected_total': projected,
                             'warn_at': skel_budget['warn_at'], 'sample': slot['sample']})
    return {'new': new_items, 'warnings': warnings, 'blocks': blocks}


def stage_chapter(root: Path, chapter: int, text: str) -> dict:
    """把本章使用折入注册表（按章幂等替换）并落盘；返回评估结果与节奏统计。

    调用方（releasecheck）须先用 evaluate 检查 blocks：有拦截项时不得调用本函数。
    """
    registry = load_registry(root)
    if registry is None:
        raise ExprError('表达账未启用')
    item_uses, skeleton_uses, rhythm = scan_text(registry, text)
    registry['chapter_uses'][str(chapter)] = {
        'items': item_uses,
        'skeletons': {k: v['count'] for k, v in skeleton_uses.items()},
        'rhythm': rhythm,
    }
    # 累计一律从 chapter_uses 重算，保证 abort 后重跑不双计。
    for item in registry['items'].values():
        item['total'] = 0
        item['chapters'] = []
    skeleton_totals: dict[str, dict] = {}
    for chapter_key in sorted(registry['chapter_uses'], key=lambda x: int(x)):
        uses = registry['chapter_uses'][chapter_key]
        for key, count in uses['items'].items():
            item = registry['items'].get(key)
            if item is not None:
                item['total'] += count
                item['chapters'].append(int(chapter_key))
        for skeleton, count in uses['skeletons'].items():
            slot = skeleton_totals.setdefault(skeleton, {'total': 0, 'chapters': []})
            slot['total'] += count
            slot['chapters'].append(int(chapter_key))
    registry['skeletons'] = {k: v for k, v in skeleton_totals.items()
                             if v['total'] >= 2 or len(v['chapters']) >= 2}
    save_registry(root, registry)
    return {'item_uses': item_uses, 'skeleton_uses': skeleton_uses, 'rhythm': rhythm}


def check_and_stage(root: Path, chapter: int, draft: Path) -> dict | None:
    """releasecheck 预检入口：未启用表达账时返回 None（跳过）。

    有拦截项时抛 ExprError（注册表不落盘）；否则折入本章并返回报告。
    必须在 ULF preflight 之前调用，使新注册表状态被本章 views_hash 绑定。
    """
    registry = load_registry(root)
    if registry is None:
        return None
    text = draft.read_text(encoding='utf-8')
    item_uses, skeleton_uses, rhythm = scan_text(registry, text)
    verdict = evaluate(registry, item_uses, skeleton_uses)
    demoted: list = []
    if verdict['blocks']:
        # v8.9.2 级别执行：表达账被活账周期降为 hint/observe 时，拦截降为报告，不阻塞。
        level = 'block'
        levels_file = root / 'ledger' / 'livebook' / 'levels.json'
        if levels_file.is_file():
            try:
                data = json.loads(levels_file.read_text(encoding='utf-8'))
                entry = data.get('ledgers', {}).get('expression', {})
                if isinstance(entry, dict) and entry.get('level') in ('hint', 'observe', 'candidate'):
                    level = entry['level']
            except Exception:
                level = 'block'
        if level == 'block':
            labels = '；'.join(f"{b['label']}（累计将达{b['projected_total']}，上限{b['block_at']}）"
                               for b in verdict['blocks'])
            raise ExprError(f'表达账拦截：{labels}。请改写本章相关句式/比喻后重新预检')
        demoted = verdict['blocks']
        verdict['warnings'] = verdict['warnings'] + demoted
        verdict['blocks'] = []
    staged = stage_chapter(root, chapter, text)
    return {'new': verdict['new'], 'warnings': verdict['warnings'], 'blocks': [],
            'demoted': demoted,
            'rhythm': rhythm, 'item_uses': staged['item_uses']}


def main() -> int:
    parser = argparse.ArgumentParser(description='v8.9 表达账')
    sub = parser.add_subparsers(dest='command', required=True)
    p_init = sub.add_parser('init')
    p_init.add_argument('--root', required=True)
    p_reg = sub.add_parser('register')
    p_reg.add_argument('--root', required=True)
    p_reg.add_argument('--key', required=True)
    p_reg.add_argument('--type', required=True, choices=('phrase', 'pattern', 'metaphor'))
    p_reg.add_argument('--label', required=True)
    p_reg.add_argument('--match', required=True)
    p_reg.add_argument('--warn-at', type=int)
    p_reg.add_argument('--block-at', type=int)
    p_scan = sub.add_parser('scan')
    p_scan.add_argument('--root', required=True)
    p_scan.add_argument('--chapter', type=int, required=True)
    p_scan.add_argument('--draft', required=True)
    p_stage = sub.add_parser('stage')
    p_stage.add_argument('--root', required=True)
    p_stage.add_argument('--chapter', type=int, required=True)
    p_stage.add_argument('--draft', required=True)
    p_show = sub.add_parser('show')
    p_show.add_argument('--root', required=True)
    args = parser.parse_args()
    root = Path(args.root).expanduser().resolve()
    try:
        if args.command == 'init':
            registry = init_registry(root)
            print(f'EXPR_INIT｜表达账已启用｜底库条目={len(registry["items"])}')
        elif args.command == 'register':
            register_item(root, args.key, args.type, args.label, args.match,
                          args.warn_at, args.block_at)
            print(f'EXPR_REGISTER｜{args.key}｜{args.label}')
        elif args.command in ('scan', 'stage'):
            registry = load_registry(root)
            if registry is None:
                raise ExprError('表达账未启用：先运行 expression.py init')
            draft = Path(args.draft)
            text = draft.read_text(encoding='utf-8')
            item_uses, skeleton_uses, rhythm = scan_text(registry, text)
            verdict = evaluate(registry, item_uses, skeleton_uses)
            for entry in verdict['new']:
                print(f'EXPR_NEW｜{entry["label"]}｜本章{entry["uses"]}次（首次登记）')
            for entry in verdict['warnings']:
                print(f'EXPR_WARN｜{entry["label"]}｜累计将达{entry["projected_total"]}（提醒线{entry["warn_at"]}）')
            for entry in verdict['blocks']:
                print(f'EXPR_BLOCK｜{entry["label"]}｜累计将达{entry["projected_total"]}（上限{entry["block_at"]}）')
            print(f'EXPR_RHYTHM｜平均句长={rhythm["avg_sentence_len"]}｜短句占比={rhythm["short_sentence_ratio"]}｜对白占比={rhythm["dialogue_ratio"]}')
            if verdict['blocks']:
                return 2
            if args.command == 'stage':
                stage_chapter(root, args.chapter, text)
                print(f'EXPR_STAGE｜第{args.chapter}章已折入表达账')
        elif args.command == 'show':
            registry = load_registry(root)
            if registry is None:
                raise ExprError('表达账未启用')
            used = {k: v for k, v in registry['items'].items() if v['total']}
            print(f'EXPR_SHOW｜已用条目={len(used)}｜已登记骨架={len(registry["skeletons"])}｜已折入章节={len(registry["chapter_uses"])}')
            for key, item in sorted(used.items(), key=lambda kv: -kv[1]['total']):
                print(f'  {item["label"]}｜累计{item["total"]}｜章节{item["chapters"]}')
    except ExprError as exc:
        print(f'EXPR_FAIL｜{exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
