#!/usr/bin/env python3
"""v8.9.21 语义检索（操作者侧工具，只读；依赖 fastembed，可选层）。

对一本书的全部段落建向量索引（bge-small-zh-v1.5，ONNX/fastembed），
做两件字面工具做不到的事：
- query：按意思捞段——给一句对某条线/某个场面的描述，全书相关段
  按语义相似度排出（收伏笔、审计定点捞料用）。
- pairs：跨章同义段对——同一场戏换了说法再演一遍的字面盲区，
  按相似度成对列出给人判（只给候选，不下结论）。

索引存 --index 指定目录（vectors.npy＋meta.json），不写项目任何
既有文件。用 extras 环境运行（见 install_extras.py），无环境时
打印降级提示退出。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _extras  # noqa: E402

MODEL = 'BAAI/bge-small-zh-v1.5'
MIN_PARA = 12


def paragraphs(text: str) -> list[str]:
    out = []
    for block in re.split(r'\n\s*\n', text):
        block = block.strip()
        if len(block) >= MIN_PARA and not block.startswith('#'):
            out.append(block)
    return out


def _model():
    from fastembed import TextEmbedding
    return TextEmbedding(MODEL)


def cmd_build(args) -> int:
    import numpy as np
    src = Path(args.src)
    files = sorted(src.rglob('*.md')) if src.is_dir() else [src]
    meta, texts = [], []
    for f in files:
        for i, para in enumerate(paragraphs(f.read_text(encoding='utf-8'))):
            meta.append({'file': f.name, 'para': i, 'text': para})
            texts.append(para)
    if not texts:
        print('SEM_EMPTY｜没有可索引段落')
        return 0
    # 分批嵌入（每批 128 段）：整本一次嵌入会在小内存环境被 OOM 杀掉
    # （50 章 1516 段实测），分批后峰值内存只与批大小相关。
    model = _model()
    chunks = []
    for lo in range(0, len(texts), 128):
        chunks.append(np.array(list(model.embed(texts[lo:lo + 128])), dtype=np.float32))
        print(f'SEM_BUILD｜{min(lo + 128, len(texts))}/{len(texts)}', flush=True)
    vecs = np.concatenate(chunks, axis=0)
    idx = Path(args.index)
    idx.mkdir(parents=True, exist_ok=True)
    np.save(idx / 'vectors.npy', vecs)
    (idx / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False), encoding='utf-8')
    print(f'SEM_INDEX｜段落{len(texts)}｜文件{len(files)}｜维度{vecs.shape[1]}｜索引={idx}')
    return 0


def _load_index(args):
    import numpy as np
    idx = Path(args.index)
    vecs = np.load(idx / 'vectors.npy')
    meta = json.loads((idx / 'meta.json').read_text(encoding='utf-8'))
    return vecs, meta


def cmd_query(args) -> int:
    import numpy as np
    vecs, meta = _load_index(args)
    q = np.array(list(_model().embed([args.q])), dtype=np.float32)[0]
    sims = vecs @ q
    order = np.argsort(-sims)[:args.top]
    for rank in order:
        m = meta[rank]
        print(f"SEM_HIT｜{sims[rank]:.3f}｜{m['file']}｜第{m['para'] + 1}段｜{m['text'][:60]}")
    return 0


def cmd_pairs(args) -> int:
    import numpy as np
    vecs, meta = _load_index(args)
    sims = vecs @ vecs.T
    n = len(meta)
    found = []
    for i in range(n):
        for j in range(i + 1, n):
            if meta[i]['file'] == meta[j]['file']:
                continue
            if sims[i, j] >= args.min:
                found.append((float(sims[i, j]), i, j))
    found.sort(reverse=True)
    for score, i, j in found[:args.top]:
        a, b = meta[i], meta[j]
        print(f"SEM_PAIR｜{score:.3f}｜{a['file']}第{a['para'] + 1}段 × {b['file']}第{b['para'] + 1}段"
              f"｜{a['text'][:34]} ‖ {b['text'][:34]}（同义候选，只提示，人判）")
    print(f'SEM_PAIRS｜跨文件同义候选{len(found)}对（阈值{args.min}，只读）')
    return 0


def main() -> int:
    argv = [a for a in sys.argv[1:] if a != '--worker']
    ap = argparse.ArgumentParser(description='语义检索（fastembed）')
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build')
    b.add_argument('--src', required=True)
    b.add_argument('--index', required=True)
    b.set_defaults(fn=cmd_build)
    q = sub.add_parser('query')
    q.add_argument('--index', required=True)
    q.add_argument('--q', required=True)
    q.add_argument('--top', type=int, default=8)
    q.set_defaults(fn=cmd_query)
    p = sub.add_parser('pairs')
    p.add_argument('--index', required=True)
    p.add_argument('--min', type=float, default=0.80)
    p.add_argument('--top', type=int, default=30)
    p.set_defaults(fn=cmd_pairs)
    args = ap.parse_args(argv)
    return args.fn(args)


DEPS = ['fastembed', 'numpy']


if __name__ == '__main__':
    _extras.sanitize_proxy_env()
    rc = _extras.delegate_if_needed(__file__, DEPS)
    if '--worker' in sys.argv and not all(_extras.probe(d) for d in DEPS):
        print('EXTRAS_MISSING｜extras 环境在但库不全：请重跑 tools/install_extras.py（只提示，跳过）')
        sys.exit(0)
    if rc is not None:
        if rc == -1:
            print('EXTRAS_MISSING｜未找到 fastembed 环境：先运行 tools/install_extras.py（只提示，跳过）')
            sys.exit(0)
        sys.exit(rc)
    sys.exit(main())
