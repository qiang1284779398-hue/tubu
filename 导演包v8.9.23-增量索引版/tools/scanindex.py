#!/usr/bin/env python3
"""v8.9.23 增量索引（小工具，只管索引）：项目级 scan_index/ 的维护者。

子句集、逐章指标、段落向量，每章入一次、攒着长、随时可用。
规则原文：rules/v8.9.23-增量索引补丁.md。

定位：索引是加速件，不是门禁。入索引的时机只有一个——releasecheck
postpublish 全部通过后顺带把最新发布章折入（进程内调用本模块）；
也可单独跑本工具补入/查看。索引缺失或落后时，各消费方（预检的
clause 旁行等）自动回退重读历史文件的老路，行为不变、结果一致。

内容（三件，都在项目 scan_index/ 下，不在 ULF 视图目录内）：
- clauses.jsonl：逐章子句集（clause_scan.extract_clauses 口径）；
- metrics.json：逐章指标行（drift_scan.chapter_metrics 口径）；
- semantic/chNNNN.npy＋chNNNN.meta.json：逐章段落向量（当章插入——
  只 embed 本章段落、追加进累积索引，索引随时完整、永不全量重建）。

语义走 _extras 子进程委派（semantic_search.py build 自带委派）；
无库时降级为登记待算（semantic_pending.json 只记章号＋段数），
环境恢复后对该章再跑 update 即补嵌。永不抛栈。

幂等：同一章重复 update 不重复入——子句按章替换、指标按章覆盖、
向量文件按章覆写，结果与入一次相同。

用法：
  python3 tools/scanindex.py update --root <项目> --chapter N
  python3 tools/scanindex.py status --root <项目>
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent

_mod_cache: dict = {}


def load_module(fname: str, name: str):
    if name in _mod_cache:
        return _mod_cache[name]
    spec = importlib.util.spec_from_file_location(name, TOOLS / fname)
    if spec is None or spec.loader is None:
        raise RuntimeError(f'无法加载工具模块：{fname}')
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    _mod_cache[name] = module
    return module


# ---------------- 路径 ----------------

def index_dir(root) -> Path:
    return Path(root) / 'scan_index'


def chapter_file(root, chapter: int) -> Path | None:
    """索引对象＝已发布章：优先 chapters/vol*/chNNNN.md，回退 draft/。"""
    base = Path(root) / 'chapters'
    if base.is_dir():
        for p in sorted(base.glob(f'vol*/ch{chapter:04d}.md')):
            return p
    draft = Path(root) / 'draft' / f'ch{chapter:04d}.md'
    if draft.is_file():
        return draft
    return None


def all_indexed_chapters(root) -> list[int]:
    nums = set()
    for r in read_index_clauses(root):
        try:
            nums.add(int(r.get('chapter')))
        except Exception:
            continue
    return sorted(nums)


# ---------------- 子句集 ----------------

def read_index_clauses(root) -> list[dict]:
    f = index_dir(root) / 'clauses.jsonl'
    rows = []
    if f.is_file():
        for line in f.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    continue
    return rows


def write_index_clauses(root, rows: list[dict]) -> None:
    d = index_dir(root)
    d.mkdir(parents=True, exist_ok=True)
    (d / 'clauses.jsonl').write_text(
        ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')


# ---------------- 语义待算登记（无库降级） ----------------

def record_semantic_pending(root, chapter: int, path: Path, text: str) -> int:
    """无库降级留痕：只记章号＋段数（段落口径同 semantic_search.paragraphs，
    纯文本函数、不加载模型、不起子进程），正文不复制、向量不算——环境
    恢复后对本章再跑 update 补嵌。留痕存 scan_index/semantic_pending.json。"""
    sem = load_module('semantic_search.py', 'scanindex_semantic')
    count = len(sem.paragraphs(text))
    f = index_dir(root) / 'semantic_pending.json'
    data = {}
    if f.is_file():
        try:
            data = json.loads(f.read_text(encoding='utf-8'))
            if not isinstance(data, dict):
                data = {}
        except Exception:
            data = {}
    data[str(chapter)] = {'file': path.name, 'paragraphs': count}
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    return count


def clear_semantic_pending(root, chapter: int) -> None:
    """本章向量已入索引后，清掉它的降级待算登记（幂等）。"""
    f = index_dir(root) / 'semantic_pending.json'
    if not f.is_file():
        return
    try:
        data = json.loads(f.read_text(encoding='utf-8'))
    except Exception:
        return
    if isinstance(data, dict) and str(chapter) in data:
        del data[str(chapter)]
        f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')


def read_semantic_pending(root) -> dict:
    f = index_dir(root) / 'semantic_pending.json'
    if not f.is_file():
        return {}
    try:
        data = json.loads(f.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


# ---------------- 语义当章插入 ----------------

def semantic_index_chapter(root, chapter: int, path: Path) -> tuple[str, int, str]:
    """当章插入：只 embed 本章段落，向量追加进 scan_index/semantic
    累积索引（chNNNN.npy＋meta），索引随时完整、永不全量重建。复用
    semantic_search.py build（自带 extras 委派）。返回 (status, 段数,
    说明)：ok＝已入索引；missing＝无库（EXTRAS_MISSING），调用方走
    登记待算降级；empty＝本章无可索引段落；error＝异常跳过。永不抛栈。"""
    sem_dir = index_dir(root) / 'semantic'
    sem_dir.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=str(index_dir(root))) as td:
            out = Path(td) / 'idx'
            proc = subprocess.run(
                [sys.executable, str(TOOLS / 'semantic_search.py'), 'build',
                 '--src', str(path), '--index', str(out)],
                capture_output=True, text=True, encoding='utf-8', errors='replace')
            vec, meta = out / 'vectors.npy', out / 'meta.json'
            if vec.is_file() and meta.is_file():
                shutil.copy2(vec, sem_dir / f'ch{chapter:04d}.npy')
                shutil.copy2(meta, sem_dir / f'ch{chapter:04d}.meta.json')
                count = len(json.loads(meta.read_text(encoding='utf-8')))
                clear_semantic_pending(root, chapter)
                return 'ok', count, f'段落向量已入索引（本章{count}段）'
            blob = proc.stdout + proc.stderr
            if 'EXTRAS_MISSING' in blob:
                return 'missing', 0, ''
            if 'SEM_EMPTY' in blob:
                return 'empty', 0, '本章无可索引段落，向量跳过'
            return 'error', 0, '语义索引未生成（semantic_search 无输出，向量跳过）'
    except Exception as exc:
        return 'error', 0, f'语义索引异常跳过：{type(exc).__name__}: {exc}'


# ---------------- 入索引（一章） ----------------

def index_update(root, chapter: int) -> dict:
    """把一个已发布章的子句/指标/向量折入 scan_index/：向量当章插入
    ——只 embed 本章段落、追加进累积语义索引；无库降级为登记待算。
    幂等：子句按章替换、指标按章覆盖、向量按章覆写，重复 update
    结果不变。"""
    root = Path(root)
    path = chapter_file(root, chapter)
    if path is None:
        raise SystemExit(f'阻塞：第{chapter}章正文文件不存在（chapters/ 与 draft/ 均无）')
    text = path.read_text(encoding='utf-8')
    cs = load_module('clause_scan.py', 'scanindex_clause')
    extracted = cs.extract_clauses(text, path.name)
    rows = [r for r in read_index_clauses(root) if int(r.get('chapter', -1)) != chapter]
    new_rows = [{'chapter': chapter, 'file': path.name, 'para': c['para'], 'text': c['text']}
                for c in extracted]
    rows.extend(new_rows)
    rows.sort(key=lambda r: (int(r['chapter']), int(r['para'])))
    write_index_clauses(root, rows)

    metrics_f = index_dir(root) / 'metrics.json'
    metrics = {}
    if metrics_f.is_file():
        try:
            metrics = json.loads(metrics_f.read_text(encoding='utf-8'))
        except Exception:
            metrics = {}
    drift = load_module('drift_scan.py', 'scanindex_drift')
    metrics[str(chapter)] = drift.chapter_metrics(text)
    metrics_f.write_text(json.dumps(metrics, ensure_ascii=False, indent=1), encoding='utf-8')

    sem_status, sem_count, sem_note = semantic_index_chapter(root, chapter, path)
    if sem_status == 'ok':
        semantic, semantic_status, paragraphs = sem_note, '已入索引', sem_count
    elif sem_status == 'missing':
        paragraphs = record_semantic_pending(root, chapter, path, text)
        semantic = f'无库降级：向量登记待算（本章{paragraphs}段已登记待算）'
        semantic_status = '登记待算'
    elif sem_status == 'empty':
        semantic, semantic_status, paragraphs = sem_note, '已入索引', 0
    else:
        semantic, semantic_status, paragraphs = sem_note, '跳过', 0
    return {'clauses_added': len(new_rows), 'clauses_total': len(rows),
            'metrics': metrics[str(chapter)],
            'semantic': semantic,
            'semantic_status': semantic_status,
            'paragraphs': paragraphs}


# ---------------- 命令 ----------------

def do_update(root, chapter: int) -> int:
    idx = index_update(root, chapter)
    print(f"SCANINDEX_UPDATE｜第{chapter}章｜子句{idx['clauses_added']}条入索引"
          f"（累计{idx['clauses_total']}条）｜{idx['semantic']}")
    return 0


def do_status(root) -> int:
    root = Path(root)
    d = index_dir(root)
    if not d.is_dir():
        print('SCANINDEX_STATUS｜尚无索引（scan_index/ 不存在）')
        return 0
    rows = read_index_clauses(root)
    per_chapter: dict[int, int] = {}
    for r in rows:
        try:
            ch = int(r.get('chapter'))
        except Exception:
            continue
        per_chapter[ch] = per_chapter.get(ch, 0) + 1
    metrics = {}
    mf = d / 'metrics.json'
    if mf.is_file():
        try:
            metrics = json.loads(mf.read_text(encoding='utf-8'))
        except Exception:
            metrics = {}
    sem_dir = d / 'semantic'
    sem_info = {}
    if sem_dir.is_dir():
        for f in sorted(sem_dir.glob('ch*.meta.json')):
            m = re.fullmatch(r'ch0*(\d+)\.meta\.json', f.name)
            if m:
                try:
                    sem_info[int(m.group(1))] = len(json.loads(f.read_text(encoding='utf-8')))
                except Exception:
                    sem_info[int(m.group(1))] = -1
    pending = read_semantic_pending(root)
    chapters = sorted(set(per_chapter) | {int(k) for k in metrics} | set(sem_info)
                      | {int(k) for k in pending})
    if not chapters:
        print('SCANINDEX_STATUS｜索引为空')
        return 0
    for ch in chapters:
        sem = (f'向量{sem_info[ch]}段' if ch in sem_info
               else ('向量登记待算' if str(ch) in pending else '向量无'))
        print(f'SCANINDEX_STATUS｜第{ch}章｜子句{per_chapter.get(ch, 0)}条'
              f'｜指标={"有" if str(ch) in metrics else "无"}｜{sem}')
    print(f'SCANINDEX_STATUS｜累计子句{len(rows)}条｜向量段数合计'
          f'{sum(v for v in sem_info.values() if v > 0)}段｜待算{len(pending)}章')
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ('update', 'status'):
        print('用法：scanindex.py update --root <项目> --chapter N'
              '｜scanindex.py status --root <项目>')
        return 2
    cmd = argv.pop(0)
    ap = argparse.ArgumentParser(description='增量索引维护（只管索引）')
    ap.add_argument('--root', required=True)
    ap.add_argument('--chapter', type=int)
    args = ap.parse_args(argv)
    root = Path(args.root).expanduser()
    if not root.is_dir():
        print(f'SCANINDEX_FAIL｜项目根目录不存在：{root}')
        return 1
    if cmd == 'update':
        if args.chapter is None:
            print('用法：scanindex.py update --root <项目> --chapter N')
            return 2
        return do_update(root, args.chapter)
    return do_status(root)


if __name__ == '__main__':
    sys.exit(main())
