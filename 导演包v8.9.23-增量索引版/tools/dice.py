#!/usr/bin/env python3
"""tools/dice.py  扰动骰（模块N.10）。用系统真随机数，只用标准库。
用法：
  python3 tools/dice.py roll 1d12 [--note "ch0123 决策点2"]   掷骰并追加记录到 log/骰.md
  python3 tools/dice.py check U [--note ...]                    掷d100，≤U 触发（U＝意外度0-100）
"""
import sys, re, secrets, datetime, os

def log(line):
    os.makedirs('log', exist_ok=True)
    with open('log/骰.md', 'a', encoding='utf-8') as f:
        f.write(datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S') + '｜' + line + '\n')

def main(a):
    if len(a) < 2:
        return print(__doc__)
    note = a[a.index('--note') + 1] if '--note' in a else ''
    if a[0] == 'roll':
        m = re.fullmatch(r'(\d+)d(\d+)', a[1])
        if not m or int(m.group(1)) < 1 or int(m.group(2)) < 2:
            return print(__doc__)
        n, s = int(m.group(1)), int(m.group(2))
        rs = [secrets.randbelow(s) + 1 for _ in range(n)]
        print(' '.join(map(str, rs)) if n > 1 else rs[0])
        log(f'{a[1]}＝{rs}｜{note}')
    elif a[0] == 'check':
        u = int(a[1]); r = secrets.randbelow(100) + 1
        print(f'd100={r} 意外度{u}：' + ('触发' if r <= u else '不触发'))
        log(f'd100＝{r}｜意外度{u}｜{"触发" if r <= u else "不触发"}｜{note}')
    else:
        print(__doc__)

if __name__ == '__main__':
    main(sys.argv[1:])
