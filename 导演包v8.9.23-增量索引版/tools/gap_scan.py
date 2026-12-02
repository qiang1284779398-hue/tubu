#!/usr/bin/env python3
"""漏登记探测（差集）——只读旁行工具，与校算账同级，不写文件、不拦截。

思路（集合差集）：把一章正文里「本应入账的事实」抽成一个集合，
把本章事件文件里「已登记的事实」抽成另一个集合，差集就是漏登记候选。

两类事实：
1. 金额——正文里带货币单位的数额（校算账只验算式对不对，从不问登记没登记；
   《憨直生金》的教训正是「卖货场景写了价钱、账上一笔没有」）。
2. 实体出场——已登记人物/物品/地点在正文中出现，但本章事件文件没有任何
   一条事件触及该实体（路径含其实体id，或关系事件把他列为参与者）。

边界（写死在口径里）：出场≠状态变化，提及≠出场——本工具只产候选与覆盖率，
逐条由执行者签字处置（补登记／确认无需登记），永不自动定罪、永不拦截发布。
覆盖率＝已登记÷已抽出，按金额/实体/总计三口径输出，供活账周期统计命中。

用法：python3 gap_scan.py <项目根> <章号> [--draft 草稿路径]
退出码：0＝扫描完成（有无候选都是0）；2＝用法或环境错误。
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent))

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path


class GapError(Exception):
    pass


def _load_arith():
    """与校算账共用同一套数字解析，保证两个工具对「三百」「2万」口径一致。"""
    spec = importlib.util.spec_from_file_location(
        'gap_arith_scan', Path(__file__).with_name('arith_scan.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_ARITH = _load_arith()
NUMB = _ARITH.NUMB
parse_num = _ARITH.parse_num

# 金额口径：数字本体后紧跟货币单位；或数字本体自带万/亿（「三万」即数额）。
_MONEY_UNIT = r'(?:元|块钱|块|角|毛|分|两银子|文钱)'
_AMOUNT_RE = re.compile(
    rf'(?P<num>{NUMB})(?P<unit>{_MONEY_UNIT})'
    rf'|(?P<big>{_ARITH.NUM}(?:万|亿))(?![零一二三四五六七八九十百千万点\d])')


def extract_amounts(text: str) -> list[dict]:
    """抽正文金额：[{value, raw, line}]。排除「第N…」序数与年份式表述。"""
    found = []
    for line_no, line in enumerate(text.splitlines(), 1):
        for match in _AMOUNT_RE.finditer(line):
            token = match.group('num') or match.group('big')
            start = match.start()
            if start > 0 and line[start - 1] == '第':
                continue  # 第三百元店（序数+名词）类误抓保守排除
            raw = match.group(0)
            if match.group('big') and not match.group('unit'):
                # 自带万/亿的数字若后接非货币单位（人/步/天…）不是金额。
                tail = line[match.end():match.end() + 1]
                if tail in '人步天日月年个只条张':
                    continue
            try:
                value = parse_num(token)
            except Exception:
                continue
            if value <= 0:
                continue
            found.append({'value': value, 'raw': raw, 'line': line_no})
    return found


def _numbers_in(value, out: list[float]) -> None:
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        out.append(float(value))
    elif isinstance(value, dict):
        for item in value.values():
            _numbers_in(item, out)
    elif isinstance(value, list):
        for item in value:
            _numbers_in(item, out)
    elif isinstance(value, str):
        token = value.strip()
        if token and re.fullmatch(_ARITH.NUM, token):
            try:
                out.append(parse_num(token))
            except Exception:
                pass


def registered_amounts(events: list[dict]) -> list[float]:
    """本章已登记数额：事件 after/before 里的全部数值（含数值字符串）。"""
    out: list[float] = []
    for event in events:
        if not isinstance(event, dict):
            continue
        for key in ('after', 'before'):
            if key in event:
                _numbers_in(event[key], out)
    return out


def _strings(values) -> list[str]:
    if isinstance(values, str):
        return [values]
    if isinstance(values, list):
        return [x for x in values if isinstance(x, str)]
    return []


def entity_catalog(state: dict) -> list[dict]:
    """与 change_scan 同口径：人物/物品/地点的名＋别名（≥2字）。"""
    result = []
    for category, field in (('character', 'characters'), ('item', 'items'),
                            ('location', 'locations')):
        entries = state.get(field, {})
        if not isinstance(entries, dict):
            continue
        for entity_id, data in entries.items():
            if not isinstance(data, dict):
                continue
            names = []
            names.extend(_strings(data.get('name')))
            names.extend(_strings(data.get('aliases')))
            names.extend(_strings(data.get('nicknames')))
            names = list(dict.fromkeys(x.strip() for x in names if len(x.strip()) >= 2))
            for name in names:
                result.append({'type': category, 'id': str(entity_id), 'name': name})
    return sorted(result, key=lambda x: (-len(x['name']), x['type'], x['id']))


def mentioned_entities(text: str, catalog: list[dict]) -> list[dict]:
    """正文中出现的实体（按id去重，记首次出现行）：[{type,id,name,line}]。"""
    lines = text.splitlines()
    found: dict[str, dict] = {}
    for entity in catalog:
        if entity['id'] in found:
            continue
        for line_no, line in enumerate(lines, 1):
            if entity['name'] in line:
                found[entity['id']] = {**entity, 'line': line_no}
                break
    return sorted(found.values(), key=lambda x: (x['line'], x['type'], x['id']))


def covered_entity_ids(events: list[dict]) -> set[str]:
    """本章事件触及的实体id：路径段命中，或关系/事件参与者名单命中。"""
    covered: set[str] = set()

    def walk(value) -> None:
        if isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, str):
            covered.add(value)

    def walk_places(value) -> None:
        if isinstance(value, dict):
            place = value.get('place_id')
            if isinstance(place, str):
                covered.add(place)
            for item in value.values():
                walk_places(item)
        elif isinstance(value, list):
            for item in value:
                walk_places(item)

    for event in events:
        if not isinstance(event, dict):
            continue
        path = event.get('path')
        if isinstance(path, str):
            covered.update(seg for seg in path.split('/') if seg)
        after = event.get('after')
        if isinstance(after, dict):
            for key in ('participants', 'characters', 'character', 'holder',
                        'owner', 'from_character', 'to_character'):
                if key in after:
                    walk(after[key])
            walk_places(after)
    return covered


# v8.9.20 可选层（jieba）：正文里反复出现、却不在登记目录里的疑似人名/地名。
# 只给候选，不进覆盖率：候选可能真是漏登记的新人物，也可能只是分词误标，
# 由签字人判。jieba 没装时自动跳过，本工具行为与旧版一致。
_SUSPECT_FLAGS = {'nr', 'nr1', 'nr2', 'nrt', 'nrfg', 'ns'}
_SUSPECT_STOP = {'东西', '时候', '里面', '外面', '这边', '那边', '现在', '今天',
                 '明天', '昨天', '地方', '事情', '样子', '消息', '电话', '天黑'}


def suspected_entities(text: str, catalog: list[dict]) -> tuple[list[dict], str]:
    import _extras
    if _extras.import_light('jieba') is None:
        return [], 'none'
    import jieba.posseg as pseg
    known = set()
    for item in catalog:
        known.add(item['name'])
    from collections import Counter
    counts: Counter = Counter()
    kinds: dict[str, str] = {}
    for w in pseg.cut(text):
        word = w.word.strip()
        if w.flag not in _SUSPECT_FLAGS or len(word) < 2 or word in _SUSPECT_STOP:
            continue
        if any(word == k or word in k or k in word for k in known):
            continue
        counts[word] += 1
        kinds[word] = '人名' if w.flag.startswith('nr') else '地名'
    out = [{'name': w, 'kind': kinds[w], 'count': c}
           for w, c in counts.most_common(8) if c >= 2]
    return out, 'jieba'


def load_chapter_events(root: Path, chapter: int) -> list[dict]:
    path = root / 'ledger' / 'ulf' / 'changes' / f'ch{chapter:04d}.json'
    if not path.is_file():
        raise GapError(f'本章事件文件不存在：{path}')
    doc = json.loads(path.read_text(encoding='utf-8'))
    events = doc.get('events', [])
    if not isinstance(events, list):
        raise GapError('事件文件events必须是数组')
    return events


def scan_chapter(root: Path, chapter: int, text: str, state: dict,
                 events: list[dict] | None = None) -> dict:
    """差集主函数（纯读）：state 为本章发布前重放状态，events 缺省读事件文件。"""
    if events is None:
        events = load_chapter_events(root, chapter)

    amounts = extract_amounts(text)
    registered = registered_amounts(events)
    unregistered_amounts = [
        item for item in amounts
        if not any(abs(item['value'] - value) < 1e-9 for value in registered)]

    catalog = entity_catalog(state)
    suspected, suspected_backend = suspected_entities(text, catalog)
    mentioned = mentioned_entities(text, catalog)
    covered_ids = covered_entity_ids(events)
    uncovered = [item for item in mentioned if item['id'] not in covered_ids]

    def rate(covered: int, total: int):
        return None if total == 0 else round(covered / total, 4)

    total_found = len(amounts) + len(mentioned)
    total_covered = (len(amounts) - len(unregistered_amounts)) \
        + (len(mentioned) - len(uncovered))
    return {
        'chapter': chapter,
        'amounts': {'found': len(amounts),
                    'registered': len(amounts) - len(unregistered_amounts),
                    'unregistered': unregistered_amounts},
        'entities': {'found': len(mentioned),
                     'covered': len(mentioned) - len(uncovered),
                     'uncovered': uncovered},
        'suspected': suspected,
        'suspected_backend': suspected_backend,
        'coverage': {'amounts': rate(len(amounts) - len(unregistered_amounts), len(amounts)),
                     'entities': rate(len(mentioned) - len(uncovered), len(mentioned)),
                     'overall': rate(total_covered, total_found)},
    }


def _load_ledger():
    spec = importlib.util.spec_from_file_location(
        'gap_ledger', Path(__file__).with_name('ledger.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    parser = argparse.ArgumentParser(description='漏登记探测（差集，只读）')
    parser.add_argument('root')
    parser.add_argument('chapter', type=int)
    parser.add_argument('--draft', default=None)
    args = parser.parse_args()

    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        print(f'错误：项目根不存在：{root}', file=sys.stderr)
        return 2
    draft = Path(args.draft).expanduser().resolve() if args.draft \
        else root / 'draft' / f'ch{args.chapter:04d}.md'
    if not draft.is_file():
        print(f'错误：正文草稿不存在：{draft}', file=sys.stderr)
        return 2
    try:
        ledger = _load_ledger()
        replay = ledger.load_and_replay(root, check_live_views=False)
        result = scan_chapter(root, args.chapter,
                              draft.read_text(encoding='utf-8'), replay['state'])
    except GapError as exc:
        print(f'错误：{exc}', file=sys.stderr)
        return 2
    except Exception as exc:
        print(f'错误：扫描异常：{exc}', file=sys.stderr)
        return 2

    for item in result['amounts']['unregistered']:
        print(f"GAP_HINT｜第{item['line']}行｜金额未登记｜{item['raw']}（值{item['value']:g}）")
    for item in result['entities']['uncovered']:
        print(f"GAP_HINT｜第{item['line']}行｜实体出场未登记｜{item['type']}/{item['id']}（{item['name']}）")
    for item in result.get('suspected', []):
        print(f"GAP_SUSPECT｜疑似未登记{item['kind']}｜{item['name']}（出现{item['count']}次，后端={result.get('suspected_backend')}）（只提示：确认是新实体则补登记，否则签字忽略）")
    cov = result['coverage']
    pct = '—' if cov['overall'] is None else f"{cov['overall'] * 100:.0f}%"
    print(f"GAP_COVERAGE｜第{args.chapter}章｜金额={result['amounts']['registered']}/{result['amounts']['found']}"
          f"｜实体={result['entities']['covered']}/{result['entities']['found']}｜总覆盖率={pct}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
