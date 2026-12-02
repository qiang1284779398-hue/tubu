#!/usr/bin/env python3
"""tools/calc.py  第4节验算 + 模块L卷表。只用标准库。
用法：
  python3 tools/calc.py N s [--serial] [--group K] [--villain C] [--table]
     N 当前弧章数；s 爽感强度0-100；--serial 连载；--group K 开写前声明的群像(K=视点人数)；
     --villain C 对手兑现章（算戏份章数K）；--table 打印逐章cap
  python3 tools/calc.py split TOTAL [VOL]
     TOTAL 总章数；VOL 卷长，默认50
"""
import sys, math
from fractions import Fraction


def rnd(x):  # 四舍五入，.5 远离0
    x = Fraction(x)
    if x >= 0:
        return int(math.floor(x + Fraction(1, 2)))
    return -int(math.floor(-x + Fraction(1, 2)))


def cdiv(a, b):
    return -(-a // b)


def calc(N, s, serial=False, group=None):
    s = Fraction(s)
    rho = Fraction(3, 10) + (s / 50) * Fraction(7, 10) if s <= 50 else 1 + (s - 50) / 50
    D = rnd(4 - s / 50)
    cap = {1: 0}
    for c in range(2, N + 1):
        lo, hi = max(1, c - D), min(c - 1, N - 2)
        cap[c] = min(2, max(0, hi - lo + 1))
    p_upper = sum(cap.values())
    rho_eff = min(rho, Fraction(p_upper, N))
    p_raw = rnd(N * rho_eff)
    main_cap = min(8, cdiv(N, 4))
    cands = []
    if group:
        cands.append(min(cdiv(N, 3), 2 + group))
    if serial:
        cands.append(min(5, cdiv(N, 3)))
    threads = min(cands) if cands else min(3, cdiv(N, 3))
    if N <= 10:
        no_new = (4 * N) // 10
    elif N <= 20:
        no_new = N // 2
    else:
        no_new = (65 * N) // 100
    w = max(2, cdiv(15 * N, 100))
    return dict(N=N, s=s, rho=rho, D=D, cap=cap, P_upper=p_upper, rho_eff=rho_eff,
                P_raw=p_raw, clamped=(rho_eff < rho), main_cap=main_cap,
                light=max(0, p_raw - main_cap), threads=threads, no_new=no_new,
                win_start=N - w + 1, win_end=N, win_len=w, check_from=cdiv(N, 2),
                first_by=max(2, cdiv(25 * N, 100)), breath_max=N // 10,
                emo_every=cdiv(N, 8))


def show(r, villain=None, table=False):
    f = lambda x: f"{float(x):.3f}"
    print(f"N={r['N']} s={int(r['s'])}")
    print(f"rho={f(r['rho'])}  D={r['D']}  P_upper={r['P_upper']}  rho_eff={f(r['rho_eff'])}  P_raw={r['P_raw']}")
    print("密度钳位：" + (f"爽感钳位：请求ρ{f(r['rho'])}→有效ρ{f(r['rho_eff'])}" if r['clamped'] else "无"))
    print(f"P={r['P_raw']}  主压力上限={r['main_cap']}  （主≤{r['main_cap']}，轻≥{r['light']}）")
    print(f"线程上限={r['threads']}  禁新主线：第{r['no_new']}章后  纯回收窗：第{r['win_start']}–{r['win_end']}章（{r['win_len']}章）")
    print(f"收束检查起始章={r['check_from']}  第一笔兑现最晚章={r['first_by']}  呼吸章上限={r['breath_max']}  情感线间隔=每{r['emo_every']}章")
    if villain:
        k0 = max(3, cdiv(villain, 6))
        k = min(villain - 1, k0)
        print(f"反派戏份章数K={k}" + ("  ※被钳低，须写「诊断：反派戏份不足」" if k < k0 else ""))
    if table:
        print("逐章cap：" + " ".join(f"{c}:{v}" for c, v in r['cap'].items()))


def split(total, vol=50):
    V = cdiv(total, vol)
    print(f"总章数={total} 卷长={vol} 总卷数V={V}")
    nxt = cdiv(8 * V, 10)
    tail = max(2, cdiv(V, 10))
    print(f"禁新全书级线：自第{nxt}卷起；终局回收卷：第{V - tail + 1}–{V}卷（{tail}卷）")
    print(f"全书级线同时活跃上限={min(4, cdiv(V, 3))}")
    for v in range(1, V + 1):
        a, b = (v - 1) * vol + 1, min(v * vol, total)
        print(f"第{v:02d}卷 第{a}–{b}章（{b - a + 1}章）")


def main(a):
    if len(a) >= 2 and a[0] == "split":
        return split(int(a[1]), int(a[2]) if len(a) > 2 else 50)
    if len(a) < 2:
        return print(__doc__)
    N, s = int(a[0]), int(a[1])
    serial = "--serial" in a
    group = int(a[a.index("--group") + 1]) if "--group" in a else None
    villain = int(a[a.index("--villain") + 1]) if "--villain" in a else None
    show(calc(N, s, serial, group), villain, "--table" in a)


if __name__ == "__main__":
    main(sys.argv[1:])
