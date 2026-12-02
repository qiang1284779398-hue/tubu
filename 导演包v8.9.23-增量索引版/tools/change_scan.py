#!/usr/bin/env python3
"""Optional deep scanner and normal-path read-only cue matcher for ULF chapters.

The v8.7 quick path matches prose cues to the canonical ULF event ledger and
returns advisory hints only. The older per-candidate review audit remains an
optional deep-audit workflow, not a normal per-chapter release requirement.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / 'tools'
SCHEMA = 'ulf-change-candidates-v1'
DIMENSIONS = ('spatial', 'knowledge', 'memory', 'relationships', 'causality')
CUE_GROUPS: dict[str, tuple[str, ...]] = {
    'spatial': (
        '走向', '走到', '走进', '走出', '进入', '离开', '抵达', '来到', '返回', '退到',
        '挪到', '穿过', '跑向', '爬上', '下楼', '上楼', '踏入', '绕到', '转入', '移至',
        '站在', '坐在', '停在', '赶到', '冲进', '冲出', '跨进', '回到', '退回', '经过',
    ),
    'knowledge': (
        '告诉', '说出', '听见', '听到', '看见', '看到', '发现', '得知', '获悉', '读到',
        '收到', '明白', '理解', '意识到', '认出', '推断', '证实', '确认', '解释', '展示',
        '透露', '揭露', '承认', '识破', '看清', '听清',
    ),
    'memory': (
        '想起', '记得', '忘记', '回忆', '记住', '忆起', '印象', '忘了', '想不起来', '记不起',
    ),
    'relationships': (
        '相信', '信任', '怀疑', '背叛', '原谅', '和解', '疏远', '依赖', '敌视', '合作',
        '联手', '保护', '救下', '拒绝', '接纳', '承诺', '答应', '翻脸', '反目', '求助',
        '支持', '指责', '责怪', '道歉', '拥抱', '告别',
    ),
    'inventory': (
        '拿起', '交给', '递给', '收下', '放下', '夺走', '抢走', '带走', '归还', '藏起',
        '揣进', '装进', '取出', '获得', '失去', '拿出', '塞给', '捡起', '捡到', '扔掉',
        '丢掉', '放进', '插进', '交还', '递回', '收进', '掏出', '拔出',
    ),
    'time': (
        '此后', '随后', '片刻后', '一会儿后', '半小时后', '一个小时后', '第二天', '次日',
        '第二天清晨', '当天夜里', '当晚', '清晨', '傍晚', '午夜', '天亮', '天黑', '黎明',
        '入夜', '过了几分钟', '过了几小时', '几个小时后', '几天后', '时间过去',
    ),
}
KIND_FOR_DIMENSION = {
    'spatial': {'movement'},
    'knowledge': {'knowledge'},
    'memory': {'memory'},
    'relationships': {'relationship'},
    'inventory': {'inventory', 'movement'},
    'time': {'time'},
}


class ScanError(ValueError):
    pass


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_ledger():
    path = TOOLS / 'ledger.py'
    spec = importlib.util.spec_from_file_location('change_scan_ledger', path)
    if spec is None or spec.loader is None:
        raise ScanError(f'无法加载ULF账本引擎：{path}')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception as exc:
        raise ScanError(f'JSON读取失败：{path}：{exc}') from exc


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)


def _strings(values: Any) -> list[str]:
    if isinstance(values, str):
        return [values]
    if isinstance(values, list):
        return [x for x in values if isinstance(x, str) and x.strip()]
    return []


def _entity_catalog(state: dict) -> list[dict]:
    result: list[dict] = []
    for category, field in (('character', 'characters'), ('item', 'items'), ('location', 'locations')):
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
    # Longer names first avoids reporting a short alias in place of a full name.
    return sorted(result, key=lambda x: (-len(x['name']), x['type'], x['id']))


def _sentences(text: str):
    """Yield (line number, exact sentence) without modifying evidence text."""
    line = 1
    for raw_line in text.splitlines():
        for part in re.split(r'(?<=[。！？!?；;])', raw_line):
            sentence = part.strip()
            if len(sentence) >= 6:
                yield line, sentence
        line += 1


def _scan_sentence(sentence: str, catalog: list[dict]) -> tuple[list[dict], dict[str, list[str]]]:
    mentions = []
    seen = set()
    for entity in catalog:
        if entity['name'] in sentence:
            key = (entity['type'], entity['id'], entity['name'])
            if key not in seen:
                mentions.append({'type': entity['type'], 'id': entity['id'], 'name': entity['name']})
                seen.add(key)
    cues: dict[str, list[str]] = {}
    for dimension, words in CUE_GROUPS.items():
        hits = [word for word in words if word in sentence]
        if hits:
            cues[dimension] = hits
    return mentions, cues


FEATURE_NEGATIONS = ('没有', '没了', '不见了', '消失', '光洁', '毫无', '无疤', '无痕',
                     '不留痕迹', '褪去', '淡去', '干干净净')


def _feature_negation_hints(text: str, state: dict, events: list) -> list[dict]:
    """v8.9 特征账正文侧提示：已登记特征的关键词附近出现否定表述且本章无对应
    feature事件时，出只读提示（不拦截）。静态特征的否定式改写没有变化线索词，
    常规线索扫描看不见，这里按特征登记表逐项盯防。"""
    watches = []
    characters = state.get('characters', {})
    if isinstance(characters, dict):
        for char_id, char in characters.items():
            if not isinstance(char, dict):
                continue
            features = char.get('features')
            if not isinstance(features, dict):
                continue
            for feature_id, feature in features.items():
                if not isinstance(feature, dict):
                    continue
                for keyword in _strings(feature.get('keywords')):
                    watches.append((str(char_id), str(feature_id), keyword))
    if not watches:
        return []
    covered = {event.get('path') for event in events
               if isinstance(event, dict) and event.get('kind') == 'feature'}
    hints = []
    seen = set()
    for line, sentence in _sentences(text):
        for char_id, feature_id, keyword in watches:
            if f'/characters/{char_id}/features/{feature_id}' in covered:
                continue
            idx = sentence.find(keyword)
            while idx != -1:
                window = sentence[max(0, idx - 12): idx + len(keyword) + 12]
                negation = next((w for w in FEATURE_NEGATIONS if w in window), None)
                if negation:
                    key = (line, char_id, feature_id, sentence)
                    if key not in seen:
                        seen.add(key)
                        hints.append({
                            'line': line,
                            'text': sentence,
                            'missing_dimensions': ['feature'],
                            'entities': [{'type': 'character', 'id': char_id, 'name': char_id}],
                            'matched_event_ids': [],
                            'feature_hint': {'character_id': char_id, 'feature_id': feature_id,
                                             'keyword': keyword, 'negation': negation},
                        })
                    break
                idx = sentence.find(keyword, idx + 1)
    return hints


def _persona_behavior_hints(text: str, state: dict, events: list) -> list[dict]:
    """v8.9.3 人设账正文侧提示：禁忌条目（mode=never、status=active）的 behavior_terms
    出现在含该角色名的句子里、且本章无对应 persona 事件（破戒/解除未登记）时，
    出只读提示（不拦截）。行为语义机器判不死，这里只做盯防，处置靠人签字；
    习惯条目（mode=always）的缺席无法逐章判定，不在此列。"""
    watches = []
    characters = state.get('characters', {})
    if isinstance(characters, dict):
        for char_id, char in characters.items():
            if not isinstance(char, dict):
                continue
            persona = char.get('persona')
            if not isinstance(persona, dict):
                continue
            name = char.get('name') if isinstance(char.get('name'), str) and char['name'] \
                else str(char_id)
            for trait_id, trait in persona.items():
                if not isinstance(trait, dict):
                    continue
                if trait.get('mode') != 'never' or trait.get('status', 'active') != 'active':
                    continue
                for term in _strings(trait.get('behavior_terms')):
                    watches.append((str(char_id), name, str(trait_id), term))
    if not watches:
        return []
    covered = {event.get('path') for event in events
               if isinstance(event, dict) and event.get('kind') == 'persona'}
    hints = []
    seen = set()
    for line, sentence in _sentences(text):
        for char_id, name, trait_id, term in watches:
            if f'/characters/{char_id}/persona/{trait_id}' in covered:
                continue
            if term in sentence and name in sentence:
                key = (line, char_id, trait_id, sentence)
                if key not in seen:
                    seen.add(key)
                    hints.append({
                        'line': line,
                        'text': sentence,
                        'missing_dimensions': ['persona'],
                        'entities': [{'type': 'character', 'id': char_id, 'name': name}],
                        'matched_event_ids': [],
                        'persona_hint': {'character_id': char_id, 'trait_id': trait_id,
                                         'term': term},
                    })
    return hints


def _candidate_paths(root: Path, chapter: int) -> tuple[Path, Path]:
    base = root / 'ledger' / 'change_candidates'
    stem = f'ch{chapter:04d}'
    return base / f'{stem}.json', base / f'{stem}.md'


def _render_report(doc: dict, json_path: Path) -> str:
    lines = [
        f"# 第{doc['chapter']}章｜正文变化候选扫描",
        '',
        '> 本清单是关键词与已登记实体的线索扫描，不是事实判定。每条必须由Agent确认或排除。',
        f"- 正文：`{doc['draft']}`",
        f"- 正文SHA256：`{doc['draft_sha256']}`",
        f"- 候选数：{len(doc['candidates'])}",
        f"- 机器审阅文件：`{json_path.as_posix()}`",
        '',
        '## 候选项',
        '',
    ]
    if not doc['candidates']:
        lines.append('未发现“已登记实体名称 + 变化线索词”的组合。**这不代表本章没有变化**；仍须完成五维人工核查，并在JSON中确认没有漏项。')
    for item in doc['candidates']:
        entities = '、'.join(f"{e['name']}({e['type']}:{e['id']})" for e in item['entities']) or '未识别实体'
        dims = '、'.join(item['dimensions'])
        cue_text = '；'.join(f"{k}：{'/'.join(v)}" for k, v in item['cues'].items())
        lines += [
            f"### {item['id']}｜第{item['line']}行｜疑似维度：{dims}",
            f"- 实体：{entities}",
            f"- 线索：{cue_text}",
            f"- 正文原句：{item['text']}",
            '- 审阅：在JSON中把 `decision` 改为 `confirmed` 或 `dismissed`。',
            '',
        ]
    lines += [
        '## Agent必须完成的确认',
        '',
        '1. 在JSON中逐条处理所有候选：真实变化标为 `confirmed` 并填写对应 `event_ids`；误报标为 `dismissed` 并写明理由。',
        '2. `dimension_review` 五项全部设为 `true`；核对本章是否有机器未发现的变化。',
        '3. 若正文有机器未扫出的变化，在JSON数组追加 `origin: "manual"` 的人工候选，再关联事件。',
        '4. `new_character_reviewed` 设为 `true`，确认是否出现未登记新人物；新人物仍须用 `kind=character` 事件登记。',
        '5. 填写至少8字的 `manual_review_note`，说明是否存在扫描器未发现的状态变化。',
        '',
        '完成审阅后运行 `python3 tools/change_scan.py audit ...`；发布预检会自动再次执行审计。',
    ]
    return '\n'.join(lines) + '\n'


def scan(root: Path, draft: Path, chapter: int) -> dict:
    root = root.expanduser().resolve()
    draft = draft.expanduser().resolve()
    if not root.is_dir() or not draft.is_file():
        raise ScanError('项目根目录或正文草稿不存在')
    try:
        draft_rel = draft.relative_to(root).as_posix()
    except ValueError as exc:
        raise ScanError('正文草稿必须位于项目工作区内') from exc
    if chapter < 1:
        raise ScanError('章号必须是正整数')
    ledger = _load_ledger()
    replay = ledger.load_and_replay(root, check_live_views=False)
    expected = replay['chapter'] + 1
    if chapter != expected:
        raise ScanError(f'当前ULF HEAD为第{replay["chapter"]}章；扫描目标应为下一章第{expected}章')
    text = draft.read_text(encoding='utf-8')
    catalog = _entity_catalog(replay['state'])
    found = []
    seen = set()
    for line, sentence in _sentences(text):
        mentions, cues = _scan_sentence(sentence, catalog)
        if not cues:
            continue
        # Entity-bound state cues reduce noise. Explicit time cues are retained
        # even without a named entity because they can advance world_clock.
        if not mentions and 'time' not in cues:
            continue
        dimensions = list(cues.keys())
        key = (sentence, tuple(dimensions))
        if key in seen:
            continue
        seen.add(key)
        found.append({
            'id': f'c{len(found)+1:04d}',
            'origin': 'scanner',
            'line': line,
            'text': sentence,
            'anchor': sentence,
            'entities': mentions,
            'dimensions': dimensions,
            'cues': cues,
            'decision': 'pending',
            'event_ids': [],
            'resolution_note': '',
        })

    json_path, md_path = _candidate_paths(root, chapter)
    previous = None
    if json_path.is_file():
        try:
            previous = _load_json(json_path)
        except ScanError:
            previous = None
    current_draft_hash = _sha(draft)
    # Reuse a review decision only when the complete source text is unchanged.
    # If any prose changes, reset decisions so changed context cannot inherit
    # an earlier semantic judgment. Keep still-present manual candidates, but
    # return them to pending for a fresh review.
    preserved_manual = []
    if isinstance(previous, dict):
        same_source = previous.get('draft_sha256') == current_draft_hash
        prior = {(x.get('anchor'), tuple(x.get('dimensions', []))): x
                 for x in previous.get('candidates', []) if isinstance(x, dict)}
        for item in found:
            old = prior.get((item['anchor'], tuple(item['dimensions'])))
            if old and same_source:
                for key in ('decision', 'event_ids', 'resolution_note'):
                    item[key] = old.get(key, item[key])
        used_keys = {(x['anchor'], tuple(x['dimensions'])) for x in found}
        for old in previous.get('candidates', []):
            if not isinstance(old, dict) or old.get('origin') != 'manual':
                continue
            anchor = old.get('anchor')
            dimensions = old.get('dimensions')
            if (not isinstance(anchor, str) or not anchor or anchor not in text
                    or not isinstance(dimensions, list) or not dimensions):
                continue
            key = (anchor, tuple(dimensions))
            if key in used_keys:
                continue
            manual = dict(old)
            manual['decision'] = old.get('decision', 'pending') if same_source else 'pending'
            manual['event_ids'] = old.get('event_ids', []) if same_source else []
            manual['resolution_note'] = old.get('resolution_note', '') if same_source else ''
            preserved_manual.append(manual)
            used_keys.add(key)
    found.extend(preserved_manual)

    doc = {
        'schema': SCHEMA,
        'scanner_version': '1.0.0',
        'chapter': chapter,
        'draft': draft_rel,
        'draft_sha256': current_draft_hash,
        'base_chapter': replay['chapter'],
        'base_state_hash': replay['state_hash'],
        'review_policy': '每条确认/排除；确认项链接事件ID；排除项说明原因；逐项完成五维复核和新人物复核。',
        'dimension_review': {dimension: False for dimension in DIMENSIONS},
        'new_character_reviewed': False,
        'manual_review_note': '',
        'candidates': found,
    }
    _write_json(json_path, doc)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(_render_report(doc, json_path.relative_to(root)), encoding='utf-8')
    return {'json': json_path, 'markdown': md_path, 'count': len(found), 'sha256': doc['draft_sha256']}


def audit(root: Path, draft: Path, chapter: int) -> dict:
    root = root.expanduser().resolve()
    draft = draft.expanduser().resolve()
    try:
        draft_rel = draft.relative_to(root).as_posix()
    except ValueError as exc:
        raise ScanError('正文草稿必须位于项目工作区内') from exc
    json_path, _md_path = _candidate_paths(root, chapter)
    if not json_path.is_file():
        raise ScanError(f'缺少本章变化候选清单。先运行：python3 tools/change_scan.py scan --root "{root}" --draft "{draft}" --chapter {chapter}')
    doc = _load_json(json_path)
    if not isinstance(doc, dict) or doc.get('schema') != SCHEMA:
        raise ScanError('候选清单schema错误；请重新运行scan')
    if doc.get('chapter') != chapter or doc.get('draft') != draft_rel:
        raise ScanError('候选清单章号或正文路径与当前预检不一致；请重新扫描')
    if doc.get('draft_sha256') != _sha(draft):
        raise ScanError('正文SHA256与扫描时不一致；候选清单已过期，重新scan并审阅')

    reviews = doc.get('dimension_review')
    if not isinstance(reviews, dict) or set(reviews) != set(DIMENSIONS) or any(reviews.get(x) is not True for x in DIMENSIONS):
        raise ScanError('五维人工复核未全部确认：dimension_review中的spatial/knowledge/memory/relationships/causality必须全部为true')
    if doc.get('new_character_reviewed') is not True:
        raise ScanError('尚未确认本章是否出现新人物；new_character_reviewed必须为true')
    note = doc.get('manual_review_note')
    if not isinstance(note, str) or len(note.strip()) < 8:
        raise ScanError('manual_review_note必须至少8字，说明扫描器是否遗漏变化')

    change_path = root / 'ledger' / 'ulf' / 'changes' / f'ch{chapter:04d}.json'
    if not change_path.is_file():
        raise ScanError(f'缺少本章ULF事件文件：{change_path}')
    event_doc = _load_json(change_path)
    events = event_doc.get('events') if isinstance(event_doc, dict) else None
    if not isinstance(events, list):
        raise ScanError('ULF事件文件events必须为数组')
    event_by_id = {e.get('id'): e for e in events if isinstance(e, dict) and isinstance(e.get('id'), str)}
    if len(event_by_id) != len(events):
        raise ScanError('ULF事件ID缺失或重复，无法完成候选对照')

    candidates = doc.get('candidates')
    if not isinstance(candidates, list):
        raise ScanError('候选清单candidates必须是数组')
    candidate_ids = set()
    used_event_ids = set()
    confirmed_count = dismissed_count = 0
    for item in candidates:
        if not isinstance(item, dict):
            raise ScanError('候选清单中存在非对象项')
        candidate_id = item.get('id')
        if not isinstance(candidate_id, str) or not candidate_id or candidate_id in candidate_ids:
            raise ScanError('候选项ID缺失或重复')
        candidate_ids.add(candidate_id)
        if item.get('origin') not in {'scanner', 'manual'}:
            raise ScanError(f'{candidate_id}的origin必须为scanner或manual')
        decision = item.get('decision')
        if decision == 'dismissed':
            reason = item.get('resolution_note')
            if not isinstance(reason, str) or len(reason.strip()) < 6:
                raise ScanError(f'{candidate_id}已排除但resolution_note不足6字，需说明误报原因')
            if item.get('event_ids') not in ([], None):
                raise ScanError(f'{candidate_id}已排除，不应关联事件ID')
            dismissed_count += 1
            continue
        if decision != 'confirmed':
            raise ScanError(f'{candidate_id}尚未审阅：decision必须为confirmed或dismissed')
        ids = item.get('event_ids')
        if not isinstance(ids, list) or not ids:
            raise ScanError(f'{candidate_id}判定为真实变化，但没有填写event_ids')
        anchor = item.get('anchor')
        sentence = item.get('text')
        if not isinstance(anchor, str) or not anchor.strip() or not isinstance(sentence, str) or anchor not in sentence:
            raise ScanError(f'{candidate_id}缺少有效正文证据句')
        item_dimensions = item.get('dimensions')
        if (not isinstance(item_dimensions, list) or not item_dimensions
                or any(x not in {'spatial', 'knowledge', 'memory', 'relationships', 'inventory', 'time', 'causality'} for x in item_dimensions)
                or len(item_dimensions) != len(set(item_dimensions))):
            raise ScanError(f'{candidate_id}的dimensions必须是无重复的合法变化维度')
        if len(ids) != len(set(ids)):
            raise ScanError(f'{candidate_id}的event_ids不得重复')
        linked_kinds: set[str] = set()
        for event_id in ids:
            if not isinstance(event_id, str) or event_id not in event_by_id:
                raise ScanError(f'{candidate_id}引用了不存在的事件ID：{event_id!r}')
            event = event_by_id[event_id]
            evidence = event.get('evidence', {})
            event_anchor = evidence.get('anchor') if isinstance(evidence, dict) else None
            if not isinstance(event_anchor, str) or event_anchor not in sentence:
                raise ScanError(f'{candidate_id}关联事件{event_id}的evidence.anchor不在候选原句中')
            linked_kinds.add(event.get('kind'))
            used_event_ids.add(event_id)
        for dimension in item_dimensions:
            allowed = KIND_FOR_DIMENSION.get(dimension)
            if allowed and not (linked_kinds & allowed):
                raise ScanError(f'{candidate_id}标记维度{dimension}，但关联事件缺少对应kind={sorted(allowed)}')
        confirmed_count += 1

    unlinked = sorted(set(event_by_id) - used_event_ids)
    if unlinked:
        raise ScanError('存在没有关联到候选/人工补充审阅项的事件；请在候选JSON追加origin=manual的审阅项并链接：' + '、'.join(unlinked))
    return {
        'candidate_count': len(candidates),
        'confirmed': confirmed_count,
        'dismissed': dismissed_count,
        'event_count': len(events),
        'draft_sha256': doc['draft_sha256'],
        'review_path': json_path,
    }




def _quick_event_covers(event: dict, dimension: str, mentions: list[dict]) -> bool:
    """Require both a compatible event kind and the same tracked entity/path."""
    kind = event.get('kind')
    path = event.get('path')
    if not isinstance(path, str):
        return False
    char_ids = {x.get('id') for x in mentions if x.get('type') == 'character'}
    item_ids = {x.get('id') for x in mentions if x.get('type') == 'item'}

    if dimension == 'spatial' and kind == 'movement':
        return any(path == f'/characters/{entity_id}/location' for entity_id in char_ids) or any(
            path == f'/items/{entity_id}/location' for entity_id in item_ids)
    if dimension == 'knowledge' and kind == 'knowledge':
        return any(path.startswith(f'/characters/{entity_id}/knowledge/') for entity_id in char_ids)
    if dimension == 'memory' and kind == 'memory':
        return any(path.startswith(f'/characters/{entity_id}/memory/') for entity_id in char_ids)
    if dimension == 'relationships' and kind == 'relationship' and path.startswith('/relationships/'):
        after = event.get('after')
        participants = after.get('participants', []) if isinstance(after, dict) else []
        return isinstance(participants, list) and bool(char_ids & set(x for x in participants if isinstance(x, str)))
    if dimension == 'inventory' and kind in {'inventory', 'movement'}:
        return any(path == f'/items/{entity_id}/holder' or path == f'/items/{entity_id}/location'
                   for entity_id in item_ids)
    if dimension == 'time' and kind == 'time':
        return path == '/timeline/world_clock/tick'
    return False

def quick_check(root: Path, draft: Path, chapter: int, max_hints: int = 12, state: dict | None = None) -> dict:
    """Fast, read-only cue-to-event cross-check for the normal chapter path.

    It never asks the agent to review every candidate and never writes review
    files. A cue is covered when an existing event's exact evidence anchor is
    inside the same sentence and its event kind matches the cue dimension.
    Uncovered cues are advisory hints, not automatic failures.
    """
    root = root.expanduser().resolve()
    draft = draft.expanduser().resolve()
    try:
        draft_rel = draft.relative_to(root).as_posix()
    except ValueError as exc:
        raise ScanError('正文草稿必须位于项目工作区内') from exc
    if not draft.is_file():
        raise ScanError(f'正文草稿不存在：{draft}')
    if chapter < 1:
        raise ScanError('章号必须是正整数')

    if state is None:
        ledger = _load_ledger()
        replay = ledger.load_and_replay(root, check_live_views=False)
        expected = replay['chapter'] + 1
        if chapter != expected:
            raise ScanError(f'当前ULF HEAD为第{replay["chapter"]}章；快速检查目标应为下一章第{expected}章')
        current_state = replay['state']
    else:
        # releasecheck passes the exact preflight replay state so the full ULF
        # history is not replayed a second time in the same chapter.
        current_state = state

    change_path = root / 'ledger' / 'ulf' / 'changes' / f'ch{chapter:04d}.json'
    if not change_path.is_file():
        # The canonical ULF preflight below reports the missing event file.
        return {'candidate_count': 0, 'covered_count': 0, 'hints': [], 'skipped': '事件文件尚未创建'}
    event_doc = _load_json(change_path)
    events = event_doc.get('events') if isinstance(event_doc, dict) else None
    if not isinstance(events, list):
        raise ScanError('ULF事件文件events必须为数组')

    text = draft.read_text(encoding='utf-8')
    catalog = _entity_catalog(current_state)
    candidate_count = 0
    covered_count = 0
    hints = []
    seen = set()
    for line, sentence in _sentences(text):
        mentions, cues = _scan_sentence(sentence, catalog)
        if not cues or (not mentions and 'time' not in cues):
            continue
        dimensions = tuple(cues.keys())
        key = (sentence, dimensions)
        if key in seen:
            continue
        seen.add(key)
        candidate_count += 1

        covered_dimensions = set()
        matched_event_ids = []
        for event in events:
            if not isinstance(event, dict):
                continue
            evidence = event.get('evidence')
            anchor = evidence.get('anchor') if isinstance(evidence, dict) else None
            if not isinstance(anchor, str) or not anchor.strip() or anchor not in sentence:
                continue
            matched = False
            for dimension in dimensions:
                if _quick_event_covers(event, dimension, mentions):
                    covered_dimensions.add(dimension)
                    matched = True
            if matched and isinstance(event.get('id'), str):
                matched_event_ids.append(event['id'])

        missing = [dimension for dimension in dimensions
                   if dimension not in covered_dimensions]
        if not missing:
            covered_count += 1
            continue
        hints.append({
            'line': line,
            'text': sentence,
            'missing_dimensions': missing,
            'entities': mentions,
            'matched_event_ids': matched_event_ids,
        })

    feature_hints = _feature_negation_hints(text, current_state, events)
    persona_hints = _persona_behavior_hints(text, current_state, events)
    all_hints = hints + feature_hints + persona_hints
    return {
        'candidate_count': candidate_count,
        'covered_count': covered_count,
        'hints': all_hints[:max_hints],
        'remaining_hints': max(0, len(all_hints) - max_hints),
        'feature_hint_count': len(feature_hints),
        'persona_hint_count': len(persona_hints),
        'draft_sha256': _sha(draft),
        'draft': draft_rel,
    }

ARC_SCHEMA = 'ulf-arcs-v1'
ARC_CERT_SCHEMA = 'ulf-arc-audit-v1'


def _object_hash(value) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(payload).hexdigest()


def load_arcs(root: Path) -> list | None:
    """弧界声明 <root>/ledger/ulf/arcs.json；不存在时弧门禁整体停用。"""
    path = root / 'ledger' / 'ulf' / 'arcs.json'
    if not path.is_file():
        return None
    doc = _load_json(path)
    if not isinstance(doc, dict) or doc.get('schema') != ARC_SCHEMA \
            or not isinstance(doc.get('arcs'), list) or not doc['arcs']:
        raise ScanError('arcs.json结构错误：须为{ schema: ulf-arcs-v1, arcs: [...] }')
    for entry in doc['arcs']:
        if not isinstance(entry, dict) or not isinstance(entry.get('arc'), int) \
                or not isinstance(entry.get('from_chapter'), int) \
                or not isinstance(entry.get('to_chapter'), int) \
                or entry['from_chapter'] > entry['to_chapter']:
            raise ScanError('arcs.json每弧必须声明整数arc/from_chapter/to_chapter且from<=to')
    return doc['arcs']


def _arc_cert_path(root: Path, arc: int) -> Path:
    return root / 'ledger' / 'ulf' / 'arc_audits' / f'arc{arc:04d}.json'


def _published_chapter(root: Path, chapter: int) -> Path:
    matches = sorted((root / 'chapters').glob(f'vol*/ch{chapter:04d}.md'))
    if len(matches) != 1:
        raise ScanError(f'第{chapter}章已发布正文必须恰好存在1份，当前找到{len(matches)}份')
    return matches[0]


def _verify_chapter_candidates(root: Path, chapter: int) -> dict:
    """弧证书的逐章核验：候选逐条处置完毕，且审阅对象与已发布正文逐字一致。

    认文本哈希不认路径：候选清单登记的是草稿路径，发布后正文移入 chapters/，
    只要 SHA256 与发布稿一致即证明审阅针对的就是发布文本。
    """
    json_path, _md_path = _candidate_paths(root, chapter)
    if not json_path.is_file():
        raise ScanError(f'第{chapter}章缺少变化候选清单，无法签发弧证书（先逐章运行scan并完成审阅）')
    doc = _load_json(json_path)
    if not isinstance(doc, dict) or doc.get('schema') != SCHEMA or doc.get('chapter') != chapter:
        raise ScanError(f'第{chapter}章候选清单schema或章号错误')
    published = _published_chapter(root, chapter)
    if doc.get('draft_sha256') != _sha(published):
        raise ScanError(f'第{chapter}章候选清单对应的正文哈希与已发布正文不一致；审阅对象不是发布文本，须重新扫描审阅')
    reviews = doc.get('dimension_review')
    if not isinstance(reviews, dict) or set(reviews) != set(DIMENSIONS) \
            or any(reviews.get(x) is not True for x in DIMENSIONS):
        raise ScanError(f'第{chapter}章五维人工复核未全部确认')
    if doc.get('new_character_reviewed') is not True:
        raise ScanError(f'第{chapter}章新人物复核未确认')
    note = doc.get('manual_review_note')
    if not isinstance(note, str) or len(note.strip()) < 8:
        raise ScanError(f'第{chapter}章manual_review_note不足8字')
    change_path = root / 'ledger' / 'ulf' / 'changes' / f'ch{chapter:04d}.json'
    if not change_path.is_file():
        raise ScanError(f'第{chapter}章缺少ULF事件文件')
    event_doc = _load_json(change_path)
    events = event_doc.get('events') if isinstance(event_doc, dict) else None
    if not isinstance(events, list):
        raise ScanError(f'第{chapter}章ULF事件文件events必须为数组')
    event_ids = {e.get('id') for e in events if isinstance(e, dict)}
    candidates = doc.get('candidates')
    if not isinstance(candidates, list):
        raise ScanError(f'第{chapter}章候选清单candidates必须是数组')
    confirmed = dismissed = 0
    for item in candidates:
        if not isinstance(item, dict):
            raise ScanError(f'第{chapter}章候选清单中存在非对象项')
        candidate_id = item.get('id')
        decision = item.get('decision')
        if decision == 'dismissed':
            reason = item.get('resolution_note')
            if not isinstance(reason, str) or len(reason.strip()) < 6:
                raise ScanError(f'第{chapter}章候选{candidate_id}已排除但resolution_note不足6字')
            if item.get('event_ids') not in ([], None):
                raise ScanError(f'第{chapter}章候选{candidate_id}已排除，不应关联事件ID')
            dismissed += 1
        elif decision == 'confirmed':
            ids = item.get('event_ids')
            if not isinstance(ids, list) or not ids or any(x not in event_ids for x in ids):
                raise ScanError(f'第{chapter}章候选{candidate_id}判定为真实变化，但event_ids缺失或引用不存在的事件')
            confirmed += 1
        else:
            raise ScanError(f'第{chapter}章候选{candidate_id}尚未审阅处置（decision必须为confirmed或dismissed）')
    return {'chapter': chapter, 'candidates': len(candidates), 'confirmed': confirmed,
            'dismissed': dismissed, 'candidate_file_sha256': _sha(json_path)}


def certify_arc(root: Path, arc_no: int) -> dict:
    """弧末大扫签发证书：上一弧全部章节候选处置完毕才许签发。"""
    root = root.expanduser().resolve()
    arcs = load_arcs(root)
    if arcs is None:
        raise ScanError('未找到arcs.json，无法签发弧证书')
    entry = next((a for a in arcs if a['arc'] == arc_no), None)
    if entry is None:
        raise ScanError(f'arcs.json未声明第{arc_no}弧')
    chapters = [_verify_chapter_candidates(root, chapter)
                for chapter in range(entry['from_chapter'], entry['to_chapter'] + 1)]
    cert = {'schema': ARC_CERT_SCHEMA, 'arc': arc_no,
            'from_chapter': entry['from_chapter'], 'to_chapter': entry['to_chapter'],
            'chapters': chapters, 'unresolved': 0}
    cert['audit_hash'] = _object_hash({k: v for k, v in cert.items() if k != 'audit_hash'})
    cert_path = _arc_cert_path(root, arc_no)
    cert_path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(cert_path, cert)
    return cert


def verify_arc_certificate(root: Path, cert: dict) -> None:
    chapters = [_verify_chapter_candidates(root, chapter)
                for chapter in range(cert['from_chapter'], cert['to_chapter'] + 1)]
    if chapters != cert.get('chapters'):
        raise ScanError('弧大扫证书与当前候选清单重算结果不一致；证书签发后候选或正文被改动')
    expected = _object_hash({k: v for k, v in cert.items() if k != 'audit_hash'})
    if cert.get('audit_hash') != expected:
        raise ScanError('弧大扫证书audit_hash不匹配；证书本身可能被修改')


def arc_gate_check(root: Path, chapter: int) -> dict | None:
    """新弧首章门禁：上一弧无有效大扫证书则抛 ScanError；非首章/未声明弧界返回 None。"""
    root = root.expanduser().resolve()
    arcs = load_arcs(root)
    if not arcs:
        return None
    ordered = sorted(arcs, key=lambda a: a['from_chapter'])
    for idx, entry in enumerate(ordered):
        if entry['from_chapter'] == chapter and idx > 0:
            prev = ordered[idx - 1]
            cert_path = _arc_cert_path(root, prev['arc'])
            if not cert_path.is_file():
                raise ScanError(
                    f'第{chapter}章是第{entry["arc"]}弧首章：上一弧（第{prev["arc"]}弧，'
                    f'第{prev["from_chapter"]}-{prev["to_chapter"]}章）大扫证书缺失；'
                    f'先逐章完成候选审阅，再运行：python3 tools/change_scan.py certify-arc --root "{root}" --arc {prev["arc"]}')
            cert = _load_json(cert_path)
            if not isinstance(cert, dict) or cert.get('schema') != ARC_CERT_SCHEMA \
                    or cert.get('arc') != prev['arc'] \
                    or cert.get('from_chapter') != prev['from_chapter'] \
                    or cert.get('to_chapter') != prev['to_chapter'] \
                    or cert.get('unresolved') != 0:
                raise ScanError('弧大扫证书与arcs.json声明的上一弧范围不一致或仍有未处置候选')
            verify_arc_certificate(root, cert)
            return {'arc': prev['arc'], 'audit_hash': cert['audit_hash']}
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='command', required=True)
    scan_p = sub.add_parser('scan', help='扫描正文中的人物/物品/地点状态变化线索并生成审阅清单')
    scan_p.add_argument('--root', required=True)
    scan_p.add_argument('--draft', required=True)
    scan_p.add_argument('--chapter', type=int, required=True)
    scan_p.set_defaults(func='scan')
    audit_p = sub.add_parser('audit', help='核对候选审阅、正文哈希、事件ID与证据锚点')
    audit_p.add_argument('--root', required=True)
    audit_p.add_argument('--draft', required=True)
    audit_p.add_argument('--chapter', type=int, required=True)
    audit_p.set_defaults(func='audit')
    quick_p = sub.add_parser('quick', help='快速只读检查：将变化线索匹配到现有ULF事件，不生成审阅文件')
    quick_p.add_argument('--root', required=True)
    quick_p.add_argument('--draft', required=True)
    quick_p.add_argument('--chapter', type=int, required=True)
    quick_p.set_defaults(func='quick')
    cert_p = sub.add_parser('certify-arc', help='弧末大扫：核验整弧候选处置并签发证书（新弧首章门禁前置）')
    cert_p.add_argument('--root', required=True)
    cert_p.add_argument('--arc', type=int, required=True)
    cert_p.set_defaults(func='certify-arc')
    args = ap.parse_args()
    try:
        if args.func == 'scan':
            result = scan(Path(args.root), Path(args.draft), args.chapter)
            print(f"CHANGE_SCAN｜候选数={result['count']}｜正文SHA256={result['sha256']}")
            print(f"REVIEW_JSON｜{result['json']}")
            print(f"READABLE_REPORT｜{result['markdown']}")
            print('提示：候选仅是线索；完成JSON人工审阅、五维复核和新人物复核后再运行audit。')
        elif args.func == 'certify-arc':
            cert = certify_arc(Path(args.root), args.arc)
            total = sum(c['candidates'] for c in cert['chapters'])
            print(f"ARC_AUDIT_CERT｜弧={cert['arc']}｜章节={cert['from_chapter']}-{cert['to_chapter']}｜候选总数={total}｜未处置=0")
            print(f"ARC_AUDIT_HASH｜{cert['audit_hash']}")
        elif args.func == 'audit':
            result = audit(Path(args.root), Path(args.draft), args.chapter)
            print(f"CHANGE_AUDIT_PASS｜候选={result['candidate_count']}｜确认变化={result['confirmed']}｜排除误报={result['dismissed']}｜关联事件={result['event_count']}")
            print(f"CHANGE_AUDIT_SHA256｜{result['draft_sha256']}")
        else:
            result = quick_check(Path(args.root), Path(args.draft), args.chapter)
            print(f"CHANGE_FASTCHECK｜线索={result['candidate_count']}｜已挂账={result['covered_count']}｜待核对={len(result['hints']) + result.get('remaining_hints', 0)}｜只读=是")
            for hint in result['hints']:
                print(f"CHANGE_HINT｜第{hint['line']}行｜缺少维度={'/'.join(hint['missing_dimensions'])}｜{hint['text']}")
            if result.get('remaining_hints'):
                print(f"CHANGE_HINT_REMAINING｜另有{result['remaining_hints']}条提示未展开")
            if result.get('skipped'):
                print(f"CHANGE_FASTCHECK_SKIPPED｜{result['skipped']}")
        return 0
    except Exception as exc:
        print(f'CHANGE_AUDIT_FAIL｜{exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
