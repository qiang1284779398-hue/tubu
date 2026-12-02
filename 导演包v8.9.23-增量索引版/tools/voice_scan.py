#!/usr/bin/env python3
"""v8.9.21 人物声纹（操作者侧工具，只读；依赖 scikit-learn，可选层）。

治「人物同声」：把每个角色的台词（引号内、就近归属）做字符 n-gram
风格指纹，用分类器交叉验证——分得出，说明声纹真实存在，再逐章看
谁的台词被分类器认成了别人（串味章）；分不出，工具如实报「声纹
不可分」，不硬造结论。归属是就近启发式，台词太少的角色不参与。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _extras  # noqa: E402

QUOTE = re.compile(r'“([^”]{2,})”|「([^」]{2,})」')
WINDOW = 40
SEPARABLE = 0.55
DRIFT_FLAG = 0.5


SPEECH_VERBS = ('说', '问', '道', '答', '开口', '低声', '冷声')


def extract_lines(text: str, names: list[str]) -> list[tuple[str, str]]:
    """严归属：引号±40字内，取「附近带言语动词证据、且离引号最近」的人名。
    只认唯一候选会把相邻两人的对白整段丢掉（实测），故按距离裁决；
    无动词证据的人名不算（防把被谈论的人当成说话人）。"""
    out = []
    for m in QUOTE.finditer(text):
        quote = (m.group(1) or m.group(2) or '').strip()
        if len(quote) < 4:
            continue
        lo = max(0, m.start() - WINDOW)
        hi = min(len(text), m.end() + WINDOW)
        best, best_dist = None, None
        for name in names:
            for mm in re.finditer(re.escape(name), text[lo:hi]):
                pos = lo + mm.start()
                end = pos + len(name)
                # 动词证据只认名字之后 12 字内、且动词之前不能先出现
                # 另一个人名（格雷说：“…”／“…”凯恩说道）；否则会把
                # 下一位说话人的动词算到上一位头上（实测两度串味）。
                seg_after = text[end:end + 12]
                verb_pos = min((seg_after.find(vb) for vb in SPEECH_VERBS
                                if seg_after.find(vb) >= 0), default=None)
                if verb_pos is None:
                    continue
                others = [seg_after.find(o) for o in names
                          if o != name and seg_after.find(o) >= 0]
                if others and min(others) < verb_pos:
                    continue
                dist = (m.start() - end) if end <= m.start() else (pos - m.end())
                if dist < 0:
                    continue
                if best_dist is None or dist < best_dist:
                    best, best_dist = name, dist
        if best:
            out.append((best, quote))
    return out


def main() -> int:
    argv = [a for a in sys.argv[1:] if a != '--worker']
    ap = argparse.ArgumentParser(description='人物声纹（scikit-learn）')
    ap.add_argument('--src', required=True)
    ap.add_argument('--names', required=True, help='逗号分隔的人物名')
    ap.add_argument('--min-lines', type=int, default=8)
    args = ap.parse_args(argv)

    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import cross_val_score

    names = [n.strip() for n in args.names.split(',') if n.strip()]
    files = sorted(Path(args.src).rglob('*.md'))
    per_chapter: dict[str, list[tuple[str, str]]] = {}
    all_lines: list[tuple[str, str]] = []
    for f in files:
        lines = extract_lines(f.read_text(encoding='utf-8'), names)
        per_chapter[f.name] = lines
        all_lines.extend(lines)
    counts = {n: sum(1 for s, _ in all_lines if s == n) for n in names}
    usable = [n for n in names if counts[n] >= args.min_lines]
    print('VOICE_LINES｜' + '｜'.join(f'{n}={counts[n]}句' for n in names))
    if len(usable) < 2:
        print('VOICE_SKIP｜可用台词的角色不足 2 个（只提示）')
        return 0
    data = [(s, q) for s, q in all_lines if s in usable]
    X_text = [q for _, q in data]
    y = np.array([s for s, _ in data])
    vec = TfidfVectorizer(analyzer='char', ngram_range=(2, 4), min_df=2, sublinear_tf=True)
    X = vec.fit_transform(X_text)
    clf = LogisticRegression(max_iter=1000, C=4.0)
    k = 3 if min(counts[n] for n in usable) >= 6 else 2
    acc = float(np.mean(cross_val_score(clf, X, y, cv=k)))
    print(f'VOICE_SEPARATE｜交叉验证准确率{acc:.2f}（随机基线{1 / len(usable):.2f}，角色{len(usable)}个）')
    if acc < SEPARABLE:
        print('VOICE_INSEPARABLE｜声纹不可分：台词风格区分度不足，不下串味结论（只提示）')
        return 0
    clf.fit(X, y)
    for fname, lines in per_chapter.items():
        by_speaker: dict[str, list[str]] = {}
        for s, q in lines:
            if s in usable:
                by_speaker.setdefault(s, []).append(q)
        for speaker, quotes in by_speaker.items():
            if len(quotes) < 3:
                continue
            pred = clf.predict(vec.transform(quotes))
            drift = float(np.mean(pred != speaker))
            if drift >= DRIFT_FLAG:
                print(f'VOICE_DRIFT｜{fname}｜{speaker}｜本章{len(quotes)}句台词{drift:.0%}被认成别人（只提示）')
    print('VOICE_DONE｜逐章串味扫描完（只读）')
    return 0


DEPS = ['sklearn', 'numpy']


if __name__ == '__main__':
    rc = _extras.delegate_if_needed(__file__, DEPS)
    if '--worker' in sys.argv and not all(_extras.probe(d) for d in DEPS):
        print('EXTRAS_MISSING｜extras 环境在但库不全：请重跑 tools/install_extras.py（只提示，跳过）')
        sys.exit(0)
    if rc is not None:
        if rc == -1:
            print('EXTRAS_MISSING｜未找到 scikit-learn 环境：先运行 tools/install_extras.py（只提示，跳过）')
            sys.exit(0)
        sys.exit(rc)
    sys.exit(main())
