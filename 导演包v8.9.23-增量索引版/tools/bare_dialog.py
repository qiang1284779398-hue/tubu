#!/usr/bin/env python3
"""v8.9.6 裸对白探测（只读旁行）：人物说话未用引号的候选提示。

为什么独立成工具而不进 lint：lint.py 是 v7.6s 原版六脚本之一，须与
附录3逐字节一致、不可改动。本工具与 gap_scan 同级，发布预检由
releasecheck 加载运行；引号口径（DLG/Q/TITLE/BREAK）从 lint 模块
导入，保证与 lint 的对白认定完全一致。

判定（逐段逐句，只判完全不沾引号的句子，细节与误报 guard 的来历
见 rules/v8.9.6-裸对白探测补丁.md）：
- 引号状态跟踪：跨句未闭合的长对白内部句子不判；自身带引号的句子不判。
- 形态A「引出无引号」：言语动词＋冒号引出、后文非引号开头。
- 形态B「归属无引号」：句内逗号后短尾（称谓/人名＋言语动词）收尾，
  配否定词、带「地」、以/现首字、名词性「道」诸 guard 排除叙述误报。
只提示、永不拦截：候选由执行者逐条签字（补引号，或门禁记录确认
本就是叙述/转述）。

用法：python3 tools/bare_dialog.py <章节文件> [更多文件...]
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
_lspec = importlib.util.spec_from_file_location('v896_lint_ref', TOOLS / 'lint.py')
_lint = importlib.util.module_from_spec(_lspec)
sys.modules[_lspec.name] = _lint
_lspec.loader.exec_module(_lint)
DLG, Q, TITLE, BREAK = _lint.DLG, _lint.Q, _lint.TITLE, _lint.BREAK

TAG = r'(?:说道|问道|答道|喊道|叫道|笑道|骂道|斥道|吩咐|交代|低声道|冷声道|沉声道|说|道|问|答|喊|叫)'
TRAIL = re.compile(r'^[^，。！？]{1,3}' + TAG + r'$')
QUOTE_CHARS = '“”「」『』"'


def body_lines(text: str) -> list[str]:
    """与 lint.split_text 同口径取正文行：去前3行内的标题行与场景分隔行。"""
    out = []
    for i, ln in enumerate(text.split('\n')):
        if i < 3 and TITLE.match(ln):
            continue
        if BREAK.match(ln):
            continue
        if ln.strip():
            out.append(ln.strip())
    return out


def scan_text(text: str) -> list[dict]:
    """返回裸对白候选 [{line(段号), kind, sample}]。纯函数，只读。"""
    candidates = []
    for ln, x in enumerate(body_lines(text), 1):
        kind = None
        depth = 0
        for sent in re.split(r'(?<=[。！？])', x):
            if not sent:
                continue
            quoted = depth > 0 or any(ch in sent for ch in QUOTE_CHARS)
            depth += sum(sent.count(ch) for ch in '“「『') - sum(sent.count(ch) for ch in '”」』')
            if quoted:
                continue
            m = re.search(r'(?<![据听小])' + TAG + r'[：:](.{2,})', sent)
            if m and m.group(1)[0] not in Q:
                kind = '引出无引号'
                break
            if '，' in sent:
                head, _, tail = sent.rstrip('。！？').rpartition('，')
                if len(head) >= 2 and TRAIL.match(tail) and '地' not in tail \
                        and not re.search(r'[没不未别勿]', tail) and tail[0] not in '以现' \
                        and not (tail.endswith('道') and len(tail) >= 2 and tail[-2] in '知门小大街一二两三四五六七八九十几'):
                    kind = '归属无引号'
                    break
        if kind:
            candidates.append({'line': ln, 'kind': kind, 'sample': x[:36]})
    return candidates


def scan_chapter(root, chapter, text, state_before=None) -> dict:
    """releasecheck 预检接口（与 gap_scan.scan_chapter 同形）。"""
    return {'candidates': scan_text(text)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('files', nargs='+')
    a = ap.parse_args()
    bad = 0
    for f in a.files:
        cands = scan_text(Path(f).read_text(encoding='utf-8'))
        if cands:
            bad += 1
            print(f'BARE_DIALOG_HINT｜{f}｜裸对白候选{len(cands)}处（只提示：补引号，或在门禁记录确认本就是叙述/转述）')
            for c in cands:
                print(f"  ※ 第{c['line']}段 {c['kind']}：{c['sample']}")
    if not bad:
        print('BARE_DIALOG_HINT｜无候选')


if __name__ == '__main__':
    main()
