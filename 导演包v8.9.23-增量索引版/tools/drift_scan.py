#!/usr/bin/env python3
"""v8.9.21 变点检测（操作者侧工具，只读；依赖 ruptures，可选层）。

盯长篇的「写着写着变味」：逐章算四个基础量（字数、对白占比、
平均句长、段落数），对序列做变点检测——哪一章起整体口径变了，
把变点和前后段均值列出来给人判。它只报统计事实（这里断了一档），
变好变坏、是有意转折还是无意漂移，人判。章数不足不跑。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _extras  # noqa: E402

MIN_CHAPTERS = 12


def chapter_metrics(text: str) -> dict:
    total = len(text)
    dialogue = sum(len(m.group(1) or m.group(2) or '')
                   for m in re.finditer(r'“([^”]*)”|「([^」]*)」', text))
    sentences = [s for s in re.split(r'[。！？…]+', text) if len(s.strip()) >= 2]
    paras = [p for p in re.split(r'\n\s*\n', text) if p.strip()]
    return {
        '字数': float(total),
        '对白占比': (dialogue / total) if total else 0.0,
        '平均句长': (sum(len(s) for s in sentences) / len(sentences)) if sentences else 0.0,
        '段落数': float(len(paras)),
    }


def main() -> int:
    argv = [a for a in sys.argv[1:] if a != '--worker']
    ap = argparse.ArgumentParser(description='变点检测（ruptures）')
    ap.add_argument('--src', required=True)
    ap.add_argument('--bkps', type=int, default=2, help='每条序列最多报几个变点')
    args = ap.parse_args(argv)

    import numpy as np
    import ruptures as rpt

    files = sorted(Path(args.src).rglob('*.md'))
    rows = [chapter_metrics(f.read_text(encoding='utf-8')) for f in files]
    if len(rows) < MIN_CHAPTERS:
        print(f'DRIFT_SKIP｜章数{len(rows)}不足{MIN_CHAPTERS}，序列太短不跑（只提示）')
        return 0
    keys = list(rows[0].keys())
    for key in keys:
        series = np.array([r[key] for r in rows], dtype=float)
        if float(np.std(series)) == 0:
            continue
        z = (series - series.mean()) / series.std()
        algo = rpt.Binseg(model='l2', min_size=3, jump=1).fit(z)  # jump 默认 5 会把变点钉在 5 的倍数上，必须 1
        bkps = [b for b in algo.predict(n_bkps=args.bkps) if b < len(series)]
        for b in bkps:
            before = float(np.mean(series[max(0, b - 5):b]))
            after = float(np.mean(series[b:b + 5]))
            print(f'DRIFT_POINT｜{key}｜第{b + 1}章起变档｜前5章均值{before:.2f}→后5章均值{after:.2f}（只提示）')
    print(f'DRIFT_DONE｜共{len(rows)}章｜指标{len(keys)}条（只读）')
    return 0


DEPS = ['ruptures', 'numpy']


if __name__ == '__main__':
    rc = _extras.delegate_if_needed(__file__, DEPS)
    if '--worker' in sys.argv and not all(_extras.probe(d) for d in DEPS):
        print('EXTRAS_MISSING｜extras 环境在但库不全：请重跑 tools/install_extras.py（只提示，跳过）')
        sys.exit(0)
    if rc is not None:
        if rc == -1:
            print('EXTRAS_MISSING｜未找到 ruptures 环境：先运行 tools/install_extras.py（只提示，跳过）')
            sys.exit(0)
        sys.exit(rc)
    sys.exit(main())
