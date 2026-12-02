#!/usr/bin/env python3
"""v8.9.8 接缝倒带探测（只读旁行）：章末已落动作在下章开头重演提示。

治的病：上一章已经写完的动作/事件，下一章开头当作正在发生再演
一遍——位置倒带（人已离开又守在原地）、事件重演（断气等两遍、
站起来两次）。写下一章时上一章末段往往不在执行者眼前，他凭印
象接，印象里"事还没完"就顺手重演；能同时握着接缝两边文本的
只有机器。此前事实层有 ULF 状态链（账面状态对不上拦得住），
但正文重演已登记事件时账上无物与之相撞，verify 的相邻章复读
比的是整章相似度，换词重讲也漏——三道网都漏这一类。

判定（只取接缝：上章末约 350 字 × 本章首约 450 字；按字数不
按段数——段长不齐，倒带的动作落在第几段没准，实测得出）：
1. 动作锚重演：同一人物名下同一动作根（站起/转身/推开…）在接
   缝两边同句出现；或同一动作根两边都出现、且两边共有同一人
   物名（主语用代词时靠这条；此信号只认姿态/位移类状态变化
   动作，停住/回头等日常动作复现太常见，实测噪音过大不收）。
2. 句面重合：接缝两边某对句子字面二元组相似度 >=0.40，或两边
   共享 >=7 字的连续原文（近原文重述的指纹；换词重讲抓不到）。
人物名取自 ULF 状态的人物登记（id 或 name 字段）；取不到名字
时只跑无名信号（动作根＋句面）。本章首段带强回忆标记（当年/那一年/
多年以前/陷入回忆）时整体豁免——有意回环是合法写法；弱标记
（睡梦里、想起那行字）实测会误豁免真倒带，不收。
只提示、永不拦截：候选逐条处置（改开头接末状态之后，或门禁
记录写明有意回环）。

判不了的如实说：换了动作、纯时间倒回的倒带不在网内，仍靠周
期通读。

用法：
  python3 tools/seam_scan.py <项目根> <章号> <草稿文件>
  python3 tools/seam_scan.py --pair <上一章文件> <下一章文件> [--names 陈烬,刀疤]
  python3 tools/seam_scan.py --book <卷目录> [--names ...]  # 整卷接缝回测
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, TOOLS / fname)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_lint = _load('v898_lint_ref', 'lint.py')
_opening = _load('v898_opening_ref', 'opening_scan.py')
TITLE, BREAK = _lint.TITLE, _lint.BREAK

ACTION_ROOTS = [
    '站起', '起身', '坐下', '坐起', '躺下', '倒下', '转身', '回头', '转过身',
    '抬起头', '低下头', '抬手', '举手', '放下', '拿起', '抓起', '握住', '松开',
    '推开', '拉开', '关上', '打开', '合上', '睁开', '闭上', '走出', '走进',
    '跑出', '冲出', '退后', '上前', '跪下', '蹲下', '站直', '咽气', '断气',
    '停住', '愣住', '醒来',
]
FLASHBACK_MARKERS = ['当年', '那一年', '多年以前', '陷入回忆']
# 信号2（无名锚）专用：姿态/位移类状态变化动作。停住/回头/合上这类
# 日常动作跨章复现太常见，放进信号2噪音过大（死频道实测得出）。
SIGNAL2_ROOTS = ['站起', '起身', '坐下', '坐起', '躺下', '倒下', '转身',
                 '走出', '走进', '跑出', '冲出', '推开', '关上', '打开',
                 '跪下', '蹲下', '站直', '咽气', '断气', '醒来']
SIM_THRESHOLD = 0.40


def body_paragraphs(text: str) -> list[str]:
    lines = []
    for i, ln in enumerate(text.split('\n')):
        if i < 3 and TITLE.match(ln):
            continue
        if BREAK.match(ln):
            continue
        lines.append(ln)
    paras, buf = [], []
    for ln in lines:
        if ln.strip():
            buf.append(ln.strip())
        elif buf:
            paras.append(''.join(buf))
            buf = []
    if buf:
        paras.append(''.join(buf))
    return paras


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r'(?<=[。！？])', text) if s.strip()]


def bigrams(s: str) -> set[str]:
    s = re.sub(r'\s+', '', s)
    return {s[i:i + 2] for i in range(len(s) - 1)}


def jaccard(a: str, b: str) -> float:
    A, B = bigrams(a), bigrams(b)
    if not A or not B:
        return 0.0
    return len(A & B) / len(A | B)


def roots_in(text: str) -> set[str]:
    return {r for r in ACTION_ROOTS if r in text}


def names_from_state(state) -> list[str]:
    names = []
    if isinstance(state, dict):
        for cid, c in (state.get('characters') or {}).items():
            if isinstance(cid, str) and cid.strip():
                names.append(cid)
            if isinstance(c, dict) and isinstance(c.get('name'), str) and c['name'].strip():
                names.append(c['name'])
    seen, out = set(), []
    for n in names:
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


def scan_pair(prev_text: str, curr_text: str, names=None) -> dict:
    names = names or []
    prev_body = ''.join(body_paragraphs(prev_text))
    curr_body = ''.join(body_paragraphs(curr_text))
    prev_seam = prev_body[-350:]
    curr_seam = curr_body[:450]
    result = {'candidates': [], 'prev_seam': prev_seam[:60], 'curr_seam': curr_seam[:60]}
    if any(m in curr_seam for m in FLASHBACK_MARKERS):
        result['exempt'] = 'flashback'
        return result
    prev_sents = sentences(prev_seam)
    curr_sents = sentences(curr_seam)
    # 信号1：同名同动作（同句）
    for name in names:
        prev_roots = set()
        curr_roots = set()
        for s in prev_sents:
            if name in s:
                prev_roots |= roots_in(s)
        for s in curr_sents:
            if name in s:
                curr_roots |= roots_in(s)
        for root in sorted(prev_roots & curr_roots):
            result['candidates'].append({'kind': '动作重演', 'name': name, 'anchor': root})
    # 信号2：同动作根＋共有姓名（主语代词时）
    shared_names = [n for n in names if n in prev_seam and n in curr_seam]
    if shared_names:
        s2_prev = {r for r in SIGNAL2_ROOTS if r in prev_seam}
        s2_curr = {r for r in SIGNAL2_ROOTS if r in curr_seam}
        for root in sorted(s2_prev & s2_curr):
            if not any(c.get('anchor') == root for c in result['candidates']):
                result['candidates'].append(
                    {'kind': '动作重演', 'name': shared_names[0], 'anchor': root})
    # 信号3：句面重合
    best = (0.0, '', '')
    for ps in prev_sents:
        for cs in curr_sents:
            sim = jaccard(ps, cs)
            if sim > best[0]:
                best = (sim, ps, cs)
    if best[0] >= SIM_THRESHOLD:
        result['candidates'].append({'kind': '句面重合', 'anchor': f'相似度{best[0]:.2f}',
                                     'prev_sample': best[1][:40], 'curr_sample': best[2][:40]})
    # 信号4：共享长原文（>=7字连续相同，去标点后比对）
    lcs = longest_common_substring(clean(prev_seam), clean(curr_seam))
    if len(lcs) >= 7:
        result['candidates'].append({'kind': '句面重合', 'anchor': f'共享原文「{lcs[:14]}」'})
    return result


def clean(s: str) -> str:
    return re.sub(r'[，。！？、；：“”‘’「」『』（）·…—\s]', '', s)


def longest_common_substring(a: str, b: str) -> str:
    if not a or not b:
        return ''
    best = ''
    prev_row = [0] * (len(b) + 1)
    for i in range(1, len(a) + 1):
        row = [0] * (len(b) + 1)
        for j in range(1, len(b) + 1):
            if a[i - 1] == b[j - 1]:
                row[j] = prev_row[j - 1] + 1
                if row[j] > len(best):
                    best = a[i - row[j]:i]
        prev_row = row
    return best


def scan(root, chapter: int, current_text: str, state_before=None, names=None) -> dict:
    pubs = _opening.published_chapters(Path(root))
    if names is None:
        names = names_from_state(state_before)
    prev_path = pubs.get(chapter - 1)
    if prev_path is None:
        return {'candidates': [], 'note': '无上一章已发布正文'}
    return scan_pair(prev_path.read_text(encoding='utf-8'), current_text, names)


def scan_chapter(root, chapter, text, state_before=None) -> dict:
    """releasecheck 预检接口（与 gap_scan/bare_dialog 同形）。"""
    return scan(root, chapter, text, state_before)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--pair', nargs=2, metavar=('PREV', 'CURR'), help='任意两章文件配对回测')
    ap.add_argument('--book', help='卷目录：整卷相邻接缝回测')
    ap.add_argument('--names', help='人物名，逗号分隔')
    ap.add_argument('root', nargs='?')
    ap.add_argument('chapter', nargs='?', type=int)
    ap.add_argument('draft', nargs='?')
    a = ap.parse_args()
    names = [x for x in (a.names or '').replace('，', ',').split(',') if x]
    if a.pair:
        r = scan_pair(Path(a.pair[0]).read_text(encoding='utf-8'),
                      Path(a.pair[1]).read_text(encoding='utf-8'), names)
        _report(r, '配对')
        return
    if a.book:
        files = sorted(Path(a.book).glob('ch*.md'))
        hits = 0
        for p, c in zip(files, files[1:]):
            r = scan_pair(p.read_text(encoding='utf-8'), c.read_text(encoding='utf-8'), names)
            if r['candidates']:
                hits += 1
                print(f"{p.name}→{c.name}｜{len(r['candidates'])}候选｜"
                      + '；'.join(f"{x['kind']}:{x.get('anchor', '')}" for x in r['candidates']))
        print(f'合计{max(len(files) - 1, 0)}处接缝｜命中{hits}处')
        return
    if not (a.root and a.chapter and a.draft):
        ap.error('需要 <项目根> <章号> <草稿文件>，或 --pair / --book')
    r = scan(Path(a.root), a.chapter, Path(a.draft).read_text(encoding='utf-8'), None, names or None)
    _report(r, f'第{a.chapter}章')


def _report(r, label):
    if r.get('note'):
        print(f"SEAM_HINT｜{label}｜{r['note']}")
    elif r.get('exempt'):
        print(f'SEAM_HINT｜{label}｜本章首段带回忆标记，豁免')
    elif not r['candidates']:
        print(f'SEAM_HINT｜{label}｜无')
    else:
        for c in r['candidates']:
            print(f"SEAM_HINT｜{label}｜{c['kind']}｜{c.get('name', '')}｜{c.get('anchor', '')}")


if __name__ == '__main__':
    main()
