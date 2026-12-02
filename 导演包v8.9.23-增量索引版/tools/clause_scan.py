#!/usr/bin/env python3
"""v8.9.22 子句复读探测（只读旁行）：跨章近逐字骨架复读提示。

治的病：同一描写块换几个零件跨章反复出现（领起句没变、清单项换词），
单章看不出来。实测例：《越傻越有钱》巡仓块五章五回。此前两条路都
抓不全：段级语义 pairs 被占比稀释（复读块只占段落一部分，整段相似
度掉到线下）；整句模糊也不行（整句是拼装的，五句巡仓整句相似度仅
39–77）。定版配方：按标点切子句＋rapidfuzz 模糊并案，阈值 85——
《越傻越有钱》5 章 902 子句实测：80 档 52 案（噪音多）、85 档 38 案
（巡仓领起跨 3 章、后门插销跨 3 章、声音放平跨 3 章、烟盒掏出来跨
4 章、赵守拙不说话跨 4 章）、90 档 30 案（巡仓被砍碎）。90 过头，
定版 85。

分工：同义复演（字面全变、意思没变）归 semantic_search 的 pairs；
章内重复子句归原版 lint；本工具只管跨章近逐字骨架复读。

降级：rapidfuzz 走 _extras.import_light（轻库内联通道）；不可用时
自动降级为逐字精确并案并打一行提示，永不抛栈（v8.9.20/21 惯例）。
只提示、永不拦截：签名模板、人物指纹等有意重复由签字人放行。

v8.9.23：预检接口 scan_chapter 的历史侧优先读项目 scan_index/
clauses.jsonl 增量索引（发布后核查通过后由 scanindex 折入，与已发布
正文同源）；索引缺失/落后自动回退重读历史文件，结果一致。

用法：
  python3 tools/clause_scan.py --book <章节目录> [--min 85]
  python3 tools/clause_scan.py --current <新章文件> --history <章节目录> [--min 85]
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
from collections import Counter
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
_lspec = importlib.util.spec_from_file_location('v8922_lint_ref', TOOLS / 'lint.py')
_lint = importlib.util.module_from_spec(_lspec)
sys.modules[_lspec.name] = _lint
_lspec.loader.exec_module(_lint)
TITLE, BREAK = _lint.TITLE, _lint.BREAK

THRESHOLD = 85
MIN_CLAUSE = 5
SPLIT = re.compile(r'[，。：；！？、""“”]')


def _load_fuzz():
    """rapidfuzz 轻库通道；不可用返回 None（调用方降级精确并案）。"""
    try:
        import _extras
        if _extras.import_light('rapidfuzz') is None:
            return None
        from rapidfuzz import fuzz
        return fuzz
    except Exception:
        return None


def body_paragraphs(text: str) -> list[str]:
    """与 bare_dialog/lint 同口径取正文段：去前3行内标题行与场景分隔行。"""
    out = []
    for i, ln in enumerate(text.split('\n')):
        if i < 3 and TITLE.match(ln):
            continue
        if BREAK.match(ln):
            continue
        if ln.strip():
            out.append(ln.strip())
    return out


def extract_clauses(text: str, source: str) -> list[dict]:
    """按标点切子句：[{file, para(段号), text}]，子句最短 MIN_CLAUSE 字。"""
    clauses = []
    for para_no, para in enumerate(body_paragraphs(text), 1):
        for piece in SPLIT.split(para):
            piece = piece.strip()
            if len(piece) >= MIN_CLAUSE:
                clauses.append({'file': source, 'para': para_no, 'text': piece})
    return clauses


def _similar(fuzz, a: str, b: str, threshold: int) -> bool:
    if fuzz is None:
        return a == b
    return fuzz.ratio(a, b) >= threshold


def cluster_cases(clauses: list[dict], fuzz, threshold: int = THRESHOLD,
                  focus_file: str | None = None) -> list[dict]:
    """跨文件并案：union-find；案＝子句来自 ≥2 个不同文件的簇。

    focus_file 给定时只比「至少一侧属该文件」的子句对（单章对历史
    模式：历史内部互比与本章无关，不算，省掉全量两两比的耗时）。
    返回 [{chapters, files, representative, variants, positions, count}]，
    排序：跨章数降序，其次代表子句长度降序。
    """
    n = len(clauses)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    def pair_ok(i, j):
        ci, cj = clauses[i], clauses[j]
        if ci['file'] == cj['file']:
            return
        la, lb = len(ci['text']), len(cj['text'])
        if abs(la - lb) > max(3, 0.3 * max(la, lb)):
            return
        if _similar(fuzz, ci['text'], cj['text'], threshold):
            union(i, j)

    # 候选对按长度滑窗生成：长度预筛带之外的对不可能并案，窗只是
    # 预筛的超集，带内仍逐对走原判定，结果与全量两两比完全一致。
    import bisect

    def hi_bound(short_len):
        return max(short_len + 3, int(short_len / 0.7) + 1)

    if focus_file is not None:
        focus_idx = [i for i in range(n) if clauses[i]['file'] == focus_file]
        other_idx = sorted((i for i in range(n) if clauses[i]['file'] != focus_file),
                           key=lambda i: len(clauses[i]['text']))
        other_lens = [len(clauses[i]['text']) for i in other_idx]
        for i in focus_idx:
            li = len(clauses[i]['text'])
            lo = bisect.bisect_left(other_lens, li - max(3, int(0.3 * li)) - 1)
            hi = bisect.bisect_right(other_lens, hi_bound(li))
            for j in other_idx[lo:hi]:
                pair_ok(i, j)
    else:
        order = sorted(range(n), key=lambda i: len(clauses[i]['text']))
        lens = [len(clauses[i]['text']) for i in order]
        for pos, i in enumerate(order):
            hi = bisect.bisect_right(lens, hi_bound(lens[pos]), pos + 1)
            for j in order[pos + 1:hi]:
                pair_ok(i, j)

    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    cases = []
    for idxs in groups.values():
        files = sorted({clauses[i]['file'] for i in idxs})
        if len(files) < 2:
            continue
        texts = [clauses[i]['text'] for i in idxs]
        counts = Counter(texts)
        representative = sorted(counts.items(), key=lambda kv: (-kv[1], -len(kv[0])))[0][0]
        variants = [t for t, _ in sorted(counts.items(), key=lambda kv: (-kv[1], -len(kv[0])))]
        positions = []
        seen_pos = set()
        for i in idxs:
            pos = f"{clauses[i]['file']}第{clauses[i]['para']}段"
            if pos not in seen_pos:
                seen_pos.add(pos)
                positions.append(pos)
        cases.append({
            'chapters': len(files),
            'files': files,
            'representative': representative,
            'variants': variants,
            'positions': positions,
            'count': len(idxs),
        })
    cases.sort(key=lambda c: (-c['chapters'], -len(c['representative'])))
    return cases


def scan_texts(named_texts: list[tuple[str, str]], threshold: int = THRESHOLD,
               fuzz=None) -> dict:
    """对 [(文件名, 正文)] 做全量跨章并案。fuzz=None 且未定版时自动探测。"""
    if fuzz is None:
        fuzz = _load_fuzz()
    clauses = []
    for name, text in named_texts:
        clauses.extend(extract_clauses(text, name))
    cases = cluster_cases(clauses, fuzz, threshold)
    return {'cases': cases, 'mode': 'fuzz' if fuzz is not None else 'exact',
            'clause_count': len(clauses), 'file_count': len(named_texts)}


def chapter_files(directory) -> list[Path]:
    base = Path(directory)
    if not base.is_dir():
        return []
    return sorted(p for p in base.rglob('ch*.md') if p.is_file())


def scan_book(directory, threshold: int = THRESHOLD) -> dict:
    files = chapter_files(directory)
    named = [(p.name, p.read_text(encoding='utf-8')) for p in files]
    result = scan_texts(named, threshold)
    result['files'] = [p.name for p in files]
    return result


def scan_vs_history(current_name: str, current_text: str,
                    history_texts: list[tuple[str, str]],
                    threshold: int = THRESHOLD) -> dict:
    """单章对历史：只比本章子句与历史子句，保留涉及 current_name 的案。"""
    fuzz = _load_fuzz()
    clauses = extract_clauses(current_text, current_name)
    for name, text in history_texts:
        clauses.extend(extract_clauses(text, name))
    cases = cluster_cases(clauses, fuzz, threshold, focus_file=current_name)
    cases = [c for c in cases if current_name in c['files']]
    return {'cases': cases, 'mode': 'fuzz' if fuzz is not None else 'exact',
            'clause_count': len(clauses),
            'file_count': 1 + len(history_texts)}


def published_chapters(root) -> dict[int, Path]:
    out = {}
    base = Path(root) / 'chapters'
    if base.is_dir():
        for p in base.rglob('ch*.md'):
            m = re.fullmatch(r'ch0*(\d+)\.md', p.name)
            if m:
                out[int(m.group(1))] = p
    return out


def _index_history_clauses(root, chapter, pubs) -> list[dict] | None:
    """v8.9.23 增量索引路径：从项目 scan_index/clauses.jsonl 读历史子句。

    索引覆盖全部已发布历史章（章号小于本章）时返回子句列表（与逐文件
    extract_clauses 的产物同形同序）；索引缺失、损坏或落后（任一历史
    章未入索引）时返回 None，调用方回退重读历史文件的老路。索引里的
    子句来自已发布正文（发布后核查通过后折入），与老路同源同口径，
    结果一致。"""
    f = Path(root) / 'scan_index' / 'clauses.jsonl'
    if not f.is_file():
        return None
    rows = []
    try:
        for line in f.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    except Exception:
        return None
    need = {ch for ch in pubs if ch < chapter}
    if not need:
        return None
    have = set()
    for r in rows:
        try:
            have.add(int(r.get('chapter')))
        except Exception:
            return None
    if not need.issubset(have):
        return None
    return [{'file': r['file'], 'para': r['para'], 'text': r['text']}
            for r in rows if int(r.get('chapter', -1)) in need]


def scan_chapter(root, chapter, text, state_before=None) -> dict:
    """releasecheck 预检接口（与 gap_scan/bare_dialog 同形）。

    历史＝已发布且章号小于本章的正文；无历史（首章）返回空案并标 skipped。
    只保留涉及本章草稿的案（本章以 ch{chapter:04d}.md 名义参与并案）。
    历史侧优先读 scan_index 增量索引的子句集（v8.9.23）；索引缺失或
    落后时回退重读历史正文文件的老路，行为不变、结果一致。
    """
    pubs = published_chapters(root)
    history_chapters = sorted(ch for ch in pubs if ch < chapter)
    if not history_chapters:
        return {'cases': [], 'mode': 'fuzz' if _load_fuzz() is not None else 'exact',
                'history_chapters': 0, 'skipped': True}
    current_name = f'ch{chapter:04d}.md'
    index_clauses = _index_history_clauses(root, chapter, pubs)
    if index_clauses is not None:
        fuzz = _load_fuzz()
        clauses = extract_clauses(text, current_name)
        clauses.extend(index_clauses)
        cases = cluster_cases(clauses, fuzz, THRESHOLD, focus_file=current_name)
        cases = [c for c in cases if current_name in c['files']]
        return {'cases': cases, 'mode': 'fuzz' if fuzz is not None else 'exact',
                'clause_count': len(clauses), 'file_count': 1 + len(history_chapters),
                'history_chapters': len(history_chapters), 'skipped': False,
                'history_source': 'index'}
    history = [(pubs[ch].name, pubs[ch].read_text(encoding='utf-8'))
               for ch in history_chapters]
    result = scan_vs_history(current_name, text, history)
    result['history_chapters'] = len(history)
    result['skipped'] = False
    result['history_source'] = 'files'
    return result


def format_case(case: dict) -> str:
    variants = '／'.join(v[:30] for v in case['variants'][:4])
    positions = '、'.join(case['positions'][:6])
    return (f"CLAUSE_REPEAT｜跨{case['chapters']}章｜{case['representative'][:40]}"
            f"｜变体：{variants}｜位置：{positions}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description='子句复读探测（只读）')
    ap.add_argument('--book', help='章节目录：全书跨章并案')
    ap.add_argument('--current', help='新章文件：单章对历史模式')
    ap.add_argument('--history', help='历史章节目录（配合 --current）')
    ap.add_argument('--min', type=int, default=THRESHOLD, help='相似度阈值（定版 85）')
    args = ap.parse_args(argv)
    if args.book:
        result = scan_book(args.book, args.min)
        label = f"子句{result['clause_count']}｜文件{result['file_count']}"
    elif args.current and args.history:
        cur = Path(args.current)
        hist = [(p.name, p.read_text(encoding='utf-8')) for p in chapter_files(args.history)
                if p.name != cur.name]
        result = scan_vs_history(cur.name, cur.read_text(encoding='utf-8'), hist, args.min)
        label = f"子句{result['clause_count']}｜文件{result['file_count']}"
    else:
        ap.error('需要 --book <目录>，或 --current <文件> --history <目录>')
    if result['mode'] == 'exact':
        print('CLAUSE_SCAN_EXACT｜rapidfuzz 不可用：降级逐字精确并案（只提示）')
    print(f"CLAUSE_SCAN｜{label}｜模式={result['mode']}")
    for case in result['cases']:
        print(format_case(case))
    print(f"CLAUSE_REPEAT_TOTAL｜共{len(result['cases'])}案（阈值{args.min}，子句级跨章并案，只提示，人判）")
    return 0


if __name__ == '__main__':
    sys.exit(main())
