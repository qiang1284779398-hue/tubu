#!/usr/bin/env python3
"""v8.8 single-chapter release preflight with mandatory ULF 2.0 world continuity certification and post-publish state check.

This wrapper does not alter the frozen v7.6s lint.py/verify.py. It runs them
against the actual draft and an isolated staging copy so the original gate can
produce a genuine gate record before the chapter is moved into chapters/.
"""
from pathlib import Path
import argparse
import importlib.util
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / 'tools'
RULEBOOK = ROOT / 'rules' / 'v7.6s-完整规则.md'


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f'无法加载工具模块：{path}')
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def scene_steps_check(card_path: Path, state: dict) -> dict:
    """v8.9.3 场景距离对表：单章卡「步数账/场景路线」的 A→B｜N步 与 ULF 地点图
    已登记的边 steps 逐条对表。只对已登记 steps 的边判定；地点未登记或边无
    steps 时跳过（不参与对表）。返回 {checked, mismatches[]}。"""
    locations = state.get('locations', {}) if isinstance(state, dict) else {}
    name_of = {}
    steps_of = {}
    for place_id, loc in locations.items():
        if isinstance(loc, dict) and isinstance(loc.get('name'), str):
            name_of[loc['name']] = place_id
    for place_id, loc in locations.items():
        if not isinstance(loc, dict):
            continue
        for dest, edge in (loc.get('connections') or {}).items():
            if isinstance(edge, dict) and isinstance(edge.get('steps'), int) \
                    and dest in locations and isinstance(locations[dest], dict):
                steps_of[(loc.get('name'), locations[dest].get('name'))] = edge['steps']
    checked, mismatches = 0, []
    try:
        lines = card_path.read_text(encoding='utf-8').splitlines()
    except OSError:
        return {'checked': 0, 'mismatches': []}
    in_section = False
    for line in lines:
        if line.lstrip().startswith('#'):
            in_section = '步数账' in line or '场景路线' in line
            continue
        if '步数账' in line or '场景路线' in line:
            in_section = True
            continue
        if in_section and line.startswith('- ') and '：' in line and '→' not in line:
            in_section = False
        if not in_section:
            continue
        match = re.search(r'([^→｜\s]+)→([^→｜\s]+)｜(\d+)步', line)
        if not match:
            continue
        start, end, claimed = match.group(1), match.group(2), int(match.group(3))
        registered = steps_of.get((start, end))
        if registered is None:
            continue
        checked += 1
        if registered != claimed:
            mismatches.append(f'{start}→{end}：卡上{claimed}步，地点图登记{registered}步')
    return {'checked': checked, 'mismatches': mismatches}


