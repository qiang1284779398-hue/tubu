#!/usr/bin/env python3
"""v8.9.7 章首轮换探测（只读旁行）：时间型章首近5章重复提示。

治的病（S.3-14 章首轮换）：章首五种类型同类型近5章不重复，其中
「时间地点硬切」是执行者最容易反复挑的一种——每章拿周一、周二、
第二天、清晨开头，一眼 AI。此前轮换靠执行者自觉与周期通读，
跨章计数没有脚本在盯。

为什么按正文首句判、不用单章卡/摘要里的自报类型：类型靠自报，
自报与正文可以两张皮；时间型恰是五种里最可机械判的一种（首句
以时间表达式领起），直接验实物。其余四种（动作/对话/物件/事实）
句法上互相渗透、判不死，仍靠登记与周期通读，不在本工具范围。

判定：取本章（预检时为草稿）与 chapters/ 下最近 4 章已发布正文
的首句，分类是否时间领起（周X/星期X、日期、第二天/次日/几天后、
清晨/上午/夜里等日分段词）。本章为时间领起、且近5章窗口内时间
领起 >=3 章（超过两次），即出 OPENING_HINT（只提示、不拦截）：改章首类型，
或在门禁记录说明本章确需时间硬切。

用法：
  python3 tools/opening_scan.py <项目根> <章号> <草稿文件>
  python3 tools/opening_scan.py --book <卷目录>   # 整卷回测：逐章列分类
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
_lspec = importlib.util.spec_from_file_location('v897_lint_ref', TOOLS / 'lint.py')
_lint = importlib.util.module_from_spec(_lspec)
sys.modules[_lspec.name] = _lint
_lspec.loader.exec_module(_lint)
TITLE, BREAK = _lint.TITLE, _lint.BREAK

TIME_LEAD = re.compile(
    r'^(?:'
    r'(?:周|星期|礼拜)[一二三四五六日天]'
    r'|(?:第二天|次日|翌日|翌晨|隔日|过了一夜|一夜过去)'
    r'|(?:[一二三四五六七八九十两\d]+天后|[一二三四五六七八九十两\d]+日后|一周后|半个月后|几天后|数日后)'
    r'|(?:[一二三四五六七八九十\d]+月[一二三四五六七八九十\d]+[日号])'
    r'|(?:清晨|清早|早晨|一早|上午|中午|下午|傍晚|黄昏|夜里|入夜|深夜|凌晨|天亮时分|天刚亮|天还没亮|天色微亮)'
    r')'
)
WEEKDAY = re.compile(r'^(?:周|星期|礼拜)([一二三四五六日天])')


def first_sentence(text: str) -> str:
    """与 lint 同口径取正文首句（去前3行内标题行与场景分隔行）。"""
    for i, ln in enumerate(text.split('\n')):
        if i < 3 and TITLE.match(ln):
            continue
        if BREAK.match(ln):
            continue
        s = ln.strip()
        if not s:
            continue
        m = re.search(r'[。！？]', s)
        return s[:m.end()] if m else s
    return ''


def classify(text: str) -> dict:
    """章首分类：只判时间领起，其余返回 None（判不死，不冒充）。"""
    sent = first_sentence(text)
    m = TIME_LEAD.match(sent)
    if not m:
        return {'type': None, 'lead': None, 'sentence': sent}
    return {'type': '时间', 'lead': m.group(0), 'sentence': sent}


def published_chapters(root: Path) -> dict[int, Path]:
    out = {}
    base = root / 'chapters'
    if base.is_dir():
        for p in base.rglob('ch*.md'):
            m = re.fullmatch(r'ch0*(\d+)\.md', p.name)
            if m:
                out[int(m.group(1))] = p
    return out


def scan(root, chapter: int, current_text: str) -> dict:
    """预检接口：本章草稿＋最近4章已发布正文，近5章窗口计数。"""
    root = Path(root)
    pubs = published_chapters(root)
    window = []
    for ch in sorted(c for c in pubs if c < chapter)[-4:]:
        info = classify(pubs[ch].read_text(encoding='utf-8'))
        window.append({'chapter': ch, **info})
    cur = classify(current_text)
    window.append({'chapter': chapter, **cur})
    time_chs = [w['chapter'] for w in window if w['type'] == '时间']
    hints = []
    if cur['type'] == '时间' and len(time_chs) >= 3:
        hints.append({
            'type': '时间',
            'lead': cur['lead'],
            'chapters': time_chs,
            'sentence': cur['sentence'],
        })
    return {'hints': hints, 'window': window, 'time_chapters': time_chs}


def scan_chapter(root, chapter, text, state_before=None) -> dict:
    """releasecheck 预检接口（与 gap_scan/bare_dialog 同形）。"""
    return scan(root, chapter, text)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--book', help='卷目录：整卷逐章回测')
    ap.add_argument('root', nargs='?')
    ap.add_argument('chapter', nargs='?', type=int)
    ap.add_argument('draft', nargs='?')
    a = ap.parse_args()
    if a.book:
        files = sorted(Path(a.book).glob('ch*.md'))
        time_count = 0
        weekday_count = 0
        for p in files:
            m = re.fullmatch(r'ch0*(\d+)\.md', p.name)
            info = classify(p.read_text(encoding='utf-8'))
            if info['type'] == '时间':
                time_count += 1
                if WEEKDAY.match(info['sentence']):
                    weekday_count += 1
            print(f"{m.group(1) if m else '?'}｜{info['type'] or '其他'}｜{info['sentence'][:30]}")
        print(f'合计{len(files)}章｜时间领起{time_count}章｜其中周X领起{weekday_count}章')
        return
    if not (a.root and a.chapter and a.draft):
        ap.error('需要 <项目根> <章号> <草稿文件>，或 --book <卷目录>')
    result = scan(Path(a.root), a.chapter, Path(a.draft).read_text(encoding='utf-8'))
    if result['hints']:
        for h in result['hints']:
            print(f"OPENING_HINT｜章首轮换｜第{a.chapter}章以「{h['lead']}」时间领起，近5章内时间领起共{len(h['chapters'])}章（第{'、'.join(map(str, h['chapters']))}章）（只提示：换章首类型，或门禁记录说明）")
    else:
        print('OPENING_HINT｜无')


if __name__ == '__main__':
    main()
