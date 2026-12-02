#!/usr/bin/env python3
"""ULF 2.0 — deterministic ledger + narrative-world continuity engine.

The engine verifies mechanically declared state transitions, evidence anchors,
chapter sequence, published-text hashes, snapshots, and a hash-linked root.
It does NOT prove that a submitted narrative claim is semantically true.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

from worldstate import (validate_world_state, validate_world_event,
                        validate_event_document_schema, EVENT_SCHEMA_V2,
                        overdue_ledger_entries)

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
RULES_DIR = PACKAGE_ROOT / 'rules'
MISSING = {'$ulf_missing': True}
SCHEMA = 'ulf-v1'


class LedgerError(Exception):
    pass


def canonical_bytes(value: Any) -> bytes:
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':'), allow_nan=False).encode('utf-8')
    except (TypeError, ValueError) as exc:
        raise LedgerError(f'数据不能规范化为确定性JSON：{exc}') from exc


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def hash_object(value: Any) -> str:
    return sha256_bytes(canonical_bytes(value))


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + '.tmp-', dir=str(path.parent))
    os.close(fd)
    temp = Path(temp_name)
    try:
        temp.write_bytes(data)
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def write_json(path: Path, value: Any) -> None:
    atomic_write(path, canonical_bytes(value) + b'\n')


def reject_duplicate_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'JSON对象存在重复键：{key}')
        result[key] = value
    return result


def parse_json_text(text: str) -> Any:
    return json.loads(text, object_pairs_hook=reject_duplicate_pairs)


def read_json(path: Path) -> Any:
    try:
        return parse_json_text(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise LedgerError(f'缺少文件：{path}')
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LedgerError(f'JSON损坏：{path}：{exc}') from exc


def safe_relative(root: Path, raw: str) -> Path:
    if not isinstance(raw, str) or not raw.strip():
        raise LedgerError('路径必须是非空项目内相对路径')
    candidate = (root / raw).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        raise LedgerError(f'路径越出项目根目录：{raw}')
    return candidate


def current_rules_hash(rules_dir: Path = RULES_DIR) -> str:
    if not rules_dir.is_dir():
        raise LedgerError(f'规则目录不存在：{rules_dir}')
    files = sorted(p for p in rules_dir.glob('*.md') if p.is_file())
    if not files:
        raise LedgerError('规则目录没有可哈希的规则文件')
    payload = [{'name': p.name, 'sha256': sha256_file(p)} for p in files]
    return hash_object(payload)


def current_engine_hash() -> str:
    # v8.9：引擎指纹同时绑定账本引擎与世界/感知校验器（worldstate.py），校验器改版即换指纹。
    here = Path(__file__).resolve().parent
    payload = [{'name': name, 'sha256': sha256_file(here / name)}
               for name in ('ledger.py', 'worldstate.py')]
    return hash_object(payload)


def state_hash(state: dict) -> str:
    return hash_object(state)


def genesis_root(genesis_hash: str) -> str:
    return hash_object({'schema': 'ulf-genesis-root-v1', 'genesis_hash': genesis_hash})


def expected_root(fields: dict) -> str:
    keys = ['chapter', 'previous_root', 'events_hash', 'state_hash',
            'chapter_hash', 'card_hash', 'rules_hash', 'engine_hash',
            'published_path', 'draft_path']
    if 'views_hash' in fields:
        keys.append('views_hash')
    if 'archive_hash' in fields:
        keys.append('archive_hash')
    if 'perception_hash' in fields:
        keys.append('perception_hash')
    payload = {'schema': 'ulf-root-v1'}
    payload.update({k: fields[k] for k in keys})
    return hash_object(payload)


def validate_json_value(value: Any, label: str = '值') -> None:
    if value == MISSING:
        return
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        raise LedgerError(f'{label}不允许浮点数；请用整数或十进制字符串，避免跨环境精度差异')
    if isinstance(value, list):
        for i, item in enumerate(value):
            validate_json_value(item, f'{label}[{i}]')
        return
    if isinstance(value, dict):
        for k, item in value.items():
            if not isinstance(k, str):
                raise LedgerError(f'{label}的对象键必须是字符串')
            validate_json_value(item, f'{label}.{k}')
        return
    raise LedgerError(f'{label}含不支持的数据类型：{type(value).__name__}')


def pointer_parts(pointer: str) -> list[str]:
    if not isinstance(pointer, str) or not pointer.startswith('/'):
        raise LedgerError('事件path必须是JSON Pointer，且以/开头')
    raw_parts = pointer[1:].split('/')
    if len(raw_parts) < 2 or any(x == '' for x in raw_parts):
        raise LedgerError('事件path至少需要两级且不允许空段，例如 /人物/主角/位置')
    parts = []
    for raw in raw_parts:
        if re.search(r'~(?![01])', raw):
            raise LedgerError(f'JSON Pointer转义非法：{pointer}')
        parts.append(raw.replace('~1', '/').replace('~0', '~'))
    return parts


def get_value(state: dict, parts: list[str]) -> Any:
    node: Any = state
    for part in parts:
        if not isinstance(node, dict) or part not in node:
            return MISSING
        node = node[part]
    return node


def set_value(state: dict, parts: list[str], value: Any, delete: bool = False) -> None:
    node: Any = state
    for part in parts[:-1]:
        if part not in node:
            node[part] = {}
        if not isinstance(node[part], dict):
            raise LedgerError(f'状态路径父节点不是对象：/{"/".join(parts)}')
        node = node[part]
    if delete:
        node.pop(parts[-1], None)
    else:
        node[parts[-1]] = value


def validate_genesis(root: Path) -> tuple[dict, dict, str, str]:
    base = root / 'ledger' / 'ulf'
    genesis_path = base / 'genesis.json'
    head_path = base / 'HEAD.json'
    if not genesis_path.is_file() or not head_path.is_file():
        raise LedgerError('ULF未初始化；先运行 python3 tools/ledger.py init --root 项目工作区')
    genesis = read_json(genesis_path)
    if not isinstance(genesis, dict) or genesis.get('schema') != 'ulf-genesis-v1':
        raise LedgerError('genesis.json schema错误')
    if set(genesis) != {'schema', 'base_chapter', 'baseline_attestation', 'state'}:
        raise LedgerError('genesis.json字段缺失或含未知字段')
    chapter = genesis.get('base_chapter')
    if isinstance(chapter, bool) or not isinstance(chapter, int) or chapter < 0:
        raise LedgerError('genesis.base_chapter必须是非负整数')
    state = genesis.get('state')
    if not isinstance(state, dict):
        raise LedgerError('genesis.state必须是对象')
    validate_json_value(state, 'genesis.state')
    attestation = genesis.get('baseline_attestation')
    if not isinstance(attestation, str) or not attestation.strip():
        raise LedgerError('基线说明为空；必须明确这是新书起点，或说明旧项目基线如何核定')
    gh = hash_object(genesis)
    root_hash = genesis_root(gh)
    sh = state_hash(state)
    head = read_json(head_path)
    if not isinstance(head, dict) or set(head) != {'schema', 'base_chapter', 'chapter', 'genesis_hash', 'root', 'state_hash'}:
        raise LedgerError('HEAD.json字段缺失、含未知字段或不是对象')
    if head.get('schema') != 'ulf-head-v1':
        raise LedgerError('HEAD.json schema错误')
    if head.get('base_chapter') != chapter or head.get('genesis_hash') != gh:
        raise LedgerError('HEAD与genesis不匹配；基线可能被替换')
    try:
        validate_world_state(state, chapter, set(), baseline=True)
    except ValueError as exc:
        raise LedgerError(f'世界状态基线校验失败：{exc}') from exc
    return genesis, state, root_hash, sh


def chapter_file(root: Path, chapter: int) -> Path:
    matches = sorted((root / 'chapters').glob(f'vol*/ch{chapter:04d}.md'))
    if len(matches) != 1:
        raise LedgerError(f'第{chapter}章已发布正文必须恰好存在1份，当前找到{len(matches)}份')
    return matches[0]


def chapter_commit_path(base: Path, chapter: int) -> Path:
    return base / 'commits' / f'ch{chapter:04d}.json'


def chapter_change_path(base: Path, chapter: int) -> Path:
    return base / 'changes' / f'ch{chapter:04d}.json'


def load_livebook_levels(root: Path) -> dict:
    """v8.9.2 活账级别：读取 ledger/livebook/levels.json；缺失/损坏时返回空（全按block）。"""
    path = root / 'ledger' / 'livebook' / 'levels.json'
    if not path.is_file():
        return {}
    try:
        data = read_json(path)
    except Exception:
        return {}
    ledgers = data.get('ledgers', {}) if isinstance(data, dict) else {}
    return ledgers if isinstance(ledgers, dict) else {}


def _livebook_level(levels: dict | None, family: str) -> str:
    entry = (levels or {}).get(family, {})
    level = entry.get('level') if isinstance(entry, dict) else None
    return level if level in ('block', 'hint', 'observe', 'candidate') else 'block'


def livebook_revision_hash(root: Path, chapter: int) -> str | None:
    """v8.9.2 改稿受验：返回活账登记册中该章最新修订的新正文哈希（无修订返回None）。

    修订记录本身经 livebook 哈希链与周期门禁把关；此处只读取最新一条的
    new_sha256 供重放比对。登记册缺失/损坏时返回None（按未修订处理，旧哈希照验）。
    """
    path = root / 'ledger' / 'livebook' / 'registry.json'
    if not path.is_file():
        return None
    try:
        data = read_json(path)
    except Exception:
        return None
    revisions = data.get('revisions', []) if isinstance(data, dict) else []
    found = None
    for record in revisions:
        if isinstance(record, dict) and record.get('chapter') == chapter:
            found = record.get('new_sha256')
    return found if isinstance(found, str) else None


def validate_and_apply_events(state: dict, events_doc: dict, chapter: int,
                              chapter_text: str, known_ids: set[str],
                              expected_source: str | None = None,
                              derive_auto_before: bool = False,
                              perception_log: list | None = None,
                              livebook_levels: dict | None = None,
                              livebook_warnings: list | None = None) -> tuple[dict, int]:
    if not isinstance(events_doc, dict):
        raise LedgerError(f'第{chapter}章事件文件必须是对象')
    try:
        event_schema = validate_event_document_schema(events_doc, chapter)
    except ValueError as exc:
        raise LedgerError(str(exc)) from exc
    expected_doc_keys = {'schema', 'chapter', 'no_change_reason', 'view_change_reason', 'events'}
    if event_schema == 'v2':
        expected_doc_keys.add('checked_dimensions')
    if set(events_doc) != expected_doc_keys:
        raise LedgerError(f'第{chapter}章事件文件字段缺失或含未知字段')
    if event_schema == 'v1' and 'world_model' in state:
        raise LedgerError(f'第{chapter}章在世界模型启用后仍使用v1事件格式；必须用v2事件并登记因果/知识/记忆/空间/关系类型，禁止绕过专项约束')
    if events_doc.get('chapter') != chapter:
        raise LedgerError(f'事件文件章号不匹配：期望{chapter}，实际{events_doc.get("chapter")}')
    events = events_doc.get('events')
    if not isinstance(events, list):
        raise LedgerError(f'第{chapter}章events必须是数组')
    view_change_reason = events_doc.get('view_change_reason', '')
    if not isinstance(view_change_reason, str):
        raise LedgerError(f'第{chapter}章view_change_reason必须是字符串')
    no_change_reason = events_doc.get('no_change_reason', '')
    if not events and (not isinstance(no_change_reason, str) or len(no_change_reason.strip()) < 8):
        raise LedgerError(f'第{chapter}章无状态变化时，no_change_reason必须填写至少8字的核查说明')
    if events and no_change_reason:
        raise LedgerError(f'第{chapter}章有事件时，no_change_reason必须留空，避免互相矛盾')

    working = json.loads(canonical_bytes(state).decode('utf-8'))
    # v8.9.1：先记下本章开始时已逾期的活账条目；本章结束时仍未处置的才拦截。
    overdue_at_start = overdue_ledger_entries(state, chapter)
    for index, event in enumerate(events, 1):
        label = f'第{chapter}章第{index}条事件'
        if not isinstance(event, dict):
            raise LedgerError(f'{label}必须是对象')
        required = {'id', 'op', 'path', 'after', 'reason', 'evidence'}
        if event_schema == 'v2':
            required |= {'kind', 'causality'}
        optional = {'before'}
        if event_schema == 'v2':
            optional.add('before_auto')
        extra = set(event) - required - optional
        missing = required - set(event)
        if missing or extra:
            raise LedgerError(f'{label}字段错误；缺少={sorted(missing)}；未知={sorted(extra)}')
        if 'before_auto' in event and event['before_auto'] is not True:
            raise LedgerError(f'{label}.before_auto若存在只能为true；它表示before由程序推导')
        event_id = event['id']
        if (not isinstance(event_id, str)
                or not re.fullmatch(rf'ch{chapter:04d}-e\d{{3,}}', event_id)
                or event_id in known_ids):
            raise LedgerError(f'{label}事件ID格式非法或全链重复；必须使用 ch{chapter:04d}-eNNN：{event_id!r}')
        op = event['op']
        if op not in ('set', 'delete'):
            raise LedgerError(f'{label}op仅允许set/delete')
        parts = pointer_parts(event['path'])
        actual = get_value(working, parts)
        auto_requested = (event_schema == 'v2' and derive_auto_before
                          and ('before' not in event or event.get('before_auto') is True))
        if 'before' not in event and not auto_requested:
            raise LedgerError(f'{label}缺少before；仅当前章节prepublish可通过before_auto=true让程序推导，历史重放必须保留已解析before')
        if auto_requested:
            event['before'] = json.loads(canonical_bytes(actual).decode('utf-8'))
            event['before_auto'] = True
        before, after = event['before'], event['after']
        validate_json_value(before, label + '.before')
        validate_json_value(after, label + '.after')
        if event_schema == 'v2':
            try:
                verdict = validate_world_event(working, event, chapter, known_ids)
            except ValueError as exc:
                raise LedgerError(f'{label}世界连续性校验失败：{exc}') from exc
            if verdict is not None and perception_log is not None:
                perception_log.append(verdict)
        known_ids.add(event_id)
        if canonical_bytes(actual) != canonical_bytes(before):
            raise LedgerError(f'{label}连续性失败：{event["path"]}的before与前态不一致；期望={actual!r}，提交={before!r}')
        if op == 'set':
            if after == MISSING:
                raise LedgerError(f'{label} set操作的after不能是MISSING')
            if canonical_bytes(before) == canonical_bytes(after):
                raise LedgerError(f'{label}是无效空变更：before与after相同')
            set_value(working, parts, after)
            if event_schema == 'v2' and event.get('kind') == 'character':
                character_id = parts[1]
                tracked = working['world_model']['tracked_characters']
                if character_id not in tracked:
                    tracked.append(character_id)
        else:
            if before == MISSING or after != MISSING:
                raise LedgerError(f'{label} delete必须删除已存在值，且after使用{{"$ulf_missing":true}}')
            set_value(working, parts, None, delete=True)

        reason = event['reason']
        if not isinstance(reason, str) or len(reason.strip()) < 4:
            raise LedgerError(f'{label}必须说明变化原因（至少4字）')
        evidence = event['evidence']
        if not isinstance(evidence, dict) or set(evidence) != {'source', 'anchor'}:
            raise LedgerError(f'{label} evidence必须且只能包含source、anchor')
        source = evidence['source']
        anchor = evidence['anchor']
        if not isinstance(source, str) or not source.strip():
            raise LedgerError(f'{label} evidence.source不能为空')
        if expected_source is not None and source != expected_source:
            raise LedgerError(f'{label} evidence.source必须指向本章草稿：期望={expected_source!r}，实际={source!r}')
        if not isinstance(anchor, str) or anchor != anchor.strip() or len(anchor) < 6:
            raise LedgerError(f'{label} evidence.anchor至少6字，不得有首尾空格，且必须是正文原文')
        if anchor not in chapter_text:
            raise LedgerError(f'{label}证据锚句未在对应章节正文中逐字出现：{anchor!r}')
        try:
            validate_world_state(working, chapter, known_ids)
        except ValueError as exc:
            raise LedgerError(f'{label}应用后的世界状态不合法：{exc}') from exc
    # v8.9.1 活账门禁：本章开始时已逾期、本章结束时仍未处置的条目，预检与重放一律拦截。
    # v8.9.2 级别执行：未结项/期限账级别为 hint/observe 时不拦截，逾期转入
    # livebook_warnings 由预检如实报告（降级不等于消失，命中仍逐条列明）。
    overdue_at_end = overdue_ledger_entries(working, chapter)
    blocking = []
    for key in overdue_at_start:
        if key not in overdue_at_end:
            continue
        family = 'deadlines' if key.startswith('deadlines.') else 'open_items'
        if _livebook_level(livebook_levels, family) == 'block':
            blocking.append(overdue_at_end[key])
        elif livebook_warnings is not None:
            livebook_warnings.append(overdue_at_end[key])
    if blocking:
        raise LedgerError(f'第{chapter}章活账逾期未结：' + '；'.join(blocking)
                          + '。请以事件了结（未结项status=closed／期限status=met或waived）、'
                          '展期（顺延due，期限只许顺延）或认账（期限status=missed）；不得无声越过。')
    return working, len(events)


VIEW_DIRS = ('state', 'bible', 'ledger', 'summary', 'handoff', 'plan', 'log', 'pack')
VIEW_ROOT_FILES = ('project.json', 'STATE.md', 'RESUME.md')


def current_ledger_views_manifest(root: Path, exclude_dirs: tuple[str, ...] = ()) -> list[dict]:
    """Hash project-side ledger, state, plan, summary, and evidence views.

    ULF's own directory is excluded because its event/commit/snapshot files
    have dedicated hashes and including them would create a recursive hash.
    """
    files: dict[str, Path] = {}
    for rel in VIEW_ROOT_FILES:
        path = root / rel
        if path.is_file():
            files[rel] = path
    excluded = set(exclude_dirs)
    for dirname in VIEW_DIRS:
        if dirname in excluded:
            continue
        folder = root / dirname
        if not folder.exists():
            continue
        if folder.is_symlink():
            raise LedgerError(f'账本归档目录不得是符号链接：{dirname}')
        for path in folder.rglob('*'):
            if path.is_symlink():
                raise LedgerError(f'账本归档不接受符号链接：{path.relative_to(root).as_posix()}')
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if rel.startswith('ledger/ulf/'):
                continue
            files[rel] = path
    result = []
    for rel, path in sorted(files.items()):
        raw = path.read_bytes()
        result.append({'path': rel, 'sha256': sha256_bytes(raw), 'size': len(raw)})
    return result


def archive_ledger_views(root: Path, base: Path, chapter: int) -> str:
    """Freeze project-side ledgers/views for this chapter before commit."""
    manifest = current_ledger_views_manifest(root)
    archive_root = base / 'archive'
    archive_root.mkdir(parents=True, exist_ok=True)
    target = archive_root / f'ch{chapter:04d}'
    if target.exists():
        shutil.rmtree(target)
    temp = Path(tempfile.mkdtemp(prefix=f'ch{chapter:04d}.tmp-', dir=str(archive_root)))
    try:
        files_dir = temp / 'files'
        files_dir.mkdir(parents=True, exist_ok=True)
        for item in manifest:
            source = safe_relative(root, item['path'])
            dest = files_dir / item['path']
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)
            if sha256_file(dest) != item['sha256']:
                raise LedgerError(f'账本快照复制后哈希不一致：{item["path"]}')
        write_json(temp / 'manifest.json', manifest)
        digest = hash_object(manifest)
        os.replace(temp, target)
        return digest
    finally:
        if temp.exists():
            shutil.rmtree(temp, ignore_errors=True)


def verify_archive(root: Path, base: Path, chapter: int, expected_hash: str) -> list[dict]:
    archive = base / 'archive' / f'ch{chapter:04d}'
    manifest_path = archive / 'manifest.json'
    manifest = read_json(manifest_path)
    if not isinstance(manifest, list) or hash_object(manifest) != expected_hash:
        raise LedgerError(f'第{chapter}章账本视图归档清单哈希不一致')
    seen = set()
    for item in manifest:
        if not isinstance(item, dict) or set(item) != {'path', 'sha256', 'size'}:
            raise LedgerError(f'第{chapter}章账本归档清单字段错误')
        rel = item['path']
        if not isinstance(rel, str) or rel in seen:
            raise LedgerError(f'第{chapter}章账本归档路径非法或重复：{rel!r}')
        seen.add(rel)
        stored = safe_relative(archive / 'files', rel)
        if not stored.is_file() or sha256_file(stored) != item['sha256'] or stored.stat().st_size != item['size']:
            raise LedgerError(f'第{chapter}章账本归档文件缺失或被修改：{rel}')
    files_root = archive / 'files'
    actual_paths = set()
    if files_root.exists():
        for path in files_root.rglob('*'):
            if path.is_symlink():
                raise LedgerError(f'第{chapter}章账本归档包含符号链接：{path}')
            if path.is_file():
                actual_paths.add(path.relative_to(files_root).as_posix())
    if actual_paths != seen:
        raise LedgerError(f'第{chapter}章账本归档存在清单外文件或缺失文件')
    return manifest


def load_and_replay(root: Path, rules_dir: Path = RULES_DIR,
                    allow_pending_chapter: int | None = None,
                    check_live_views: bool = True) -> dict:
    base = root / 'ledger' / 'ulf'
    genesis, state, prev_root, prev_state_hash = validate_genesis(root)
    base_chapter = genesis['base_chapter']
    head = read_json(base / 'HEAD.json')
    head_chapter = head.get('chapter')
    if isinstance(head_chapter, bool) or not isinstance(head_chapter, int) or head_chapter < base_chapter:
        raise LedgerError('HEAD.chapter非法')
    commits_dir = base / 'commits'
    commits_dir.mkdir(parents=True, exist_ok=True)
    existing_commit_numbers = set()
    for p in commits_dir.glob('ch*.json'):
        m = re.fullmatch(r'ch(\d{4})\.json', p.name)
        if not m:
            raise LedgerError(f'commit目录存在无法识别的文件：{p.name}')
        existing_commit_numbers.add(int(m.group(1)))
    expected_numbers = set(range(base_chapter + 1, head_chapter + 1))
    if existing_commit_numbers != expected_numbers:
        extras = existing_commit_numbers - expected_numbers
        pending_file = (base / 'pending' / f'ch{allow_pending_chapter:04d}.json') if allow_pending_chapter else None
        recoverable_orphan = (allow_pending_chapter == head_chapter + 1 and extras == {allow_pending_chapter}
                              and existing_commit_numbers == expected_numbers | extras
                              and pending_file is not None and pending_file.is_file())
        if not recoverable_orphan:
            raise LedgerError(f'提交链不连续或存在孤儿提交；HEAD要求={sorted(expected_numbers)}，实际={sorted(existing_commit_numbers)}')

    known_ids: set[str] = set()
    count = 0
    for chapter in range(base_chapter + 1, head_chapter + 1):
        commit_path = chapter_commit_path(base, chapter)
        change_path = chapter_change_path(base, chapter)
        if not change_path.is_file():
            raise LedgerError(f'第{chapter}章缺少事件记录：{change_path}')
        commit = read_json(commit_path)
        if not isinstance(commit, dict) or commit.get('schema') != 'ulf-commit-v1':
            raise LedgerError(f'第{chapter}章提交证书schema错误')
        required_commit = {'schema', 'chapter', 'previous_root', 'events_hash', 'state_hash',
                           'chapter_hash', 'card_hash', 'rules_hash', 'engine_hash',
                           'published_path', 'draft_path', 'views_hash', 'archive_hash', 'root', 'event_count', 'semantic_verification'}
        if not required_commit <= set(commit) <= required_commit | {'perception_hash'}:
            raise LedgerError(f'第{chapter}章提交证书字段缺失或含未知字段')
        if commit.get('chapter') != chapter:
            raise LedgerError(f'第{chapter}章证书章号错位')
        if commit.get('previous_root') != prev_root:
            raise LedgerError(f'第{chapter}章哈希链断裂：previous_root不匹配')
        if sha256_file(change_path) != commit.get('events_hash'):
            raise LedgerError(f'第{chapter}章事件文件SHA256不一致')
        pub = safe_relative(root, commit.get('published_path', ''))
        if not pub.is_file():
            raise LedgerError(f'第{chapter}章已发布正文缺失：{commit.get("published_path")}')
        same_chapter_paths = sorted((root / 'chapters').glob(f'vol*/ch{chapter:04d}.md'))
        if len(same_chapter_paths) != 1:
            raise LedgerError(f'第{chapter}章已发布正文必须恰好存在1份，当前找到{len(same_chapter_paths)}份')
        # v8.9.2 受验口径（分章排他）：有修订记录的章只认最新修订哈希（含改回原稿也判不一致，
        # 防改稿被静默撤销）；无修订记录的章只认ULF提交的原哈希。
        revised_hash = livebook_revision_hash(root, chapter)
        expected_hash = revised_hash if revised_hash is not None else commit.get('chapter_hash')
        if sha256_file(pub) != expected_hash:
            raise LedgerError(f'第{chapter}章正文哈希不一致：可能被事后修改')
        text = pub.read_text(encoding='utf-8')
        events_doc = read_json(change_path)
        chapter_perception_log: list = []
        state, n_events = validate_and_apply_events(state, events_doc, chapter, text, known_ids,
                                                    expected_source=commit.get('draft_path'),
                                                    perception_log=chapter_perception_log,
                                                    livebook_levels=load_livebook_levels(root),
                                                    livebook_warnings=[])
        count += n_events
        if commit.get('event_count') != n_events:
            raise LedgerError(f'第{chapter}章事件计数与证书不一致')
        if 'perception_hash' in commit and hash_object(chapter_perception_log) != commit['perception_hash']:
            raise LedgerError(f'第{chapter}章感知校验记录哈希不一致：感知规则/能力/事件可能被事后修改')
        sh = state_hash(state)
        if sh != commit.get('state_hash'):
            raise LedgerError(f'第{chapter}章状态哈希不一致')
        snapshot_path = base / 'snapshots' / f'ch{chapter:04d}.json'
        snapshot = read_json(snapshot_path)
        if snapshot != state:
            raise LedgerError(f'第{chapter}章派生快照与事件重放结果不一致')
        fields = {k: commit.get(k) for k in (
            'chapter', 'previous_root', 'events_hash', 'state_hash', 'chapter_hash',
            'card_hash', 'rules_hash', 'engine_hash', 'published_path', 'draft_path', 'views_hash', 'archive_hash')}
        if 'perception_hash' in commit:
            fields['perception_hash'] = commit['perception_hash']
        verify_archive(root, base, chapter, commit.get('archive_hash'))
        root_hash = expected_root(fields)
        if root_hash != commit.get('root'):
            raise LedgerError(f'第{chapter}章根指纹不匹配')
        prev_root, prev_state_hash = root_hash, sh

    # Reject published chapters that bypassed the sequential ULF commit chain.
    published_numbers = set()
    for path in (root / 'chapters').glob('vol*/ch*.md'):
        match = re.fullmatch(r'ch(\d{4})\.md', path.name)
        if match:
            published_numbers.add(int(match.group(1)))
    uncommitted = sorted(n for n in published_numbers if n > head_chapter)
    if uncommitted:
        pending_file = (root / 'ledger' / 'ulf' / 'pending' / f'ch{allow_pending_chapter:04d}.json') if allow_pending_chapter else None
        allowed = (allow_pending_chapter == head_chapter + 1 and uncommitted == [allow_pending_chapter]
                   and pending_file is not None and pending_file.is_file())
        if not allowed:
            raise LedgerError('发现已发布但尚未进入ULF连续链的章节：' + '、'.join(map(str, uncommitted)))
    if check_live_views and head_chapter > base_chapter:
        latest_archive = verify_archive(root, base, head_chapter, read_json(chapter_commit_path(base, head_chapter)).get('archive_hash'))
        current_views = current_ledger_views_manifest(root)
        if current_views != latest_archive:
            raise LedgerError('项目当前state/bible/ledger/summary/handoff/plan/log/pack视图与最近一次提交快照不一致；不得在两章之间静默修改账本，须在下一章事件中显式承接并于发布后重新归档')
    if head.get('root') != prev_root or head.get('state_hash') != prev_state_hash:
        raise LedgerError('HEAD指纹与事件重放结果不一致')
    head_snap = head.get('chapter')
    if head_snap != head_chapter:
        raise LedgerError('HEAD内部章号不一致')
    return {'chapter': head_chapter, 'root': prev_root, 'state_hash': prev_state_hash,
            'state': state, 'event_count': count, 'base_chapter': base_chapter,
            'genesis_hash': head.get('genesis_hash'), 'committed_chapters': head_chapter-base_chapter,
            'known_ids': known_ids}


def init_project(root: Path, base_chapter: int = 0, baseline_state: dict | None = None,
                 baseline_attestation: str = '') -> Path:
    root = root.expanduser().resolve()
    if isinstance(base_chapter, bool) or not isinstance(base_chapter, int) or base_chapter < 0:
        raise LedgerError('--base-chapter必须是非负整数')
    base = root / 'ledger' / 'ulf'
    if (base / 'genesis.json').exists() or (base / 'HEAD.json').exists():
        raise LedgerError('ULF已存在；拒绝覆盖既有基线或历史链')
    if baseline_state is None:
        raise LedgerError('必须提供完整的--baseline-state JSON快照；空对象也必须显式写入文件，不能静默假定初始状态为空')
    if base_chapter == 0:
        if not baseline_attestation.strip():
            baseline_attestation = '新书起点：第0章之前不存在已发布章节；以显式提供的初始状态JSON作为起始基线。'
    elif not baseline_attestation.strip():
        raise LedgerError('旧项目建立连续性基线时，必须提供--baseline-attestation；不能把未核定状态伪装为新书起点')
    if not isinstance(baseline_state, dict):
        raise LedgerError('基线状态必须是JSON对象')
    validate_json_value(baseline_state, '基线状态')
    def has_leaf(value):
        if isinstance(value, dict): return any(has_leaf(v) for v in value.values())
        if isinstance(value, list): return any(has_leaf(v) for v in value)
        return value is not None and value != ''
    if not has_leaf(baseline_state):
        raise LedgerError('基线状态没有任何已登记的事实；必须先填写至少一项真实起始状态，不能用空账本冒充连续性基线')
    if 'world_model' not in baseline_state:
        raise LedgerError('v8.5新基线必须包含world_model，并完整登记知识/记忆/因果/空间/关系五个维度；旧项目请先迁移')
    try:
        validate_world_state(baseline_state, base_chapter, set(), baseline=True)
    except ValueError as exc:
        raise LedgerError(f'世界连续性基线校验失败：{exc}') from exc
    genesis = {
        'schema': 'ulf-genesis-v1',
        'base_chapter': base_chapter,
        'baseline_attestation': baseline_attestation.strip(),
        'state': baseline_state,
    }
    gh = hash_object(genesis)
    sh = state_hash(baseline_state)
    gr = genesis_root(gh)
    (base / 'changes').mkdir(parents=True, exist_ok=True)
    (base / 'commits').mkdir(parents=True, exist_ok=True)
    (base / 'snapshots').mkdir(parents=True, exist_ok=True)
    (base / 'pending').mkdir(parents=True, exist_ok=True)
    write_json(base / 'genesis.json', genesis)
    write_json(base / 'HEAD.json', {'schema': 'ulf-head-v1', 'base_chapter': base_chapter,
                                    'chapter': base_chapter, 'genesis_hash': gh,
                                    'root': gr, 'state_hash': sh})
    next_chapter = base_chapter + 1
    change_path = chapter_change_path(base, next_chapter)
    if not change_path.exists():
        write_json(change_path, {'schema': 'ulf-events-v2', 'chapter': next_chapter,
                                 'no_change_reason': '', 'view_change_reason': '', 'checked_dimensions': [], 'events': []})
    return base


def preflight(root: Path, chapter: int, draft: Path, card: Path,
              volume: int = 1, rules_dir: Path = RULES_DIR) -> dict:
    root = root.expanduser().resolve()
    draft = draft.expanduser().resolve()
    card = card.expanduser().resolve()
    if not draft.is_file() or not card.is_file():
        raise LedgerError('ULF预检要求正文草稿和单章卡均存在')
    try:
        draft_rel = draft.relative_to(root).as_posix()
    except ValueError:
        raise LedgerError('正文草稿必须位于项目工作区内，才能建立连续性证据引用')
    try:
        card_rel = card.relative_to(root).as_posix()
    except ValueError:
        raise LedgerError('单章卡必须位于项目工作区内，才能建立完整证据引用')
    replay = load_and_replay(root, rules_dir, check_live_views=False)
    expected_chapter = replay['chapter'] + 1
    if chapter != expected_chapter:
        raise LedgerError(f'连续性阻塞：当前HEAD为第{replay["chapter"]}章，下一章必须是第{expected_chapter}章，不允许跳章/倒序')
    base = root / 'ledger' / 'ulf'
    pending_path = base / 'pending' / f'ch{chapter:04d}.json'
    if pending_path.exists():
        raise LedgerError(f'第{chapter}章已有待发布预检证书；正文/单章卡/事件变更如有修改，先运行 ledger.py abort --root ... --chapter {chapter}，再重新预检')
    change_path = chapter_change_path(base, chapter)
    if not change_path.is_file():
        raise LedgerError(f'缺少第{chapter}章事件文件：{change_path}')
    event_bytes_start = change_path.read_bytes()
    event_doc = parse_json_text(event_bytes_start.decode('utf-8'))
    try:
        validate_event_document_schema(event_doc, chapter, require_v2=True)
    except ValueError as exc:
        raise LedgerError(str(exc)) from exc
    if 'world_model' not in replay['state']:
        raise LedgerError('当前项目尚未建立ULF世界连续性基线；新项目需使用v8.5世界状态模板，v8.4旧项目需先执行ledger.py migrate-world')
    # Capture the live view set once; use the same observation for the
    # change-reason check and the pending certificate to avoid a time-of-check gap.
    current_views = current_ledger_views_manifest(root)
    preflight_views_manifest = [item for item in current_views
                                if item['path'] != 'log' and not item['path'].startswith('log/')]
    preflight_views_hash = hash_object(preflight_views_manifest)
    if replay['chapter'] > replay['base_chapter']:
        previous_archive = verify_archive(root, base, replay['chapter'],
                                          read_json(chapter_commit_path(base, replay['chapter'])).get('archive_hash'))
        views_changed = current_views != previous_archive
        view_reason = event_doc.get('view_change_reason', '')
        if views_changed and (not isinstance(view_reason, str) or len(view_reason.strip()) < 8):
            raise LedgerError('项目state/bible/ledger/summary/handoff/plan/log/pack文件相对上次提交发生变化；必须在本章事件文件填写至少8字view_change_reason，说明本次接续/修订')
        if not views_changed and view_reason:
            raise LedgerError('view_change_reason非空，但项目账本视图相对上次提交没有变化；请清空，避免虚报变更')
    elif event_doc.get('view_change_reason'):
        raise LedgerError('首次ULF提交没有历史视图可比较，view_change_reason应留空')
    draft_bytes_start = draft.read_bytes()
    card_bytes_start = card.read_bytes()
    draft_text = draft_bytes_start.decode('utf-8')
    auto_before_count = sum(
        1 for event in event_doc.get('events', [])
        if isinstance(event, dict) and ('before' not in event or event.get('before_auto') is True)
    )
    preflight_perception_log: list = []
    preflight_livebook_warnings: list = []
    state_after, event_count = validate_and_apply_events(
        replay['state'], event_doc, chapter, draft_text, set(replay['known_ids']),
        expected_source=draft_rel, derive_auto_before=True,
        perception_log=preflight_perception_log,
        livebook_levels=load_livebook_levels(root),
        livebook_warnings=preflight_livebook_warnings)
    if auto_before_count:
        # Persist resolved before-values before hashing/freezing the event file.
        # The before_auto marker lets a later aborted/retried preflight safely
        # recompute them if the Agent changed event order/path/after values.
        resolved_bytes = canonical_bytes(event_doc) + b'\n'
        atomic_write(change_path, resolved_bytes)
        event_bytes_start = change_path.read_bytes()
        if event_bytes_start != resolved_bytes:
            raise LedgerError('自动推导before写回事件账本失败；不得继续预检')
    event_hash = sha256_bytes(event_bytes_start)
    draft_hash = sha256_bytes(draft_bytes_start)
    card_hash = sha256_bytes(card_bytes_start)
    rules_hash = current_rules_hash(rules_dir)
    engine_hash = current_engine_hash()
    if isinstance(volume, bool) or not isinstance(volume, int) or volume < 1:
        raise LedgerError('volume必须是正整数')
    published_path = f'chapters/vol{volume:02d}/ch{chapter:04d}.md'
    # Bind mutable project views (except log, whose gate record is written by
    # releasecheck after preflight) into the preflight certificate itself.
    fields = {'chapter': chapter, 'previous_root': replay['root'],
              'events_hash': event_hash, 'state_hash': state_hash(state_after),
              'chapter_hash': draft_hash, 'card_hash': card_hash,
              'rules_hash': rules_hash, 'engine_hash': engine_hash,
              'published_path': published_path, 'draft_path': draft_rel,
              'views_hash': preflight_views_hash}
    if state_after.get('world_model', {}).get('perception_strict') is True:
        # 感知账开启时，本章感知校验记录（含空记录）一律入指纹，证明感知关真实执行过。
        fields['perception_hash'] = hash_object(preflight_perception_log)
    root_hash = expected_root(fields)
    if sha256_file(change_path) != event_hash or sha256_file(draft) != draft_hash or sha256_file(card) != card_hash:
        raise LedgerError('生成待发布证书期间，正文/单章卡/事件文件发生变化；必须重新预检')
    # Re-read immediately before writing the certificate so a concurrent edit
    # during preflight cannot slip between the initial manifest and the binding.
    live_preflight_views_hash = hash_object(current_ledger_views_manifest(root, exclude_dirs=('log',)))
    if live_preflight_views_hash != preflight_views_hash:
        raise LedgerError('生成待发布证书期间，项目账本/状态/计划视图发生变化；必须重新预检')
    # The log directory is excluded because releasecheck writes the gate
    # record after this certificate. All other project views are bound above.
    pending = {'schema': 'ulf-pending-v1', **fields, 'root': root_hash,
               'card_path': card_rel, 'event_count': event_count,
               'state_after': state_after,
               'semantic_verification': 'NOT_PROVEN_BY_HASH'}
    write_json(pending_path, pending)
    return {'chapter': chapter, 'root': root_hash, 'state_hash': fields['state_hash'],
            'event_count': event_count, 'consistency': 'PASS', 'continuity': 'PASS',
            'integrity': 'PASS', 'world_continuity': 'PASS',
            'semantic_verification': 'NOT_PROVEN_BY_HASH',
            'draft_hash': draft_hash, 'card_hash': card_hash, 'events_hash': event_hash,
            'auto_before_count': auto_before_count,
            'perception_records': len(preflight_perception_log),
            'livebook_warnings': preflight_livebook_warnings,
            'pending_path': str(pending_path),
            # Internal in-memory result for the v8.7 fast cue matcher. It is
            # not written into the pending certificate or GLOBAL_FINGERPRINT.
            'state_before': replay['state']}


def abort_pending(root: Path, chapter: int) -> None:
    path = root.expanduser().resolve() / 'ledger' / 'ulf' / 'pending' / f'ch{chapter:04d}.json'
    if not path.is_file():
        raise LedgerError(f'第{chapter}章没有待取消的预检证书')
    path.unlink()


def _ensure_next_change(base: Path, chapter: int) -> None:
    next_change = chapter_change_path(base, chapter + 1)
    if not next_change.exists():
        write_json(next_change, {'schema': 'ulf-events-v2', 'chapter': chapter + 1,
                                 'no_change_reason': '', 'view_change_reason': '', 'checked_dimensions': [], 'events': []})


def _verify_pending_publish(root: Path, chapter: int, replay: dict,
                            pending: dict) -> tuple[dict, dict]:
    base = root / 'ledger' / 'ulf'
    if pending.get('schema') != 'ulf-pending-v1' or pending.get('chapter') != chapter:
        raise LedgerError('待发布证书schema或章号错误')
    if pending.get('previous_root') != replay['root'] or chapter != replay['chapter'] + 1:
        raise LedgerError('发布时HEAD已变化；待发布证书已过期，必须重新预检')
    change_path = chapter_change_path(base, chapter)
    if not change_path.is_file() or sha256_file(change_path) != pending.get('events_hash'):
        raise LedgerError('预检后事件账本发生变化或缺失，禁止发布')
    draft_path = safe_relative(root, pending.get('draft_path', ''))
    card_path = safe_relative(root, pending.get('card_path', ''))
    if not draft_path.is_file() or sha256_file(draft_path) != pending.get('chapter_hash'):
        raise LedgerError('预检后草稿缺失或SHA256发生变化')
    if not card_path.is_file() or sha256_file(card_path) != pending.get('card_hash'):
        raise LedgerError('预检后单章卡缺失或SHA256发生变化')
    if current_rules_hash() != pending.get('rules_hash') or current_engine_hash() != pending.get('engine_hash'):
        raise LedgerError('预检后规则集或ULF引擎版本发生变化；须取消待发布证书并重新预检')
    live_views_hash = hash_object(current_ledger_views_manifest(root, exclude_dirs=('log',)))
    if live_views_hash != pending.get('views_hash'):
        raise LedgerError('预检后项目账本/状态/计划/摘要/交接/规则副本发生变化；必须取消待发布证书，重新预检，禁止把预检后改动直接纳入归档')
    matches = sorted((root / 'chapters').glob(f'vol*/ch{chapter:04d}.md'))
    if len(matches) != 1:
        raise LedgerError(f'第{chapter}章发布正文必须恰好存在1份，当前找到{len(matches)}份')
    published = matches[0]
    published_rel = published.relative_to(root).as_posix()
    if published_rel != pending.get('published_path'):
        raise LedgerError(f"实际发布路径与预检路径不一致：预检={pending.get('published_path')}，实际={published_rel}")
    chapter_hash = sha256_file(published)
    if chapter_hash != pending.get('chapter_hash'):
        raise LedgerError('发布正文与预检正文SHA256不一致；禁止确认提交')
    state_after = pending.get('state_after')
    if not isinstance(state_after, dict) or state_hash(state_after) != pending.get('state_hash'):
        raise LedgerError('待发布状态快照损坏')
    doc = read_json(change_path)
    text = published.read_text(encoding='utf-8')
    publish_perception_log: list = []
    validated_state, event_count = validate_and_apply_events(
        replay['state'], doc, chapter, text, set(replay['known_ids']),
        expected_source=pending.get('draft_path'),
        perception_log=publish_perception_log,
        livebook_levels=load_livebook_levels(root),
        livebook_warnings=[])
    if validated_state != state_after or event_count != pending.get('event_count'):
        raise LedgerError('发布正文事件重放与预检状态不一致')
    if 'perception_hash' in pending and hash_object(publish_perception_log) != pending['perception_hash']:
        raise LedgerError('发布正文感知校验记录与预检不一致；禁止确认提交')
    fields = {k: pending[k] for k in ('chapter', 'previous_root', 'events_hash', 'state_hash',
                                      'chapter_hash', 'card_hash', 'rules_hash', 'engine_hash',
                                      'draft_path', 'published_path', 'views_hash')}
    if 'perception_hash' in pending:
        fields['perception_hash'] = pending['perception_hash']
    root_hash = expected_root(fields)
    if root_hash != pending.get('root'):
        raise LedgerError('实际发布根指纹与待发布证书不一致')
    commit = {'schema': 'ulf-commit-v1', **fields, 'root': root_hash,
              'event_count': event_count,
              'semantic_verification': 'NOT_PROVEN_BY_HASH'}
    return commit, state_after


def finalize(root: Path, chapter: int) -> dict:
    root = root.expanduser().resolve()
    base = root / 'ledger' / 'ulf'
    pending_path = base / 'pending' / f'ch{chapter:04d}.json'
    commit_path = chapter_commit_path(base, chapter)
    pending = read_json(pending_path) if pending_path.is_file() else None
    replay = load_and_replay(root, allow_pending_chapter=chapter, check_live_views=False)

    # Idempotent recovery after a crash that happened after HEAD was committed
    # but before the pending marker was removed / next template was written.
    if replay['chapter'] == chapter and commit_path.is_file():
        commit = read_json(commit_path)
        if pending is not None and pending.get('root') != commit.get('root'):
            raise LedgerError('已提交证书与残留待发布证书不一致；禁止自动清理')
        if pending_path.exists():
            pending_path.unlink()
        _ensure_next_change(base, chapter)
        return load_and_replay(root)

    if pending is None:
        raise LedgerError(f'第{chapter}章没有ULF预检证书，不能确认发布连续性')
    commit_without_archive, state_after = _verify_pending_publish(root, chapter, replay, pending)
    snapshot_path = base / 'snapshots' / f'ch{chapter:04d}.json'

    if commit_path.exists():
        # Crash recovery after the final archive and commit were written but
        # before HEAD. Recreate the exact archive digest and compare the cert.
        archive_manifest = verify_archive(root, base, chapter,
                                          read_json(commit_path).get('archive_hash'))
        archive_hash = hash_object(archive_manifest)
        commit_fields = {k: commit_without_archive[k] for k in (
            'chapter', 'previous_root', 'events_hash', 'state_hash', 'chapter_hash',
            'card_hash', 'rules_hash', 'engine_hash', 'published_path', 'draft_path', 'views_hash')}
        if 'perception_hash' in commit_without_archive:
            commit_fields['perception_hash'] = commit_without_archive['perception_hash']
        commit_fields['archive_hash'] = archive_hash
        root_hash = expected_root(commit_fields)
        commit = {'schema': 'ulf-commit-v1', **commit_fields, 'root': root_hash,
                  'event_count': commit_without_archive['event_count'],
                  'semantic_verification': 'NOT_PROVEN_BY_HASH'}
        existing_commit = read_json(commit_path)
        if existing_commit != commit:
            raise LedgerError('发现孤儿提交证书，但它与待发布证书/归档重算结果不同；停止并人工检查')
        if not snapshot_path.is_file() or read_json(snapshot_path) != state_after:
            raise LedgerError('孤儿提交的状态快照缺失或不匹配；禁止自动修复')
    else:
        archive_hash = archive_ledger_views(root, base, chapter)
        commit_fields = {k: commit_without_archive[k] for k in (
            'chapter', 'previous_root', 'events_hash', 'state_hash', 'chapter_hash',
            'card_hash', 'rules_hash', 'engine_hash', 'published_path', 'draft_path', 'views_hash')}
        if 'perception_hash' in commit_without_archive:
            commit_fields['perception_hash'] = commit_without_archive['perception_hash']
        commit_fields['archive_hash'] = archive_hash
        root_hash = expected_root(commit_fields)
        commit = {'schema': 'ulf-commit-v1', **commit_fields, 'root': root_hash,
                  'event_count': commit_without_archive['event_count'],
                  'semantic_verification': 'NOT_PROVEN_BY_HASH'}
        write_json(snapshot_path, state_after)
        write_json(commit_path, commit)

    new_head = {'schema': 'ulf-head-v1', 'base_chapter': replay['base_chapter'],
                'chapter': chapter, 'genesis_hash': replay['genesis_hash'],
                'root': commit['root'], 'state_hash': commit['state_hash']}
    write_json(base / 'HEAD.json', new_head)
    if pending_path.exists():
        pending_path.unlink()
    _ensure_next_change(base, chapter)
    return load_and_replay(root)


def export_state(root: Path, output: Path) -> Path:
    """Export the deterministically replayed current state for an audited migration."""
    root = root.expanduser().resolve()
    result = load_and_replay(root, check_live_views=True)
    output = output.expanduser()
    if not output.is_absolute():
        output = root / output
    output = output.resolve()
    try:
        rel_output = output.relative_to(root)
    except ValueError:
        raise LedgerError('导出的状态文件必须放在项目工作区内')
    if not rel_output.parts or rel_output.parts[0] in set(VIEW_DIRS) or rel_output.as_posix() in VIEW_ROOT_FILES:
        raise LedgerError('迁移导出必须放在未纳入账本视图的临时目录（例如migration/），避免干扰旧链档案检查')
    if output.exists():
        raise LedgerError(f'拒绝覆盖已有导出文件：{output}')
    write_json(output, result['state'])
    return output


def migrate_world(root: Path, baseline_state: dict, attestation: str) -> dict:
    """Archive a verified v8.4 ULF chain and start a new v2 world-model lineage.

    This is an explicit trust-boundary migration, not a claim that the new
    world model retroactively proves earlier character knowledge or locations.
    """
    root = root.expanduser().resolve()
    old_base = root / 'ledger' / 'ulf'
    legacy_base = root / 'ledger' / 'ulf_legacy_v1'
    if not old_base.is_dir():
        raise LedgerError('找不到既有ledger/ulf；新项目请直接运行init')
    if legacy_base.exists():
        raise LedgerError('ledger/ulf_legacy_v1已存在；拒绝覆盖旧链归档')
    if not isinstance(attestation, str) or len(attestation.strip()) < 12:
        raise LedgerError('迁移必须提供至少12字的基线核定说明')
    for folder in ('pending',):
        pending_dir = old_base / folder
        if pending_dir.exists() and any(pending_dir.glob('ch*.json')):
            raise LedgerError('存在未完成的待发布证书；先完成/取消预检，再迁移')
    replay = load_and_replay(root, check_live_views=True)
    if not isinstance(baseline_state, dict):
        raise LedgerError('迁移基线必须是完整JSON对象')
    validate_json_value(baseline_state, '迁移基线')
    if 'world_model' not in baseline_state:
        raise LedgerError('迁移基线缺少world_model；必须补齐人物知识/记忆/空间/关系数据')
    try:
        validate_world_state(baseline_state, replay['chapter'], set(), baseline=True)
    except ValueError as exc:
        raise LedgerError(f'迁移世界基线校验失败：{exc}') from exc
    missing_roots = set(replay['state']) - set(baseline_state)
    if missing_roots:
        raise LedgerError('迁移状态丢失旧账本顶层域：' + '、'.join(sorted(missing_roots)))

    migration_file = root / 'ledger' / 'world-continuity-migration-baseline.json'
    if migration_file.exists():
        raise LedgerError(f'迁移基线归档文件已存在：{migration_file}')
    legacy_root = replay['root']
    baseline_attestation = (attestation.strip() +
                            f'；迁移前已验证旧链GLOBAL_FINGERPRINT={legacy_root}；'
                            '旧链原样保存在ledger/ulf_legacy_v1；新连续性保证从本基线章之后开始。')
    write_json(migration_file, baseline_state)
    os.replace(old_base, legacy_base)
    try:
        new_base = init_project(root, replay['chapter'], baseline_state, baseline_attestation)
        new_replay = load_and_replay(root, check_live_views=False)
    except Exception:
        if old_base.exists():
            shutil.rmtree(old_base)
        os.replace(legacy_base, old_base)
        if migration_file.exists():
            migration_file.unlink()
        raise
    return {'legacy_root': legacy_root, 'base_chapter': replay['chapter'],
            'new_root': new_replay['root'], 'next_events': str(new_base / 'changes' / f'ch{replay["chapter"]+1:04d}.json'),
            'legacy_archive': str(legacy_base)}


def print_status(result: dict, label: str = 'ULF_PASS') -> None:
    world_status = 'PASS' if 'world_model' in result.get('state', {}) else 'LEGACY_NOT_TRACKED'
    print(f'{label}｜chapter={result["chapter"]}｜一致性=PASS｜连续性=PASS｜世界连续性={world_status}｜完整性=PASS｜事件数={result.get("event_count", 0)}')
    print(f'GLOBAL_FINGERPRINT｜{result["root"]}')
    print(f'STATE_FINGERPRINT｜{result["state_hash"]}')
    print('SEMANTIC_LIMIT｜机器检查知识/记忆来源链、因果引用、地点连通和关系依据字段；不证明角色确实感知/理解/记住，也不证明因果语义真实，仍须独立语义验收')


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='command', required=True)
    init = sub.add_parser('init', help='初始化ULF；旧项目必须声明基线')
    init.add_argument('--root', required=True)
    init.add_argument('--base-chapter', type=int, default=0)
    init.add_argument('--baseline-state', required=True, help='完整基线状态JSON文件；新项目也必须显式提供')
    init.add_argument('--baseline-attestation', default='')
    status = sub.add_parser('status', help='验证全链并输出单一全局指纹')
    status.add_argument('--root', required=True)
    pre = sub.add_parser('preflight', help='验证下一章事件转移并生成待发布证书')
    pre.add_argument('--root', required=True)
    pre.add_argument('--chapter', type=int, required=True)
    pre.add_argument('--draft', required=True)
    pre.add_argument('--card', required=True)
    pre.add_argument('--volume', type=int, default=1)
    abort = sub.add_parser('abort', help='取消指定章节的待发布证书，不删除事件文件')
    abort.add_argument('--root', required=True)
    abort.add_argument('--chapter', type=int, required=True)
    post = sub.add_parser('postpublish', help='核对已发布正文并正式提交连续性链')
    post.add_argument('--root', required=True)
    post.add_argument('--chapter', type=int, required=True)
    export = sub.add_parser('export-state', help='导出经事件重放验证的当前状态，用于旧项目迁移')
    export.add_argument('--root', required=True)
    export.add_argument('--output', required=True)
    migrate = sub.add_parser('migrate-world', help='归档v8.4旧链，并以核定快照建立世界连续性新基线')
    migrate.add_argument('--root', required=True)
    migrate.add_argument('--baseline-state', required=True)
    migrate.add_argument('--attestation', required=True)
    args = ap.parse_args()
    try:
        if args.command == 'init':
            baseline_state = read_json(Path(args.baseline_state)) if args.baseline_state else None
            path = init_project(Path(args.root), args.base_chapter, baseline_state, args.baseline_attestation)
            print(f'ULF_INIT_PASS｜基线章={args.base_chapter}｜目录={path}')
            print(f'NEXT_EVENTS｜{path / "changes" / f"ch{args.base_chapter+1:04d}.json"}')
        elif args.command == 'status':
            print_status(load_and_replay(Path(args.root).expanduser().resolve()))
        elif args.command == 'preflight':
            result = preflight(Path(args.root), args.chapter, Path(args.draft), Path(args.card), volume=args.volume)
            print_status(result, 'ULF_PREFLIGHT_PASS')
            print(f'PENDING_CERTIFICATE｜{result["pending_path"]}')
        elif args.command == 'abort':
            abort_pending(Path(args.root), args.chapter)
            print(f'ULF_ABORT_PASS｜第{args.chapter}章待发布证书已取消，事件账本保留')
        elif args.command == 'postpublish':
            print_status(finalize(Path(args.root), args.chapter))
        elif args.command == 'export-state':
            path = export_state(Path(args.root), Path(args.output))
            print(f'ULF_EXPORT_PASS｜状态快照={path}')
            print('注意｜导出只代表旧链已提交状态；人物知识/记忆等缺失内容必须人工核定，不能由工具猜测')
        elif args.command == 'migrate-world':
            state = read_json(Path(args.baseline_state))
            result = migrate_world(Path(args.root), state, args.attestation)
            print(f'ULF_WORLD_MIGRATION_PASS｜基线章={result["base_chapter"]}')
            print(f'LEGACY_ROOT｜{result["legacy_root"]}')
            print(f'NEW_ROOT｜{result["new_root"]}')
            print(f'LEGACY_ARCHIVE｜{result["legacy_archive"]}')
            print(f'NEXT_EVENTS｜{result["next_events"]}')
        return 0
    except (LedgerError, OSError, ValueError) as exc:
        print(f'ULF_FAIL｜{exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