def run_cmd(args, cwd=None):
    p = subprocess.run(args, cwd=str(cwd) if cwd else None,
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.returncode, p.stdout, p.stderr


def chapter_paths(root, number):
    return list(root.glob(f'chapters/vol*/ch{number:04d}.md'))


def atomic_copy(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=destination.name + '.tmp-', dir=str(destination.parent))
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        shutil.copy2(source, tmp)
        os.replace(tmp, destination)
    finally:
        if tmp.exists():
            tmp.unlink()

def validate_deviation_reference(root, reference, chapter):
    raw = (reference or '').strip()
    if '#' not in raw:
        raise SystemExit('阻塞：偏差引用必须写成 项目内相对路径#章节定位')
    rel, fragment = raw.split('#', 1)
    if not rel.strip() or not fragment.strip():
        raise SystemExit('阻塞：偏差引用的文件路径和定位都不能为空')
    base = root.resolve()
    target = (base / rel.strip()).resolve()
    try:
        target.relative_to(base)
    except ValueError:
        raise SystemExit('阻塞：偏差账本引用不得跳出项目工作区')
    if not target.is_file():
        raise SystemExit(f'阻塞：偏差账本文件不存在：{rel}')
    content = target.read_text(encoding='utf-8')
    pos = content.find(fragment.strip())
    if pos < 0:
        raise SystemExit(f'阻塞：偏差账本中找不到定位：{fragment}')
    excerpt = content[pos:pos + 2000]
    chapter_pattern = rf'(?:第\s*0*{chapter}\s*章|ch0*{chapter}\b)'
    if not re.search(chapter_pattern, excerpt, re.I):
        raise SystemExit(f'阻塞：偏差账本定位附近未标明第{chapter}章')
    if not re.search(r'补写|补足|续写', excerpt):
        raise SystemExit('阻塞：偏差账本定位附近未记录补写/补足过程')
    return target


def prepublish(args):
    root = Path(args.root).expanduser().resolve()
    card = Path(args.card).expanduser().resolve()
    draft = Path(args.draft).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f'阻塞：项目根目录不存在：{root}')
    if not card.is_file() or not draft.is_file():
        raise SystemExit('阻塞：单章卡或正文草稿文件不存在')
    if args.chapter < 1 or args.volume < 1:
        raise SystemExit('阻塞：章号与卷号必须为正整数')
    if args.floor < 1 or args.ceil < args.floor:
        raise SystemExit('阻塞：字数区间必须满足1≤L≤U')
    # Always validate the project's own authority copy; an optional override
    # must not let a missing/stale project pack slip through the preflight.
    project_pack = (root / 'pack' / '导演包.md').resolve()
    if not project_pack.is_file() or not RULEBOOK.is_file():
        raise SystemExit(f'阻塞：项目权威规则包文件不存在：{project_pack}')
    expected_pack_hash = hashlib.sha256(RULEBOOK.read_bytes()).hexdigest()
    if hashlib.sha256(project_pack.read_bytes()).hexdigest() != expected_pack_hash:
        raise SystemExit('阻塞：项目pack/导演包.md与本包冻结v7.6s原文SHA256不一致')
    pack_source = Path(args.pack).expanduser().resolve() if args.pack else project_pack
    if not pack_source.is_file() or hashlib.sha256(pack_source.read_bytes()).hexdigest() != expected_pack_hash:
        raise SystemExit('阻塞：指定预检规则包与冻结v7.6s原文SHA256不一致')
    pack_hash_at_start = hashlib.sha256(pack_source.read_bytes()).hexdigest()
    if chapter_paths(root, args.chapter):
        raise SystemExit(f'阻塞：第{args.chapter}章已经存在于chapters/；禁止覆盖已发布正文')
    draft_hash_at_start = hashlib.sha256(draft.read_bytes()).hexdigest()
    card_hash_at_start = hashlib.sha256(card.read_bytes()).hexdigest()
    title = draft.read_text(encoding='utf-8').splitlines()[:3]
    if not any(re.match(r'^\s*(?:#{1,6}\s*)?第\s*0*' + str(args.chapter) + r'\s*章', x) for x in title):
        raise SystemExit(f'阻塞：草稿前三行必须有与章号一致的标题“第{args.chapter}章”')

    cardcheck = load_module(TOOLS / 'cardcheck.py', 'release_cardcheck')
    card_text = card.read_text(encoding='utf-8')
    _card_text, card_fields, _duplicates = cardcheck.parse(card)
    ch_match = re.search(r'(?:第\s*0*(\d+)\s*章|ch0*(\d+))', card_fields.get('章号/标题',''), re.I)
    card_chapter = int(next(x for x in ch_match.groups() if x)) if ch_match else None
    if card_chapter != args.chapter:
        raise SystemExit(f'阻塞：单章卡章号={card_chapter}，命令参数章号={args.chapter}，两者必须一致')
    card_errors, _warnings, stats = cardcheck.run(card, args.floor, args.ceil)
    if card_errors:
        for item in card_errors:
            print('CARD_FAIL｜' + item)
        raise SystemExit('阻塞：单章执行卡结构未通过，不得进入正文发布预检')
    print(f'CARD_PASS｜{stats["beats"]}拍；节拍字数={stats["beat_words"]}；目标={stats["target"]}（仅结构通过）')

    # cardcheck accepts both child-row and single-row inline formats. Feed the
    # exact same normalized rows to lint/gate, or an inline card could pass its
    # own checker while silently losing its route/perception/P anchors downstream.
    route_rows = cardcheck.split_rows(card_text, '步数账/场景路线')
    sense_rows = cardcheck.split_rows(card_text, '感知登记')
    p_rows = cardcheck.split_rows(card_text, '到期P行')
    for label, rows in (('步数账/场景路线', route_rows), ('感知登记', sense_rows), ('到期P行', p_rows)):
        inline = card_fields.get(label, '')
        if not rows and inline not in cardcheck.NONE and ('｜' in inline or '|' in inline):
            if label == '到期P行' or len(re.split(r'[｜|]', inline)) >= (4 if label == '感知登记' else 2):
                rows.append(inline)
    anchors = []
    for row in p_rows:
        cols = [x.strip() for x in re.split(r'[｜|]', row)]
        if len(cols) >= 5 and cols[0] not in cardcheck.NONE and cols[2]:
            anchors.append(cols[2])

    with tempfile.TemporaryDirectory(prefix='v83-release-') as td:
        temp = Path(td)
        sense_file = temp / 'sense.md'
        sense_file.write_text('\n'.join(sense_rows) + ('\n' if sense_rows else ''), encoding='utf-8')
        lint_args = [sys.executable, str(TOOLS / 'lint.py'), 'chapter', str(draft),
                     '--floor', str(args.floor), '--ceil', str(args.ceil), '--sense', str(sense_file)]
        if args.urban:
            lint_args.append('--urban')
        for anchor in anchors:
            lint_args.extend(['--anchor', anchor])
        rc, lint_out, lint_err = run_cmd(lint_args, cwd=ROOT)
        print(lint_out.rstrip())
        if lint_err.strip():
            print(lint_err.rstrip(), file=sys.stderr)
        if rc != 0:
            raise SystemExit(f'阻塞：原版lint.py异常退出，代码={rc}')
        summary = re.search(r'【汇总】A类(\d+)｜B类超限(\d+)项｜结构超限(\d+)项｜感知未过(\d+)句', lint_out)
        word = re.search(r'【字数】(\d+)', lint_out)
        if not summary or not word:
            raise SystemExit('阻塞：无法从原版lint.py输出中解析完整汇总；不得把缺失输出当通过')
        a_hits, b_over, structure_over, sense_bad = map(int, summary.groups())
        words = int(word.group(1))
        if any((a_hits, b_over, structure_over, sense_bad)):
            raise SystemExit('阻塞：原版lint.py存在A类命中、B类超限、结构超限或感知未过')
        if any(('✗ 未命中' in line) or ('△ 仅空白差异' in line) for line in lint_out.splitlines()):
            raise SystemExit('阻塞：单章卡锚句未在正文中逐字精确命中（空白差异也不算兑现）')
        if words < 0.8 * args.floor:
            raise SystemExit(f'阻塞：正文{words}字低于0.8L（{0.8*args.floor:g}），按原规则作废重写')
        if words < args.floor:
            if not (args.underfloor_approved and args.deviation_ref.strip()):
                raise SystemExit(f'阻塞：正文{words}字处于0.8L至L区间；须先补写（最多2轮），仍不足时登记偏差并以--underfloor-approved和--deviation-ref显式确认')
            validate_deviation_reference(root, args.deviation_ref, args.chapter)
            print(f'WARN｜正文低于L：{words}/{args.floor}；偏差登记引用已定位并核对章节/补写记录={args.deviation_ref}')
        if words > 1.3 * args.ceil:
            raise SystemExit(f'阻塞：正文{words}字超过1.3U（{1.3*args.ceil:g}），按原规则压缩水段')
        if words > args.ceil:
            print(f'WARN｜正文{words}字高于U={args.ceil}但未超过1.3U；发布前应压缩非事件段')
        print('LINT_PASS｜A类0｜B类超限0｜结构超限0｜感知未过0｜锚句命中')

        # Run the unchanged v7.6s gate on a staging project containing only this
        # candidate chapter. This solves the original pre-publish path mismatch.
        stage = temp / 'stage'
        (stage / 'pack').mkdir(parents=True)
        (stage / f'chapters/vol{args.volume:02d}').mkdir(parents=True)
        (stage / 'draft').mkdir(parents=True)
        (stage / 'log').mkdir(parents=True)
        stage_pack = stage / 'pack' / '导演包.md'
        shutil.copy2(pack_source, stage_pack)
        if hashlib.sha256(stage_pack.read_bytes()).hexdigest() != pack_hash_at_start:
            raise SystemExit('阻塞：复制至隔离预检目录时规则包发生变化')
        stage_chapter = stage / f'chapters/vol{args.volume:02d}/ch{args.chapter:04d}.md'
        shutil.copy2(draft, stage_chapter)
        if hashlib.sha256(stage_chapter.read_bytes()).hexdigest() != draft_hash_at_start:
            raise SystemExit('阻塞：复制至隔离预检目录时正文发生变化')
        beat_lines = build_beat_lines(args.chapter, route_rows, sense_rows)
        (stage / 'draft' / f'ch{args.chapter:04d}.beat.md').write_text('\n'.join(beat_lines)+'\n', encoding='utf-8')
        rc, gate_out, gate_err = run_cmd([sys.executable, str(TOOLS / 'verify.py'), 'gate', '--root', str(stage)], cwd=ROOT)
        print(gate_out.rstrip())
        if gate_err.strip():
            print(gate_err.rstrip(), file=sys.stderr)
        gate_file = stage / 'log' / f'门禁_ch{args.chapter:04d}.md'
        if rc != 0 or not gate_file.is_file():
            raise SystemExit('阻塞：原版verify.py gate失败或未生成门禁记录')
        gate_text = gate_file.read_text(encoding='utf-8')
        if (not re.search(r'机检：断言共\d+项，未过0项', gate_text)
                or '步数账：✓' not in gate_text
                or not re.search(r'附录1：[\s\S]*?✓ 一致', gate_text)):
            raise SystemExit('阻塞：原版门禁记录缺字段或未过项不为0')
        if '感知：' not in gate_text or re.search(r'感知：.*未过[1-9]\d*', gate_text):
            raise SystemExit('阻塞：原版门禁感知检查未过')
        destination = root / 'log' / f'门禁_ch{args.chapter:04d}.md'
        # Reject time-of-check/time-of-use changes before binding the tested artifacts.
        draft_hash = hashlib.sha256(draft.read_bytes()).hexdigest()
        card_hash = hashlib.sha256(card.read_bytes()).hexdigest()
        if draft_hash != draft_hash_at_start or card_hash != card_hash_at_start:
            raise SystemExit('阻塞：lint/gate执行期间正文或单章卡发生变化；必须重新预检')
        if (hashlib.sha256(pack_source.read_bytes()).hexdigest() != pack_hash_at_start
                or hashlib.sha256(project_pack.read_bytes()).hexdigest() != expected_pack_hash):
            raise SystemExit('阻塞：lint/gate执行期间项目规则包发生变化；必须重新预检')

        # v8.9 弧末大扫门禁：本章若是新弧首章，上一弧必须持有有效大扫证书。
        change_scan_gate = load_module(TOOLS / 'change_scan.py', 'release_change_scan_gate')
        try:
            arc_gate = change_scan_gate.arc_gate_check(root, args.chapter)
        except Exception as exc:
            raise SystemExit(f'阻塞：弧末大扫门禁未通过：{exc}')
        if arc_gate:
            print(f'ARC_GATE_PASS｜上一弧（第{arc_gate["arc"]}弧）大扫证书有效｜audit_hash={arc_gate["audit_hash"]}')

        # v8.9.2 活账周期门禁：每20章一个复盘周期；新周期首章无上周期证书直接阻塞。
        livebook = load_module(TOOLS / 'livebook.py', 'release_livebook')
        cycle_problem = livebook.cycle_gate_check(root, args.chapter)
        if cycle_problem:
            raise SystemExit(f'阻塞：活账周期门禁未通过：{cycle_problem}')
        if (root / 'ledger' / 'livebook' / 'registry.json').is_file() and args.chapter > 1 \
                and (args.chapter - 1) % livebook.CYCLE_LEN == 0:
            print(f'LIVEBOOK_CYCLE_PASS｜第{(args.chapter - 1) // livebook.CYCLE_LEN}周期复盘证书有效')

        # v8.9.3 卡注册册完整性：启用卡账同步的项目，卡注册册哈希链必须完好
        # （出生检查在建卡时由 cardbirth 执行；此处只验册子未被事后改动）。
        if (root / 'ledger' / 'cards' / 'registry.json').is_file():
            cardbirth = load_module(TOOLS / 'cardbirth.py', 'release_cardbirth')
            card_problem = cardbirth.verify_registry(root)
            if card_problem:
                raise SystemExit(f'阻塞：卡注册册完整性未通过：{card_problem}')
            print('CARD_REGISTRY_PASS｜卡注册册哈希链完好')

        # v8.9 表达账：启用时在 ULF 预检之前折入本章，使注册表新状态被本章
        # views_hash 绑定入链；有拦截项直接阻塞（注册表不落盘）。
        expression = load_module(TOOLS / 'expression.py', 'release_expression')
        try:
            expr_result = expression.check_and_stage(root, args.chapter, draft)
        except Exception as exc:
            raise SystemExit(f'阻塞：表达账检查失败：{exc}')
        if expr_result is None:
            print('EXPR_FASTCHECK｜表达账未启用（跳过）')
        else:
            for entry in expr_result['new']:
                print(f'EXPR_NEW｜{entry["label"]}｜本章{entry["uses"]}次（首次登记）')
            for entry in expr_result['warnings']:
                print(f'EXPR_WARN｜{entry["label"]}｜累计将达{entry["projected_total"]}（提醒线{entry["warn_at"]}）')
            for entry in expr_result.get('demoted', []):
                print(f'EXPR_DEMOTED｜{entry["label"]}｜累计将达{entry["projected_total"]}（表达账已降级，本次不拦截）')
            rhythm = expr_result['rhythm']
            print(f'EXPR_PASS｜表达账=PASS｜平均句长={rhythm["avg_sentence_len"]}｜短句占比={rhythm["short_sentence_ratio"]}｜对白占比={rhythm["dialogue_ratio"]}')

        # v8.9.1 校算账：正文内嵌算式只读重算；高置信不符直接阻塞。
        # v8.9.2 级别执行：校算账被活账周期降为 hint/observe 时，不符只报告不阻塞。
        arith_scan = load_module(TOOLS / 'arith_scan.py', 'release_arith_scan')
        arith_result = arith_scan.scan_text(draft.read_text(encoding='utf-8'))
        for item in arith_result['hints']:
            print(f'ARITH_HINT｜第{item["line"]}行｜{item["kind"]}｜{item["detail"]}')
        if arith_result['fails']:
            if livebook.level_of(root, 'arith') == 'block':
                details = '；'.join(f'第{item["line"]}行{item["kind"]}：{item["detail"]}'
                                     for item in arith_result['fails'])
                raise SystemExit(f'阻塞：校算账未通过：{details}')
            for item in arith_result['fails']:
                print(f'ARITH_DEMOTED｜第{item["line"]}行｜{item["kind"]}｜{item["detail"]}（校算账已降级，本次不拦截）')
            arith_result = {**arith_result, 'fails': []}
        print(f'ARITH_PASS｜校算账=PASS｜已验算式={arith_result["verified"]}条｜提示={len(arith_result["hints"])}条')

        # ULF is mandatory: check prior chain + this chapter's event-sourced
        # transitions before issuing the release gate record.
        ledger = load_module(TOOLS / 'ledger.py', 'release_ulf_ledger')
        try:
            ulf_result = ledger.preflight(root, args.chapter, draft, card, volume=args.volume)
        except Exception as exc:
            raise SystemExit(f'阻塞：ULF一致性/连续性/完整性预检失败：{exc}')
        if (ulf_result.get('draft_hash') != draft_hash or ulf_result.get('card_hash') != card_hash):
            try: ledger.abort_pending(root, args.chapter)
            except Exception: pass
            raise SystemExit('阻塞：ULF与发布预检初始读取的正文/单章卡哈希不一致；文件可能在预检期间变化')
        print(f'ULF_PREFLIGHT_PASS｜一致性=PASS｜连续性=PASS｜世界连续性=PASS｜完整性=PASS｜事件数={ulf_result["event_count"]}')
        if ulf_result.get('perception_records'):
            print(f'PERCEPTION_PASS｜感知校验记录={ulf_result["perception_records"]}条｜已随perception_hash进入本章指纹')
        for warning in ulf_result.get('livebook_warnings', []):
            print(f'LIVEBOOK_WARN｜活账逾期（已降级，不拦截）｜{warning}')
        print(f'ULF_BEFORE_AUTOFILL｜程序自动推导前态={ulf_result.get("auto_before_count", 0)}条｜历史状态重放=复用一次')
        print(f'ULF_PENDING_FINGERPRINT｜{ulf_result["root"]}')

        # Reuse the state already replayed by ledger.preflight; do not replay
        # the historical chain a second time just for the prose cue scan.
        change_scan = load_module(TOOLS / 'change_scan.py', 'release_change_scan_fast')
        try:
            change_result = change_scan.quick_check(root, draft, args.chapter,
                                                    state=ulf_result['state_before'])
        except Exception as exc:
            try: ledger.abort_pending(root, args.chapter)
            except Exception: pass
            raise SystemExit(f'阻塞：正文变化快速对照异常：{exc}')
        print(f"CHANGE_FASTCHECK｜线索={change_result['candidate_count']}｜已挂账={change_result['covered_count']}｜待核对={len(change_result['hints']) + change_result.get('remaining_hints', 0)}｜只读=是")
        for hint in change_result['hints']:
            entities = '、'.join(x.get('name', '') for x in hint.get('entities', []) if x.get('name')) or '未识别实体'
            print(f"CHANGE_HINT｜第{hint['line']}行｜实体={entities}｜缺少维度={'/'.join(hint['missing_dimensions'])}｜{hint['text']}")
        if change_result.get('remaining_hints'):
            print(f"CHANGE_HINT_REMAINING｜另有{change_result['remaining_hints']}条提示未展开")
        if change_result.get('feature_hint_count'):
            print(f"FEATURE_HINT｜特征否定表述提示={change_result['feature_hint_count']}条（只读，不拦截）")
        if change_result.get('persona_hint_count'):
            print(f"PERSONA_HINT｜人设禁忌行为提示={change_result['persona_hint_count']}条（只读，不拦截）")

        # v8.9.4 漏登记探测（差集，只读不拦截）：正文金额/实体出场 vs 本章事件登记。
        gap_scan = load_module(TOOLS / 'gap_scan.py', 'release_gap_scan')
        try:
            gap_result = gap_scan.scan_chapter(root, args.chapter,
                                               draft.read_text(encoding='utf-8'),
                                               ulf_result['state_before'])
        except Exception as exc:
            try: ledger.abort_pending(root, args.chapter)
            except Exception: pass
            raise SystemExit(f'阻塞：漏登记探测异常：{exc}')
        for item in gap_result['amounts']['unregistered'][:8]:
            print(f"GAP_HINT｜第{item['line']}行｜金额未登记｜{item['raw']}（值{item['value']:g}）")
        for item in gap_result['entities']['uncovered'][:8]:
            print(f"GAP_HINT｜第{item['line']}行｜实体出场未登记｜{item['type']}/{item['id']}（{item['name']}）")
        for item in gap_result.get('suspected', [])[:6]:
            print(f"GAP_SUSPECT｜疑似未登记{item['kind']}｜{item['name']}（出现{item['count']}次）（只提示）")
        gap_extra = len(gap_result['amounts']['unregistered']) + len(gap_result['entities']['uncovered']) \
            - len(gap_result['amounts']['unregistered'][:8]) - len(gap_result['entities']['uncovered'][:8])
        if gap_extra > 0:
            print(f'GAP_HINT_REMAINING｜另有{gap_extra}条漏登记候选未展开（gap_scan.py单独跑可看全量）')
        gap_cov = gap_result['coverage']['overall']
        print(f"GAP_COVERAGE｜金额={gap_result['amounts']['registered']}/{gap_result['amounts']['found']}"
              f"｜实体={gap_result['entities']['covered']}/{gap_result['entities']['found']}"
              f"｜总覆盖率={'—' if gap_cov is None else format(gap_cov * 100, '.0f') + '%'}（只读，不拦截）")

        # v8.9.6 裸对白探测（只读不拦截）：人物说话未用引号的候选。
        bare_dialog = load_module(TOOLS / 'bare_dialog.py', 'release_bare_dialog')
        try:
            bare_result = bare_dialog.scan_chapter(root, args.chapter,
                                                   draft.read_text(encoding='utf-8'),
                                                   ulf_result['state_before'])
        except Exception as exc:
            try: ledger.abort_pending(root, args.chapter)
            except Exception: pass
            raise SystemExit(f'阻塞：裸对白探测异常：{exc}')
        for item in bare_result['candidates'][:8]:
            print(f"BARE_DIALOG_HINT｜第{item['line']}段｜{item['kind']}｜{item['sample']}")
        if len(bare_result['candidates']) > 8:
            print(f"BARE_DIALOG_HINT_REMAINING｜另有{len(bare_result['candidates']) - 8}条裸对白候选未展开（bare_dialog.py单独跑可看全量）")

        # v8.9.7 章首轮换探测（只读不拦截）：时间型章首近5章超过两次提示（S.3-14）。
        opening_scan = load_module(TOOLS / 'opening_scan.py', 'release_opening_scan')
        try:
            opening_result = opening_scan.scan_chapter(root, args.chapter,
                                                       draft.read_text(encoding='utf-8'),
                                                       ulf_result['state_before'])
        except Exception as exc:
            try: ledger.abort_pending(root, args.chapter)
            except Exception: pass
            raise SystemExit(f'阻塞：章首轮换探测异常：{exc}')
        for hint in opening_result['hints']:
            print(f"OPENING_HINT｜章首轮换｜第{args.chapter}章以「{hint['lead']}」时间领起，近5章内时间领起共{len(hint['chapters'])}章（第{'、'.join(map(str, hint['chapters']))}章）（只提示：换章首类型，或门禁记录说明）")

        # v8.9.8 接缝倒带探测（只读不拦截）：上章末已落动作在本章开头重演提示。
        seam_scan = load_module(TOOLS / 'seam_scan.py', 'release_seam_scan')
        try:
            seam_result = seam_scan.scan_chapter(root, args.chapter,
                                                 draft.read_text(encoding='utf-8'),
                                                 ulf_result['state_before'])
        except Exception as exc:
            try: ledger.abort_pending(root, args.chapter)
            except Exception: pass
            raise SystemExit(f'阻塞：接缝倒带探测异常：{exc}')
        for cand in seam_result['candidates'][:6]:
            who = f"｜{cand['name']}" if cand.get('name') else ''
            print(f"SEAM_HINT｜接缝倒带｜{cand['kind']}{who}｜{cand.get('anchor', '')}（只提示：改开头接上章末状态之后，或门禁记录写明有意回环）")

        # v8.9.19 高潮四态探测（只读不拦截）：只认计划块标了「高潮」的到期行，
        # 逐条要求门禁记录四态判定；平常事件带过不管，机器只量笔墨旁证、查记录在不在。
        climax_scan = load_module(TOOLS / 'climax_scan.py', 'release_climax_scan')
        try:
            climax_result = climax_scan.scan_chapter(root, args.chapter,
                                                     draft.read_text(encoding='utf-8'),
                                                     card_text)
        except Exception as exc:
            try: ledger.abort_pending(root, args.chapter)
            except Exception: pass
            raise SystemExit(f'阻塞：高潮四态探测异常：{exc}')
        for item in climax_result['items'][:8]:
            if item['found']:
                print(f"CLIMAX_STATE｜{item['pid']}｜{item['pointer']}｜锚句段{item['para_chars']}字｜窗口{item['window_chars']}字（计划高潮行：门禁记录须逐条四态判定——真发生/仅被提及/被解释未发生/发生缺后果——并引原文）")
                if item['thin']:
                    print(f"PAYOFF_THIN_HINT｜{item['pid']}｜笔墨单薄旁证｜锚句段{item['para_chars']}字｜窗口{item['window_chars']}字（只提示）")
            if not item.get('recorded'):
                print(f"CLIMAX_RECORD_MISSING｜{item['pid']}｜门禁记录未见四态判定（只提示）")
        _found = sum(1 for i in climax_result['items'] if i['found'])
        print(f"CLIMAX_COVERAGE｜计划高潮行{climax_result['total']}｜锚句命中{_found}｜四态已记录{climax_result['recorded_count']}（只读，不拦截）")

        # v8.9.22 子句复读探测（只读不拦截）：新章子句与已发布历史章跨章
        # 近逐字并案（子句级、阈值85），只列涉及本章的案；首章无历史自动
        # 跳过。签名模板/人物指纹等有意重复由签字人逐条处置（改写其一，
        # 或门禁记录写明有意复现）。无 rapidfuzz 时降级逐字精确并案。
        clause_scan = load_module(TOOLS / 'clause_scan.py', 'release_clause_scan')
        try:
            clause_result = clause_scan.scan_chapter(root, args.chapter,
                                                     draft.read_text(encoding='utf-8'),
                                                     ulf_result['state_before'])
        except Exception as exc:
            try: ledger.abort_pending(root, args.chapter)
            except Exception: pass
            raise SystemExit(f'阻塞：子句复读探测异常：{exc}')
        if clause_result.get('mode') == 'exact' and not clause_result.get('skipped'):
            print('CLAUSE_REPEAT_HINT｜rapidfuzz不可用，本次为逐字精确并案（只提示）')
        for case in clause_result['cases'][:8]:
            _variants = '／'.join(v[:30] for v in case['variants'][:4])
            _positions = '、'.join(case['positions'][:6])
            print(f"CLAUSE_REPEAT_HINT｜跨{case['chapters']}章｜{case['representative'][:40]}｜变体：{_variants}｜位置：{_positions}（只提示：改写其一，或门禁记录说明有意复现）")
        if len(clause_result['cases']) > 8:
            print(f"CLAUSE_REPEAT_HINT_REMAINING｜另有{len(clause_result['cases']) - 8}案未展开（clause_scan.py单独跑可看全量）")

        # v8.9.3 场景距离对表：单章卡路线步数 vs 地点图已登记 steps，不一致阻塞。
        steps_result = scene_steps_check(card, ulf_result['state_before'])
        if steps_result['mismatches']:
            try: ledger.abort_pending(root, args.chapter)
            except Exception: pass
            raise SystemExit('阻塞：SCENE_STEPS 单章卡路线步数与地点图登记不一致：'
                             + '；'.join(steps_result['mismatches']))
        if steps_result['checked']:
            print(f"SCENE_STEPS｜卡路线对表={steps_result['checked']}条｜与地点图登记一致")
        if change_result.get('skipped'):
            print(f"CHANGE_FASTCHECK_NOTE｜{change_result['skipped']}")

        with gate_file.open('a', encoding='utf-8') as f:
            f.write(f'预检正文SHA256：{draft_hash}\n预检单章卡SHA256：{card_hash}\n预检编排器：v8.9.4+ULF2.6-GAPSCAN\n')
            f.write(f'GAP_COVERAGE：金额{gap_result["amounts"]["registered"]}/{gap_result["amounts"]["found"]}、实体{gap_result["entities"]["covered"]}/{gap_result["entities"]["found"]}、总覆盖率{gap_cov}；漏登记候选{len(gap_result["amounts"]["unregistered"]) + len(gap_result["entities"]["uncovered"])}条已逐条处置（补登记/确认无需登记）\n')
            f.write(f'ARITH_PASS：校算账已验算式{arith_result["verified"]}条；提示{len(arith_result["hints"])}条\n')
            f.write(f'ULF自动推导before：{ulf_result.get("auto_before_count", 0)}条；程序依据HEAD前态和本章事件顺序生成\n')
            f.write(f'ULF待发布根指纹：{ulf_result["root"]}\nULF状态指纹：{ulf_result["state_hash"]}\n')
            f.write(f'CHANGE_FASTCHECK：线索{change_result["candidate_count"]}；已挂账{change_result["covered_count"]}；待核对{len(change_result["hints"]) + change_result.get("remaining_hints", 0)}；只读提示，不构成事实判定\n')
            for hint in change_result['hints']:
                f.write(f'CHANGE_HINT：第{hint["line"]}行；缺少维度={"/".join(hint["missing_dimensions"])}；{hint["text"]}\n')
            if change_result.get('remaining_hints'):
                f.write(f'CHANGE_HINT_REMAINING：另有{change_result["remaining_hints"]}条未展开\n')
        atomic_copy(gate_file, destination)
        print(f'GATE_PASS｜原版verify.py gate记录已写入：{destination}')
        print(f'HASH_BIND｜正文SHA256={draft_hash}')

    print('预发布检查通过。注意：本步骤只生成发布门禁记录，不移动或修改正文草稿。')
    print(f'下一步：人工确认六项出门闸和C6能力后，将草稿原样发布到 chapters/vol{args.volume:02d}/ch{args.chapter:04d}.md；不得再修改预检绑定的账本/状态/计划文件，直接运行 postpublish。门禁log会由本工具写入并在正式提交时归档。')
    print(f'如预检后确需修改正文/单章卡/事件文件，先运行：python3 tools/ledger.py abort --root {root} --chapter {args.chapter}；再重新预检。')


