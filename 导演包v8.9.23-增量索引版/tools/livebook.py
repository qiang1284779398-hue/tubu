#!/usr/bin/env python3
"""v8.9.2 活账自更新：登记册＋20章周期复盘＋改稿修订＋全账重跑＋升降级（账外账）。

周期节点五步（缺一不发证书，下一周期首章预检阻塞）：
1. 通读：执行器把本周期 20 章正文通读一遍（只读正文），问题写成观察文件；
2. 入册裁决：观察逐条过三问裁决（立账/继续观察/进审查清单/合并/销项）；
3. 改稿：发现的问题在正文里改掉，逐章以修订记录入册（旧哈希须对上 ULF 提交、
   新哈希须对上磁盘现稿；改稿红线——已登记锚句不得改动，锚句校验在重放时把关）；
4. 全账重跑：工具实跑 ULF 全链重放（11 本状态账全量重验，修订稿按修订记录受验）、
   校算逐章重算、表达账逐章对账重折；
5. 升降级与发证：14 本账按命中数走阶梯，签发周期证书。

级别执行范围：未结项/期限（逾期门禁）、校算（预检拦截）、表达（拦截上限）
四本账的级别由工具真实执行；其余各账级别只记录与报告，执行靠单章卡纪律
（见 v8.9.2 补丁边界）。
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

CYCLE_LEN = 20
MIN_OPPORTUNITIES = 3
LEVEL_ORDER = ['block', 'hint', 'observe', 'candidate']
LEDGER_KEYS = ['position', 'items', 'knowledge', 'perception', 'memory',
               'relationships', 'causality', 'time', 'features', 'numeric',
               'open_items', 'deadlines', 'expression', 'arith', 'persona', 'gap']
LEDGER_NAMES = {'position': '位置账', 'items': '物品持有账', 'knowledge': '知识账',
                'perception': '感知账', 'memory': '记忆账', 'relationships': '关系账',
                'causality': '因果账', 'time': '时间账', 'features': '特征账',
                'numeric': '数值账', 'open_items': '未结项账', 'deadlines': '期限账',
                'expression': '表达账', 'arith': '校算账', 'persona': '人设账',
                'gap': '漏登记账'}
DECISIONS = {'new_ledger', 'keep_observing', 'checklist', 'merge', 'drop'}
GENESIS = 'livebook-genesis'


class LivebookError(ValueError):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise LivebookError(message)


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8')


def _entry_hash(prev: str, record: dict) -> str:
    body = {k: v for k, v in record.items() if k != 'entry_hash'}
    return hashlib.sha256(prev.encode('utf-8') + canonical_bytes(body)).hexdigest()


def livebook_dir(root: Path) -> Path:
    return root / 'ledger' / 'livebook'


def registry_path(root: Path) -> Path:
    return livebook_dir(root) / 'registry.json'


def levels_path(root: Path) -> Path:
    return livebook_dir(root) / 'levels.json'


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_bytes(value) + b'\n')


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding='utf-8'))


def load_levels(root: Path) -> dict:
    """各工具读取级别的统一入口：文件不存在返回空（全部按 block 默认）。"""
    path = levels_path(root)
    if not path.is_file():
        return {}
    data = _read_json(path)
    return data.get('ledgers', {}) if isinstance(data, dict) else {}


def level_of(root: Path, key: str) -> str:
    entry = load_levels(root).get(key, {})
    level = entry.get('level') if isinstance(entry, dict) else None
    return level if level in LEVEL_ORDER else 'block'


def init_livebook(root: Path) -> dict:
    path = registry_path(root)
    _need(not path.exists(), '活账登记册已存在，不得重复初始化')
    registry = {'schema': 'ulf-livebook-v1', 'head_hash': GENESIS,
                'observations': [], 'revisions': [], 'cycles': []}
    _write_json(path, registry)
    _write_json(levels_path(root), {'schema': 'ulf-livebook-levels-v1', 'ledgers': {}})
    return registry


def _all_records(registry: dict) -> list:
    return (registry.get('observations', []) + registry.get('revisions', [])
            + registry.get('cycles', []))


def _rechain(registry: dict) -> None:
    """记录内容变更后整体重算哈希链（顺序：观察→修订→周期，内容即证据）。"""
    head = GENESIS
    for record in _all_records(registry):
        record['entry_hash'] = _entry_hash(head, record)
        head = record['entry_hash']
    registry['head_hash'] = head


def load_registry(root: Path) -> dict | None:
    path = registry_path(root)
    if not path.is_file():
        return None
    registry = _read_json(path)
    _need(isinstance(registry, dict) and registry.get('schema') == 'ulf-livebook-v1',
          '活账登记册格式非法')
    head = GENESIS
    for record in _all_records(registry):
        head = _entry_hash(head, record)
        _need(record.get('entry_hash') == head, '活账登记册哈希链断裂：登记内容被事后修改')
    _need(registry.get('head_hash') == head, '活账登记册head_hash不一致')
    return registry


def _append_record(registry: dict, bucket: str, record: dict) -> dict:
    record = dict(record)
    record['entry_hash'] = _entry_hash(registry['head_hash'], record)
    registry[bucket].append(record)
    registry['head_hash'] = record['entry_hash']
    return record


def _validate_observation(raw: Any, idx: int) -> dict:
    _need(isinstance(raw, dict), f'观察文件第{idx + 1}条必须是对象')
    label = raw.get('label')
    desc = raw.get('desc')
    _need(isinstance(label, str) and label.strip(), f'观察文件第{idx + 1}条缺少label（错类名）')
    _need(isinstance(desc, str) and len(desc.strip()) >= 8,
          f'观察文件第{idx + 1}条desc至少8字（问题是什么）')
    evidence = raw.get('evidence')
    _need(isinstance(evidence, list) and evidence
          and all(isinstance(e, dict) and isinstance(e.get('chapter'), int)
                  and isinstance(e.get('anchor'), str) and len(e['anchor'].strip()) >= 6
                  for e in evidence),
          f'观察文件第{idx + 1}条evidence必须是非空数组，每项含chapter与至少6字anchor（过不了三问第二问的不入册）')
    return {'label': label, 'desc': desc, 'evidence': evidence}


def _validate_verdict(ref: str, raw: Any) -> dict:
    _need(isinstance(raw, dict), f'裁决{ref}必须是对象')
    decision = raw.get('decision')
    _need(decision in DECISIONS, f'裁决{ref}.decision必须是{sorted(DECISIONS)}之一')
    note = raw.get('note')
    _need(isinstance(note, str) and len(note.strip()) >= 4, f'裁决{ref}必须填写至少4字note')
    verdict = {'decision': decision, 'note': note}
    if decision == 'new_ledger':
        questions = raw.get('three_questions')
        _need(isinstance(questions, dict)
              and questions.get('itemizable') is True
              and questions.get('anchorable') is True
              and questions.get('rule_writable') is True,
              f'裁决{ref}立账必须三问全过（能拆条目/能指锚点/能写判定规则）')
        target = raw.get('target_ledger')
        _need(isinstance(target, str) and target.strip(), f'裁决{ref}立账必须填写target_ledger（新账名）')
        verdict['three_questions'] = questions
        verdict['target_ledger'] = target
    if decision == 'merge':
        target = raw.get('target_ledger')
        _need(target in LEDGER_KEYS, f'裁决{ref}合并必须指向既有账目key：{LEDGER_KEYS}')
        verdict['target_ledger'] = target
    return verdict


def _published_chapter(root: Path, chapter: int) -> Path | None:
    matches = sorted((root / 'chapters').glob(f'vol*/ch{chapter:04d}.md'))
    return matches[0] if len(matches) == 1 else None


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _validate_revision(root: Path, raw: Any, idx: int, cycle_no: int,
                       chapters: list) -> dict:
    label = f'修订记录第{idx + 1}条'
    _need(isinstance(raw, dict), f'{label}必须是对象')
    chapter = raw.get('chapter')
    _need(isinstance(chapter, int) and chapters[0] <= chapter <= chapters[1],
          f'{label}.chapter必须在本周期章节范围{chapters}内')
    old, new = raw.get('old_sha256'), raw.get('new_sha256')
    for name, value in (('old_sha256', old), ('new_sha256', new)):
        _need(isinstance(value, str) and len(value) == 64
              and all(c in '0123456789abcdef' for c in value),
              f'{label}.{name}必须是64位小写SHA256')
    _need(old != new, f'{label}新旧哈希相同，没有实际改稿')
    summary = raw.get('summary')
    _need(isinstance(summary, str) and len(summary.strip()) >= 8,
          f'{label}必须填写至少8字summary（改了什么）')
    fixes = raw.get('fixes', [])
    _need(isinstance(fixes, list) and all(isinstance(x, str) for x in fixes),
          f'{label}.fixes必须是观察ID/序号字符串数组')
    published = _published_chapter(root, chapter)
    _need(published is not None, f'{label}：第{chapter}章已发布正文必须恰好存在1份')
    _need(_sha256_file(published) == new,
          f'{label}：new_sha256与磁盘现稿不一致——先把改稿落盘，再申报修订')
    commit_file = root / 'ledger' / 'ulf' / 'commits' / f'ch{chapter:04d}.json'
    _need(commit_file.is_file(),
          f'{label}：第{chapter}章无ULF提交记录，无链可核，不得以修订改稿')
    commit = _read_json(commit_file)
    _need(commit.get('chapter_hash') == old,
          f'{label}：old_sha256与ULF提交的正文哈希不一致——修订必须从已提交原文出发')
    return {'chapter': chapter, 'old_sha256': old, 'new_sha256': new,
            'fixes': fixes, 'summary': summary, 'cycle': cycle_no}


def _run_recheck(root: Path, chapters: list) -> dict:
    """全账重跑（工具实跑，不收自述）：ULF全链重放＋校算逐章＋表达对账重折。

    修订记录已先行入册，重放按修订后的正文哈希受验（见 ledger 的修订受验口径）；
    任一项不过抛 LivebookError，由 file_cycle 回滚整周期。
    """
    tools_dir = str(Path(__file__).resolve().parent)
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    report: dict[str, Any] = {}
    genesis = root / 'ledger' / 'ulf' / 'genesis.json'
    if genesis.is_file():
        import ledger as ulf_ledger
        try:
            result = ulf_ledger.load_and_replay(root, check_live_views=False)
        except Exception as exc:
            raise LivebookError(f'全账重跑失败：ULF全链重放未通过：{exc}') from exc
        report['replay'] = f'PASS（重放到第{result["chapter"]}章）'
    else:
        report['replay'] = 'SKIPPED（项目尚无ULF链）'
    import arith_scan
    verified, fails = 0, []
    for chapter in range(chapters[0], chapters[1] + 1):
        published = _published_chapter(root, chapter)
        if published is None:
            continue
        result = arith_scan.scan_text(published.read_text(encoding='utf-8'))
        verified += result['verified']
        fails.extend({'chapter': chapter, **item} for item in result['fails'])
    if fails and level_of(root, 'arith') == 'block':
        detail = '；'.join(f'第{f["chapter"]}章第{f["line"]}行{f["kind"]}：{f["detail"]}'
                            for f in fails[:5])
        raise LivebookError(f'全账重跑失败：校算账逐章重算仍有{len(fails)}处不符：{detail}')
    report['arith'] = f'PASS（已验算式{verified}条，不符{len(fails)}处）'
    expr_registry = root / 'ledger' / 'expression' / 'registry.json'
    if expr_registry.is_file():
        import expression
        for chapter in range(chapters[0], chapters[1] + 1):
            published = _published_chapter(root, chapter)
            if published is not None:
                expression.stage_chapter(root, chapter,
                                         published.read_text(encoding='utf-8'))
        report['expression'] = 'PASS（本周期各章已按现稿重新折入注册表）'
    else:
        report['expression'] = 'SKIPPED（表达账未启用）'
    return report


def file_cycle(root: Path, observations_file: Path, filing_file: Path) -> dict:
    registry = load_registry(root)
    _need(registry is not None, '活账登记册未初始化：先运行 livebook.py init')
    levels_data = _read_json(levels_path(root)) if levels_path(root).is_file() \
        else {'schema': 'ulf-livebook-levels-v1', 'ledgers': {}}
    ledgers = levels_data.setdefault('ledgers', {})

    cycle_no = len(registry['cycles']) + 1
    chapters = [(cycle_no - 1) * CYCLE_LEN + 1, cycle_no * CYCLE_LEN]
    filing = _read_json(filing_file)
    _need(isinstance(filing, dict), '周期申报文件必须是对象')
    _need(filing.get('cycle') == cycle_no,
          f'周期申报cycle必须是{cycle_no}（周期不得跳号/重报）')
    hits = filing.get('hits', {})
    _need(isinstance(hits, dict), '周期申报hits必须是对象')
    for key, entry in hits.items():
        _need(key in LEDGER_KEYS, f'周期申报hits含未知账目key：{key}')
        _need(isinstance(entry, dict)
              and all(isinstance(entry.get(f), int) and not isinstance(entry.get(f), bool)
                      and entry.get(f) >= 0 for f in ('blocks', 'hints', 'opportunities')),
              f'周期申报hits.{key}必须含非负整数blocks/hints/opportunities')

    # 修订止损线（2026-12-02 用户定）：申报可带读感自评 read_score 与改稿轮次
    # revision_rounds，两者同现同缺。轮次硬顶2轮；两轮后自评<8.0 不得自行发证，
    # 必须带操作者裁决 operator_decision（处置写明）升级处理。分数只决定停不停修：
    # ≥8.5 一轮即过；改满两轮 ≥8.0 也过；机检硬伤清零仍是发证前置（全账重跑照旧）。
    read_score = filing.get('read_score')
    revision_rounds = filing.get('revision_rounds')
    _need((read_score is None) == (revision_rounds is None),
          '周期申报read_score与revision_rounds必须同时填写或同时不填')
    if read_score is not None:
        _need(isinstance(read_score, (int, float)) and not isinstance(read_score, bool)
              and 0 <= read_score <= 10, '周期申报read_score必须是0–10的数')
        _need(isinstance(revision_rounds, int) and not isinstance(revision_rounds, bool)
              and revision_rounds >= 1, '周期申报revision_rounds必须是≥1的整数')
        _need(revision_rounds <= 2,
              '改稿轮次不得超过2轮（止损线：两轮后按分数处置，不许继续循环改稿）')
        if revision_rounds >= 2 and read_score < 8.0:
            decision = filing.get('operator_decision')
            _need(isinstance(decision, str) and len(decision.strip()) >= 4,
                  f'两轮改稿后自评{read_score}<8.0：按止损线不得自行发证，'
                  '必须升级操作者裁决，并在申报operator_decision写明处置（降线过/换发动机/砍内容）')

    raw_observations = _read_json(observations_file)
    _need(isinstance(raw_observations, list), '观察文件必须是数组')
    new_observations = [_validate_observation(raw, i) for i, raw in enumerate(raw_observations)]

    verdicts_raw = filing.get('verdicts', {})
    _need(isinstance(verdicts_raw, dict), '周期申报verdicts必须是对象')
    pending_existing = [o for o in registry['observations'] if o['status'] == 'pending']
    refs_needed = {f'new:{i}' for i in range(len(new_observations))}
    refs_needed |= {o['id'] for o in pending_existing}
    _need(set(verdicts_raw) == refs_needed,
          f'本周期每条待裁观察必须且只能有一条裁决；应裁={sorted(refs_needed)}，实裁={sorted(verdicts_raw)}')
    verdicts = {ref: _validate_verdict(ref, verdicts_raw[ref]) for ref in refs_needed}

    # 改稿修订：逐章核验——新哈希对磁盘现稿、旧哈希对 ULF 已提交正文。
    raw_revisions = filing.get('revisions', [])
    _need(isinstance(raw_revisions, list), '周期申报revisions必须是数组')
    revisions = [_validate_revision(root, raw, i, cycle_no, chapters)
                 for i, raw in enumerate(raw_revisions)]
    _need(len({r['chapter'] for r in revisions}) == len(revisions),
          '同一章在一个周期内只能有一条修订记录')

    # 落册前的回滚备份：全账重跑不过，整周期不入册、不发证。
    registry_backup = registry_path(root).read_bytes()
    levels_backup = levels_path(root).read_bytes() if levels_path(root).is_file() else None

    # 观察入册
    added = []
    for i, obs in enumerate(new_observations):
        obs_id = f'obs-{len(registry["observations"]) + 1:04d}'
        record = {'id': obs_id, 'label': obs['label'], 'desc': obs['desc'],
                  'evidence': obs['evidence'], 'found_cycle': cycle_no,
                  'found_chapters': chapters, 'status': 'pending'}
        added.append(_append_record(registry, 'observations', record))
    # 裁决落册
    by_id = {o['id']: o for o in registry['observations']}
    for i, record in enumerate(added):
        record['verdict'] = verdicts[f'new:{i}']
        record['decided_cycle'] = cycle_no
        record['status'] = 'verdicted'
    for obs in pending_existing:
        obs['verdict'] = verdicts[obs['id']]
        obs['decided_cycle'] = cycle_no
        obs['status'] = 'verdicted'
    # 修订入册（位于周期记录之前，哈希链顺序：观察→修订→周期）。
    for revision in revisions:
        _append_record(registry, 'revisions', revision)
    _rechain(registry)

    # 升降级阶梯
    transitions = []
    for key in LEDGER_KEYS:
        entry = ledgers.get(key)
        if entry is None:
            entry = {'level': 'block', 'introduced_cycle': cycle_no,
                     'level_since_cycle': cycle_no}
            ledgers[key] = entry
        filed = hits.get(key, {'blocks': 0, 'hints': 0, 'opportunities': 0})
        entry['last_hits'] = {**filed, 'cycle': cycle_no}
        old = entry['level']
        new, reason = old, '本周期有命中，账在工作，级别不变'
        if filed['blocks'] > 0 and old != 'block':
            new, reason = 'block', f'本周期拦下真错{filed["blocks"]}次，立即升回硬拦截'
        elif filed['blocks'] + filed['hints'] == 0:
            if cycle_no - entry['introduced_cycle'] < 1:
                reason = '首个周期豁免降级（先攒满一个周期样本）'
            elif filed['opportunities'] >= MIN_OPPORTUNITIES:
                idx = LEVEL_ORDER.index(old)
                new = LEVEL_ORDER[min(idx + 1, len(LEVEL_ORDER) - 1)]
                reason = f'零命中且有{filed["opportunities"]}次触发机会，降一级'
            else:
                reason = f'零命中但触发机会只有{filed["opportunities"]}次，记无样本，不降级'
        if new != old:
            entry['level'] = new
            entry['level_since_cycle'] = cycle_no
        transitions.append({'ledger': key, 'name': LEDGER_NAMES[key],
                            'from': old, 'to': new, 'reason': reason,
                            'hits': filed})

    cycle_record = {'cycle': cycle_no, 'chapters': chapters,
                    'observations_added': len(added),
                    'revisions': [r['chapter'] for r in revisions],
                    'verdicts': {ref: verdicts[ref]['decision'] for ref in sorted(verdicts)},
                    'transitions': transitions,
                    'read_score': read_score,
                    'revision_rounds': revision_rounds,
                    'operator_decision': filing.get('operator_decision')}
    _append_record(registry, 'cycles', cycle_record)
    _write_json(registry_path(root), registry)
    _write_json(levels_path(root), levels_data)

    # 全账重跑：不过则整周期回滚（登记册/级别恢复原样），不发证。
    try:
        recheck = _run_recheck(root, chapters)
    except LivebookError:
        registry_path(root).write_bytes(registry_backup)
        if levels_backup is not None:
            levels_path(root).write_bytes(levels_backup)
        raise

    cert = {'cycle': cycle_no, 'chapters': chapters,
            'registry_head': registry['head_hash'],
            'levels': {k: v['level'] for k, v in ledgers.items()},
            'transitions': transitions,
            'revisions': [{'chapter': r['chapter'], 'old_sha256': r['old_sha256'],
                           'new_sha256': r['new_sha256'], 'fixes': r['fixes']}
                          for r in revisions],
            'read_score': read_score,
            'revision_rounds': revision_rounds,
            'recheck': recheck}
    cert['cert_hash'] = hashlib.sha256(canonical_bytes(cert)).hexdigest()
    cert_dir = livebook_dir(root) / 'cycles'
    _write_json(cert_dir / f'cycle{cycle_no:04d}.json', cert)
    return {'cycle': cycle_no, 'chapters': chapters, 'transitions': transitions,
            'observations_added': len(added), 'revisions': len(revisions),
            'recheck': recheck, 'cert_hash': cert['cert_hash']}


def fulfill(root: Path, obs_id: str, ledger_key: str) -> dict:
    registry = load_registry(root)
    _need(registry is not None, '活账登记册未初始化')
    _need(ledger_key in LEDGER_KEYS, f'未知账目key：{ledger_key}')
    for obs in registry['observations']:
        if obs['id'] == obs_id:
            _need(obs['status'] == 'verdicted'
                  and obs.get('verdict', {}).get('decision') == 'new_ledger',
                  f'{obs_id}不是待兑现的立账裁决')
            obs['status'] = 'built'
            obs['built_ledger'] = ledger_key
            obs['built_cycle'] = len(registry['cycles'])
            _rechain(registry)
            _write_json(registry_path(root), registry)
            return obs
    raise LivebookError(f'登记册中没有{obs_id}')


def pending_builds(registry: dict) -> list[dict]:
    current = len(registry['cycles'])
    return [{'id': o['id'], 'label': o['label'],
             'target_ledger': o.get('verdict', {}).get('target_ledger'),
             'age_cycles': current - o.get('decided_cycle', current)}
            for o in registry['observations']
            if o['status'] == 'verdicted'
            and o.get('verdict', {}).get('decision') == 'new_ledger']


def cycle_gate_check(root: Path, chapter: int) -> str | None:
    """下一周期首章门禁：返回问题说明或 None（未启用/未到节点/证书有效）。"""
    if not registry_path(root).is_file():
        return None
    if chapter <= 1 or (chapter - 1) % CYCLE_LEN != 0:
        return None
    need = (chapter - 1) // CYCLE_LEN
    cert_file = livebook_dir(root) / 'cycles' / f'cycle{need:04d}.json'
    if not cert_file.is_file():
        return (f'活账第{need}周期（第{(need - 1) * CYCLE_LEN + 1}–{need * CYCLE_LEN}章）'
                f'复盘证书缺失：先通读该周期正文、导入观察并运行 livebook.py cycle 后再预检')
    cert = _read_json(cert_file)
    body = {k: v for k, v in cert.items() if k != 'cert_hash'}
    if hashlib.sha256(canonical_bytes(body)).hexdigest() != cert.get('cert_hash'):
        return f'活账第{need}周期证书哈希不一致：证书被事后修改'
    registry = load_registry(root)
    if registry is None or len(registry['cycles']) < need:
        return f'活账登记册缺少第{need}周期记录'
    if registry['cycles'][need - 1].get('entry_hash') is None:
        return f'活账登记册第{need}周期记录损坏'
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description='v8.9.2 活账自更新（登记册/周期复盘/升降级）')
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('init'); p.add_argument('--root', required=True)
    p = sub.add_parser('cycle'); p.add_argument('--root', required=True)
    p.add_argument('--observations', required=True); p.add_argument('--filing', required=True)
    p = sub.add_parser('fulfill'); p.add_argument('--root', required=True)
    p.add_argument('--obs', required=True); p.add_argument('--ledger', required=True)
    p = sub.add_parser('status'); p.add_argument('--root', required=True)
    p = sub.add_parser('audit'); p.add_argument('--root', required=True)
    args = parser.parse_args()
    root = Path(args.root).expanduser().resolve()
    try:
        if args.command == 'init':
            init_livebook(root)
            print('LIVEBOOK_INIT｜活账登记册已建立（ledger/livebook/）')
        elif args.command == 'cycle':
            report = file_cycle(root, Path(args.observations), Path(args.filing))
            print(f'LIVEBOOK_CYCLE｜第{report["cycle"]}周期（第{report["chapters"][0]}–{report["chapters"][1]}章）'
                  f'复盘入册｜新增观察={report["observations_added"]}条｜改稿修订={report["revisions"]}章')
            for key, value in report['recheck'].items():
                print(f'LIVEBOOK_RECHECK｜{key}｜{value}')
            for t in report['transitions']:
                if t['from'] != t['to']:
                    print(f'LIVEBOOK_LEVEL｜{t["name"]}｜{t["from"]}→{t["to"]}｜{t["reason"]}')
            print(f'LIVEBOOK_CERT｜cycle={report["cycle"]}｜cert_hash={report["cert_hash"]}')
        elif args.command == 'fulfill':
            obs = fulfill(root, args.obs, args.ledger)
            print(f'LIVEBOOK_FULFILL｜{obs["id"]}｜立账裁决已兑现→{args.ledger}')
        elif args.command == 'status':
            registry = load_registry(root)
            if registry is None:
                print('LIVEBOOK_STATUS｜未启用')
                return 0
            levels = load_levels(root)
            pending = [o for o in registry['observations'] if o['status'] == 'pending']
            print(f'LIVEBOOK_STATUS｜已完成周期={len(registry["cycles"])}｜观察总数={len(registry["observations"])}'
                  f'｜待裁={len(pending)}｜待兑现立账={len(pending_builds(registry))}')
            for key in LEDGER_KEYS:
                entry = levels.get(key, {})
                print(f'LIVEBOOK_LEVEL｜{LEDGER_NAMES[key]}｜{entry.get("level", "block")}')
        elif args.command == 'audit':
            registry = load_registry(root)
            if registry is None:
                print('LIVEBOOK_AUDIT｜未启用')
                return 0
            builds = pending_builds(registry)
            stale = [b for b in builds if b['age_cycles'] >= 2]
            for b in builds:
                print(f'LIVEBOOK_PENDING_BUILD｜{b["id"]}｜{b["label"]}→{b["target_ledger"]}｜已欠{b["age_cycles"]}个周期')
            if stale:
                print(f'LIVEBOOK_AUDIT｜FAIL｜{len(stale)}条立账裁决欠账超过2个周期')
                return 1
            print(f'LIVEBOOK_AUDIT｜PASS｜待兑现立账={len(builds)}条（均在期限内）')
    except LivebookError as exc:
        print(f'LIVEBOOK_ERROR｜{exc}')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
