#!/usr/bin/env python3
"""tools/readcheck.py  小白读者机检（模块T）。只用标准库。
只找「难读」的位置，不证明「看得懂」；命中是给执行者改稿的线索，不是通过线。
用法：
  python3 tools/readcheck.py FILE [--long 40] [--commas 5]
"""
import sys, re

DLG = re.compile(r'“[^”]*”|「[^」]*」|『[^』]*』')
TITLE = re.compile(r'^\s*(#+\s*)?第\s*[0-9零一二三四五六七八九十百千]+\s*章')
BREAK = re.compile(r'^\s*([*＊\-—_·]\s*){3,}$')
BARE = re.compile(r'^\s*[“「『][^”」』]*[”」』]\s*$')
NUM = re.compile(r'\d+(?:\.\d+)?\s*(?:万|千|百|元|块|个|人|次|天|岁|%|点|分钟|小时)|[一二三四五六七八九十百千万两]+(?:万|千|百)?(?:元|块|个|人|次|天|岁)|[一二三四五六七八九十两]+(?:万|千|百)')


def load(p):
    ls = open(p, encoding='utf-8').read().split('\n')
    return [l for i, l in enumerate(ls) if not (i < 3 and TITLE.match(l)) and not BREAK.match(l)]


def sents(t):
    return [x.strip() for x in re.findall(r'[^。！？…\n]+[。！？…]*', t) if x.strip()]


def run(path, long_n, comma_n):
    lines = load(path)
    body = '\n'.join(lines)
    n = 0
    ss = sents(body)
    longs = [s for s in ss if len(re.sub(r'\s', '', s)) > long_n]
    print(f'【长句】超过{long_n}字：{len(longs)}句')
    for s in longs[:12]:
        print(f'  · {len(s)}字｜{s[:24]}…')
    n += len(longs)
    heavy = [s for s in ss if s.count('，') >= comma_n]
    print(f'【逗号堆叠】一句里逗号≥{comma_n}：{len(heavy)}句')
    for s in heavy[:8]:
        print(f'  · {s.count("，")}个逗号｜{s[:24]}…')
    n += len(heavy)
    pron = []
    for i, ln in enumerate(lines, 1):
        t = DLG.sub('', ln)
        if t.count('他') >= 4 or (t.count('他') >= 2 and t.count('她') >= 2):
            pron.append((i, t.strip()[:20]))
    print(f'【代词堆叠】同段「他」≥4，或「他」「她」各≥2：{len(pron)}段（人称不清的高发处，请核对指代）')
    for i, t in pron[:8]:
        print(f'  · 第{i}行｜{t}…')
    n += len(pron)
    run_, start, bad = 0, 0, []
    for i, ln in enumerate(lines, 1):
        if BARE.match(ln):
            if run_ == 0:
                start = i
            run_ += 1
        else:
            if run_ >= 4:
                bad.append((start, run_))
            run_ = 0
    if run_ >= 4:
        bad.append((start, run_))
    print(f'【对话无标签】连续≥4行纯台词：{len(bad)}处（谁在说话可能分不清）')
    for st, k in bad[:8]:
        print(f'  · 第{st}行起连续{k}行')
    n += len(bad)
    nums = []
    for m in NUM.finditer(body):
        a, b = max(0, m.start() - 8), min(len(body), m.end() + 4)
        nums.append(body[a:b].replace('\n', ' '))
    print(f'【数字清单·机检比对】共{len(nums)}处（全量输出，供 verify.py 与账本比对）')
    for x in nums:
        print('  ·', x)
    print(f'【汇总】难读线索{n}处（只说明哪里难读，不说明看得懂；命中处按模块T改句子，不改事件）')


def main(a):
    if not a or a[0].startswith('--'):
        return print(__doc__)
    long_n = int(a[a.index('--long') + 1]) if '--long' in a else 40
    comma_n = int(a[a.index('--commas') + 1]) if '--commas' in a else 5
    run(a[0], long_n, comma_n)


if __name__ == '__main__':
    main(sys.argv[1:])