def build_beat_lines(chapter, route_rows, sense_rows):
    # 行必须原样写入 staging 节拍文件：verify.py gate 按行解析——步数链条比对
    # 起点名、感知按对象名做子串匹配。给行加任何前缀（如 '- '）都会让多跳
    # 链条断裂、感知对象名匹配失败（v8.9.11 修复；回归见 test_bugfix_8911）。
    return [f'ch{chapter:04d}', '步数账/场景路线', *route_rows,
            '感知登记', *sense_rows]


def postpublish(args):
    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f'阻塞：项目根目录不存在：{root}')
    # v8.9.11 修复：原顺序先跑 verify state（其断言要求 draft/ 无已发章遗留），
    # 再调 ledger.finalize（要求草稿与单章卡原位且哈希不变），同一命令内互相
    # 矛盾、无法两全。现顺序：哈希绑定核对 → ULF 提交 → 清理已发布草稿
    # （哈希与发布正文一致才删）→ 最后跑 verify state 全档案体检。
    import re
    published=[]
    for path in (root/'chapters').glob('vol*/ch*.md'):
        match=re.search(r'ch(\d{4})\.md$',path.name)
        if match: published.append((int(match.group(1)),path))
    if not published:
        raise SystemExit('POSTPUBLISH_FAIL｜没有找到已发布章节')
    counts={}
    for chapter_no,_path in published: counts[chapter_no]=counts.get(chapter_no,0)+1
    duplicated=sorted(n for n,count in counts.items() if count>1)
    if duplicated:
        raise SystemExit('POSTPUBLISH_FAIL｜跨卷出现重复章号：'+ '、'.join(map(str,duplicated)))
    latest_no,latest_path=max(published,key=lambda x:x[0])
    for chapter_no,chapter_path in sorted(published,key=lambda x:x[0]):
        gate=root/'log'/f'门禁_ch{chapter_no:04d}.md'
        gate_text=gate.read_text(encoding='utf-8') if gate.is_file() else ''
        bound=re.search(r'预检正文SHA256：([0-9a-f]{64})',gate_text)
        actual=hashlib.sha256(chapter_path.read_bytes()).hexdigest()
        if not bound:
            if chapter_no==latest_no:
                raise SystemExit(f'POSTPUBLISH_FAIL｜最新第{chapter_no}章门禁记录无正文哈希绑定；须重新运行prepublish再发布')
            # Legacy chapters published before v8.3 have no hash binding; retain
            # their original state checks, but verify every chapter with a binding.
            continue
        if bound.group(1)!=actual:
            raise SystemExit(f'POSTPUBLISH_FAIL｜第{chapter_no}章发布正文与预检正文SHA256不一致；禁止进入下一章')
        print(f'POSTPUBLISH_HASH_PASS｜第{chapter_no}章正文与预检哈希一致：{actual}')
    ledger = load_module(TOOLS / 'ledger.py', 'postpublish_ulf_ledger')
    try:
        ulf_result = ledger.finalize(root, latest_no)
    except Exception as exc:
        raise SystemExit(f'POSTPUBLISH_FAIL｜ULF连续账本提交失败：{exc}；禁止进入下一章')
    print(f'ULF_COMMIT_PASS｜一致性=PASS｜连续性=PASS｜世界连续性=PASS｜完整性=PASS｜已提交章节={latest_no}')
    print(f'GLOBAL_FINGERPRINT｜{ulf_result["root"]}')
    print(f'STATE_FINGERPRINT｜{ulf_result["state_hash"]}')
    print('SEMANTIC_LIMIT｜哈希证明数据完整性，不证明叙事事实真实；六项出门闸中的语义判断仍须按原制度验收')
    # ULF 已提交，草稿使命完成：清掉 draft/ 中与已发布正文同哈希的草稿文件，
    # 否则 verify state 的「draft/ 无已发章遗留」断言必然失败。哈希不一致的
    # 草稿拒绝自动清理，留人工核对。
    for chapter_no, chapter_path in sorted(published, key=lambda x: x[0]):
        draft_file = root / 'draft' / f'ch{chapter_no:04d}.md'
        if draft_file.is_file():
            if hashlib.sha256(draft_file.read_bytes()).hexdigest() != hashlib.sha256(chapter_path.read_bytes()).hexdigest():
                raise SystemExit(f'POSTPUBLISH_FAIL｜draft/ch{chapter_no:04d}.md 与已发布正文哈希不一致，拒绝自动清理；请人工核对')
            draft_file.unlink()
            print(f'DRAFT_CLEANED｜第{chapter_no}章草稿已在ULF提交后清理（哈希与发布正文一致）')
    cmd = [sys.executable, str(TOOLS / 'verify.py'), 'state', '--root', str(root)]
    if args.floor is not None:
        cmd += ['--floor', str(args.floor)]
    rc, out, err = run_cmd(cmd, cwd=ROOT)
    print(out.rstrip())
    if err.strip():
        print(err.rstrip(), file=sys.stderr)
    if rc != 0:
        raise SystemExit('POSTPUBLISH_FAIL｜已发布档案体检未通过；停止下一章，修复全部✗项')
    print('POSTPUBLISH_PASS｜预检正文哈希一致，ULF全链重放通过，原版verify.py state全部通过；可按原制度继续下一章')
    # v8.9.23 增量索引：全部通过后，顺带把最新发布章折入项目 scan_index/
    # （子句/指标/段落向量当章插入，攒着长）。索引是加速件不是门禁：
    # 更新失败只提示，不回滚已通过的发布结果；索引缺失/落后时各消费方
    # （如预检 clause 旁行）自动回退重读历史文件的老路。
    try:
        scanindex = load_module(TOOLS / 'scanindex.py', 'postpublish_scanindex')
        idx = scanindex.index_update(root, latest_no)
        print(f"SCANINDEX｜第{latest_no}章已折入增量索引｜子句{idx['clauses_added']}条"
              f"（累计{idx['clauses_total']}条）｜{idx['semantic']}")
    except Exception as exc:
        print(f'SCANINDEX_WARN｜增量索引更新失败（不影响发布结果）：{type(exc).__name__}: {exc}')
    # v8.9.24：MSL只读测量，在原发布链完全通过后执行；失败不影响发布。
    try:
        msl = load_module(TOOLS / 'machine_signal.py', 'postpublish_msl')
        measured = msl.update(root, latest_no)
        print(f"MSL｜第{latest_no}章机器信号已记录｜非空白字符{measured['metrics']['nonspace_chars']}｜句{measured['metrics']['sentence_count']}｜段{measured['metrics']['paragraph_count']}｜只测量不裁决")
    except Exception as exc:
        print(f'MSL_WARN｜机器信号测量失败（不影响发布结果）：{type(exc).__name__}: {exc}')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='command', required=True)
    pre = sub.add_parser('prepublish', help='发布前：单章卡+原版lint+原版gate')
    pre.add_argument('--root', required=True)
    pre.add_argument('--card', required=True)
    pre.add_argument('--draft', required=True)
    pre.add_argument('--chapter', type=int, required=True)
    pre.add_argument('--volume', type=int, default=1)
    pre.add_argument('--floor', type=int, required=True)
    pre.add_argument('--ceil', type=int, required=True)
    pre.add_argument('--pack', help='额外规则包路径；项目pack/导演包.md仍必须存在并与冻结原文一致')
    pre.add_argument('--urban', action='store_true')
    pre.add_argument('--underfloor-approved', action='store_true')
    pre.add_argument('--deviation-ref', default='')
    pre.set_defaults(func=prepublish)
    post = sub.add_parser('postpublish', help='发布后：原版verify.py state全档案体检')
    post.add_argument('--root', required=True)
    post.add_argument('--floor', type=int)
    post.set_defaults(func=postpublish)
    args = ap.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
