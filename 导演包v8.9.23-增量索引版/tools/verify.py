#!/usr/bin/env python3
"""tools/verify.py  工作区体检与诊断包。只用标准库。
用法：
  python3 tools/verify.py state [--root DIR] [--floor L]   体检（章号连续、字数、账本、RESUME、草稿、锁校验、复读、道具链、门禁记录、钱账、真值关系、锚句签名、代价地板）
  python3 tools/verify.py gate  [--root DIR] [--floor L]   生成门禁记录 log/门禁_chNNNN.md（硬线 14、15；脚本生成，执行者手写无效）
  python3 tools/verify.py diag  [--root DIR] [--floor L]   诊断包（≤70行，可整段贴给人排错）
root 缺省：当前目录；若无 state/，则取 novel/*/ 下第一个。
"""
import sys, re, os, glob, hashlib, platform

def find_root(a):
    if '--root' in a:
        return a[a.index('--root') + 1]
    if os.path.isdir('state'):
        return '.'
    c = sorted(glob.glob('novel/*/'))
    return c[0] if c else '.'

def rd(p):
    try:
        return open(p, encoding='utf-8').read()
    except Exception:
        return None

TITLE = re.compile(r'^\s*(#+\s*)?第\s*0*(\d+)\s*章')
BREAK = re.compile(r'^\s*([*＊\-—_·]\s*){3,}$')

def body_of(text):
    ls = text.split('\n')
    out = [l for i, l in enumerate(ls) if not (i < 3 and TITLE.match(l)) and not BREAK.match(l)]
    return '\n'.join(out)

def nchars(t):
    return len(re.sub(r'\s', '', t))

AMT = re.compile(r'(\d+(?:\.\d+)?|[一二三四五六七八九十百千万两]+)\s*(万)?\s*(元|块|蚊)')
CND = {'零': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}


def cn2num(s):
    if s is None:
        return None
    s = s.strip()
    if re.fullmatch(r'\d+(?:\.\d+)?', s):
        return float(s)
    s = re.sub(r'(万)([一二三四五六七八九两])(?![十百千万])', r'\1\2千', s)
    s = re.sub(r'(千)([一二三四五六七八九两])(?![十百千万])', r'\1\2百', s)
    s = re.sub(r'(百)([一二三四五六七八九两])(?![十百千万])', r'\1\2十', s)
    total, cur, seen = 0.0, 0.0, False
    for ch in s:
        if ch in CND:
            cur = CND[ch]
            seen = True
        elif ch == '十':
            total += (cur if seen else 1) * 10
            cur, seen = 0.0, False
        elif ch == '百':
            total += (cur if seen else 1) * 100
            cur, seen = 0.0, False
        elif ch == '千':
            total += (cur if seen else 1) * 1000
            cur, seen = 0.0, False
        elif ch == '万':
            total = (total + cur) * 10000
            cur, seen = 0.0, False
        else:
            return None
    return total + cur


def amounts(text):
    out = []
    for m in AMT.finditer(text):
        v = cn2num(m.group(1))
        if v is None:
            continue
        if m.group(2):
            v *= 10000
        out.append(v)
    return out

def shingles(t, n=5):
    t = re.sub(r'\s|[，。！？、；：“”「」『』（）…—]', '', t)
    return {t[i:i + n] for i in range(max(0, len(t) - n + 1))}

def chapters(root):
    items = []
    for p in sorted(glob.glob(os.path.join(root, 'chapters', 'vol*', 'ch*.md'))):
        m = re.search(r'ch(\d+)\.md$', p)
        if m:
            items.append((int(m.group(1)), p))
    return items

def run(root, floor):
    res = []  # (ok, 文字)
    def add(ok, msg):
        res.append((ok, msg))
    chs = chapters(root)
    if not chs:
        add(False, '没有任何已发章（chapters/volVV/chNNNN.md）')
        return res, chs
    nums = [n for n, _ in chs]
    dup = {n for n in nums if nums.count(n) > 1}
    gaps = [n for n in range(nums[0], nums[-1] + 1) if n not in nums]
    add(not dup and not gaps and nums[0] == 1,
        f'章号：{nums[0]}–{nums[-1]}，共{len(nums)}章' + (f'；缺{gaps[:8]}' if gaps else '') + (f'；重号{sorted(dup)}' if dup else '') + ('' if nums[0] == 1 else '；起点不是第1章'))
    texts = {}
    bad_title, short = [], []
    for n, p in chs:
        t = rd(p) or ''
        texts[n] = t
        m = TITLE.match(t.split('\n')[0]) if t else None
        if not m or int(m.group(2)) != n:
            bad_title.append(n)
        c = nchars(body_of(t))
        if floor and c < 0.8 * floor:
            short.append((n, c))
    add(not bad_title, '章标题与章号一致' + (f'；不一致：{bad_title[:8]}' if bad_title else ''))
    if floor:
        add(not short, f'字数≥0.8×{floor}' + (f'；不足：{short[:8]}' if short else ''))
    last = nums[-1]
    # 梗概
    sm = ''.join(rd(p) or '' for p in glob.glob(os.path.join(root, 'summary', 'vol*.md')))
    miss = [n for n in nums if f'ch{n:04d}' not in sm]
    add(not miss, 'summary 每章有一行' + (f'；缺：{miss[:8]}' if miss else ''))
    # 章账
    zz = rd(os.path.join(root, 'ledger', '状态与墓碑.md')) or ''
    miss = [n for n in nums if f'ch{n:04d}' not in zz]
    add(bool(zz) and not miss, '状态与墓碑每章有一行' + ('；ledger/状态与墓碑.md 缺失' if not zz else (f'；缺：{miss[:8]}' if miss else '')))
    # RESUME
    rs = rd(os.path.join(root, 'state', 'RESUME.md'))
    if rs is None:
        add(False, 'state/RESUME.md 缺失')
    else:
        nums_in = [int(x) for tup in re.findall(r'ch0*(\d+)|第\s*0*(\d+)\s*章', rs) for x in tup if x]
        add(last in nums_in, f'RESUME 提到最后已发章（第{last}章）' + ('' if last in nums_in else f'；RESUME 里出现的章号：{sorted(set(nums_in))[:6]}'))
    # 草稿
    left = [n for n in nums if os.path.exists(os.path.join(root, 'draft', f'ch{n:04d}.md'))]
    add(not left, 'draft/ 无已发章遗留' + (f'；遗留：{left[:8]}' if left else ''))
    # 锁校验
    ctl = rd(os.path.join(root, 'state', 'CONTROL.md')) or ''
    locks = re.findall(r'(plan/arc\d+/计划块\.md)\s*[｜|]\s*(?:sha256[:：]?\s*)?([0-9a-f]{64})', ctl)
    if not locks:
        add(True, '锁校验：CONTROL.md 未记录校验值（无校验，跳过）')
    for f, h in locks:
        d = open(os.path.join(root, f), 'rb').read() if os.path.exists(os.path.join(root, f)) else None
        ok = d is not None and hashlib.sha256(d).hexdigest() == h
        add(ok, f'锁校验 {f}' + ('' if ok else '：不一致或文件缺失'))
    # 复读
    flags = []
    for a, b in zip(nums, nums[1:]):
        if b - a != 1:
            continue
        sa, sb = shingles(body_of(texts[a])), shingles(body_of(texts[b]))
        j = len(sa & sb) / max(1, len(sa | sb))
        fa = re.sub(r'\s', '', body_of(texts[a]))[:30]
        fb = re.sub(r'\s', '', body_of(texts[b]))[:30]
        if j > 0.25 or (fa and fa == fb):
            flags.append((a, b, round(j, 2)))
    add(not flags, '相邻章无疑似复读' + (f'；疑似：{flags[:5]}（相似度>0.25或章首相同）' if flags else ''))
    # 道具链
    items = {}
    bad_fmt, chain = [], []
    for ln in zz.split('\n'):
        if ln.startswith('[道]'):
            f = [x.strip() for x in re.split(r'[｜|]', ln[3:].strip())]
            if len(f) < 7:
                bad_fmt.append(ln[:40]); continue
            mc = re.match(r'ch0*(\d+)', f[0])
            if not mc:
                bad_fmt.append(ln[:40]); continue
            n = int(mc.group(1))
            name, holder, pos, form, qty, ruin = f[1], f[2], f[3], f[4], f[5], f[6]
            act = f[7] if len(f) > 7 else ''
            items.setdefault(name, []).append((n, holder, pos, form, qty, ruin, act))
    for name, rows in items.items():
        rows.sort()
        for p, q in zip(rows, rows[1:]):
            gone = re.search(r'毁|烧|碎|撕|灰|沉|耗尽|是$', p[5]) and not re.search(r'^(无|否|—|-|)$', p[5])
            if gone and re.search(r'^(无|否|—|-|)$', q[5]) and not re.search(r'修|复原|重做|另取', q[6]):
                chain.append(f'{name}：ch{p[0]:04d}已毁损，ch{q[0]:04d}又出现且无修复动作')
            for i, lab in ((1, '持有者'), (2, '位置'), (3, '形态'), (4, '数量/容器')):
                if p[i] != q[i] and not q[6]:
                    chain.append(f'{name}：ch{p[0]:04d}→ch{q[0]:04d} {lab}变了但「动作」为空')
                    break
    add(not bad_fmt and not chain, f'关键道具状态链（[道]行共{sum(len(v) for v in items.values())}条）' +
        (f'；格式不全：{bad_fmt[:3]}' if bad_fmt else '') + (f'；断链：{chain[:5]}' if chain else ''))
    # 集合链：[集] chNNNN｜集合名｜成员数｜成员或范围｜变动
    sets = {}
    for ln in zz.split('\n'):
        if ln.startswith('[集]'):
            f = [x.strip() for x in re.split(r'[｜|]', ln[3:].strip())]
            mc = re.match(r'ch0*(\d+)', f[0]) if f else None
            if mc and len(f) >= 3:
                sets.setdefault(f[1], []).append((int(mc.group(1)), f[2], f[4] if len(f) > 4 else ''))
    sbad = []
    for name, rows in sets.items():
        rows.sort()
        for p, q in zip(rows, rows[1:]):
            if p[1] != q[1] and not q[2]:
                sbad.append(f'{name}：ch{p[0]:04d}成员数{p[1]}→ch{q[0]:04d}{q[1]}，「变动」为空')
    add(not sbad, f'集合链（名单、人数、序号；[集]行共{sum(len(v) for v in sets.values())}条）' + (f'；断链：{sbad[:4]}' if sbad else ''))
    # 跨章重复对白：相邻3章内，同一句≥6字的对白出现在两章
    dl = {}
    for n in nums:
        dl[n] = {re.sub(r'[“”。？！，、…\s]', '', m) for m in re.findall(r'“([^”]{6,})”', texts[n])}
    dup = []
    for i, a in enumerate(nums):
        for b in nums[i + 1:i + 4]:
            for x in dl[a] & dl[b]:
                if len(x) >= 6:
                    dup.append(f'ch{a:04d}/ch{b:04d}「{x[:14]}」')
    add(not dup, '相邻章无重复对白' + (f'；重复：{dup[:4]}' if dup else ''))
    # 首环
    # 钱账机检（U.4，硬线 15）：余额链重算 + 正文金额双向比对 + 同章同向总数断言
    mz = rd(os.path.join(root, 'ledger', '钱账.md'))
    if mz is not None:
        from collections import Counter
        qrows, mfail = [], []
        for ln in mz.split('\n'):
            mm = re.search(r'ch(\d{4})', ln)
            if '｜' not in ln or not mm:
                continue
            fs = [x.strip() for x in ln.split('｜')]
            di = next((i for i, x in enumerate(fs) if x in ('进', '出')), None)
            if di is None or di + 3 >= len(fs):
                continue
            v = cn2num(re.sub(r'[^\d一二三四五六七八九十百千万两.]', '', fs[di + 1]))
            bal = cn2num(re.sub(r'[^\d一二三四五六七八九十百千万两.]', '', fs[di + 3]))
            if v is None:
                continue
            qrows.append((int(mm.group(1)), fs[di], v, bal))
        runbal, by_ch = 0.0, {}
        for n, d, v, bal in qrows:
            runbal += v if d == '进' else -v
            by_ch.setdefault(n, []).append((d, v))
            if bal is not None and abs(bal - runbal) > 0.01:
                mfail.append(f'ch{n:04d}余额链断：账面{bal}≠重算{runbal}')
        for n, p in chs:
            ta = amounts(body_of(texts[n]))
            la = [v for _d, v in by_ch.get(n, [])]
            ct, cl = Counter(ta), Counter(la)
            for v in (ct - cl):
                mfail.append(f'ch{n:04d}正文金额{v}无钱账行')
            for v in (cl - ct):
                mfail.append(f'ch{n:04d}钱账金额{v}未见正文')
            for tm in re.finditer(r'(?:一共|合计|总共|共计)[^。！？\n]{0,14}', body_of(texts[n])):
                tv = amounts(tm.group(0))
                if not tv:
                    m2 = re.search(r'(\d+(?:\.\d+)?万|[一二三四五六七八九十百千万两]+)', tm.group(0)[2:])
                    if m2:
                        tk = m2.group(1)
                        vv = float(tk[:-1]) * 10000 if tk.endswith('万') and tk[:-1].replace('.', '').isdigit() else cn2num(tk)
                        if vv is not None:
                            tv = [vv]
                if not tv:
                    continue
                ds = {d for d, _v in by_ch.get(n, [])}
                if len(ds) == 1 and len(by_ch.get(n, [])) >= 2:
                    s = sum(v for _d, v in by_ch[n])
                    if abs(s - tv[0]) > 0.01:
                        mfail.append(f'ch{n:04d}总数句{tv[0]}≠账面分项和{s}')
        add(not mfail, f'钱账机检（{len(qrows)}行）' + (f'；{"；".join(mfail[:6])}' if mfail else ''))
    # 真值关系断言（bible/12_真值表.md，硬线 15）：登记值自洽 + 同段共现验算
    zt = rd(os.path.join(root, 'bible', '12_真值表.md'))
    if zt is not None:
        vals, rels, zfail = {}, [], []
        for ln in zt.split('\n'):
            if '｜' not in ln:
                continue
            fs = [x.strip() for x in ln.split('｜')]
            if len(fs) >= 2 and fs[0] and fs[0] != '量名':
                v = cn2num(re.sub(r'[^\d一二三四五六七八九十百千万两.]', '', fs[1]))
                if v is not None:
                    vals[fs[0]] = v
            if len(fs) >= 4 and ('＝' in fs[3] or '=' in fs[3]):
                rp = re.split(r'[＝=]', fs[3])
                if len(rp) == 2:
                    facs = [x.strip() for x in re.split(r'[×*]', rp[1])]
                    if len(facs) == 2:
                        rels.append((rp[0].strip(), facs))
        def approx(a, b):
            return abs(a - b) <= max(1.0, abs(b) * 0.01)
        for lhs, facs in rels:
            if lhs in vals and all(f in vals for f in facs) and not approx(vals[facs[0]] * vals[facs[1]], vals[lhs]):
                zfail.append(f'真值表自相矛盾：{lhs}登记{vals[lhs]}≠{facs[0]}×{facs[1]}={vals[facs[0]] * vals[facs[1]]}')
        def pnums(para):
            out = []
            for m in re.finditer(r'\d+(?:\.\d+)?万|[一二三四五六七八九十百千万两]+|\d+(?:\.\d+)?', para):
                tk = m.group(0)
                if tk.endswith('万') and tk[:-1].replace('.', '').isdigit():
                    out.append(float(tk[:-1]) * 10000)
                else:
                    v = cn2num(tk)
                    if v is not None:
                        out.append(v)
            return out
        for n, p in chs:
            paras = [x for x in re.split(r'\n\s*\n', body_of(texts[n])) if x.strip()]
            wins = ['\n'.join(paras[i:i + 3]) for i in range(len(paras))]
            for w in wins:
                ns = pnums(w)
                for lhs, facs in rels:
                    if not all(f in vals for f in facs):
                        continue
                    f1, f2 = vals[facs[0]], vals[facs[1]]
                    if any(approx(x, f1) for x in ns) and any(approx(x, f2) for x in ns):
                        exp = f1 * f2
                        for x in ns:
                            if x >= 0.5 * exp and not approx(x, exp) and not approx(x, f1) and not approx(x, f2):
                                msg = f'ch{n:04d}疑似总价不符：{x}（应为{facs[0]}×{facs[1]}={exp}）'
                                if msg not in zfail:
                                    zfail.append(msg)
        add(not zfail, f'真值关系断言（{len(rels)}条）' + (f'；{"；".join(zfail[:5])}' if zfail else ''))
    # 锚句句式签名查重（出门闸机检形态，硬线 15）
    SIGK = set('被在上把了着向从给让朝往')
    def sig(a):
        return ''.join(c for c in a if c in SIGK)
    anch_all, run3 = [], []
    for pf in glob.glob(os.path.join(root, 'plan', '**', '*.md'), recursive=True):
        aa = re.findall(r'锚句：([^｜\n]+)', rd(pf) or '')
        anch_all += aa
        ss = [sig(a) for a in aa]
        r = 1
        for i in range(1, len(ss) + 1):
            if i < len(ss) and ss[i] and ss[i] == ss[i - 1]:
                r += 1
            else:
                if i >= 1 and ss[i - 1] and r >= 3:
                    run3.append(ss[i - 1])
                r = 1
    if anch_all:
        from collections import Counter
        sc = Counter(sig(a) for a in anch_all)
        cap = max(2, -(-len(anch_all) // 10))
        over = [(k, v) for k, v in sc.items() if k and v > cap]
        add(not over and not run3, f'锚句句式签名（{len(anch_all)}条，上限{cap}）' + (f'；超占比：{over[:4]}' if over else '') + (f'；连续同签名：{run3[:3]}' if run3 else ''))
    # 代价地板（第 9 节机检形态）：近 5 章须有持续/复利代价登记
    dz = rd(os.path.join(root, 'ledger', '代价.md'))
    if dz is not None and chs:
        win = list(range(max(1, nums[-1] - 4), nums[-1] + 1))
        hit = [ln for ln in dz.split('\n') if ('持续' in ln or '复利' in ln) and any((f'ch{n:04d}' in ln or re.search(rf'第\s*{n}\s*章', ln)) for n in win)]
        add(bool(hit), f'代价地板（近5章持续/复利代价登记{len(hit)}条）')
    # 人脉账/红利账引用章断言（U.4）：账行所引章号必须真实存在
    for fn in ('人脉账.md', '红利.md'):
        bk = rd(os.path.join(root, 'ledger', fn))
        if bk is not None:
            refs = [int(x) for x in re.findall(r'ch(\d{4})', bk)]
            bad = [x for x in refs if x not in nums]
            add(not bad, f'{fn}引用章（{len(refs)}处）' + (f'；不存在的章：{bad[:6]}' if bad else ''))
    # 门禁记录（硬线 14、15）：每个已发章须有脚本生成的 log/门禁_chNNNN.md（或 gate_/menjin_），四行「步数账」「感知」「机检」「附录1」齐全且机检未过＝0
    mg = re.search(r'门禁起始章[：:＝=]\s*(\d+)', ctl)
    g0 = int(mg.group(1)) if mg else 1
    envt = rd(os.path.join(root, 'state', 'ENV.md')) or ''
    has_c7 = bool(re.search(r'C7\s*[：:＝=]\s*可', envt))
    gmiss, gbad, g7 = [], [], []
    for n in nums:
        if n < g0:
            continue
        fs = [f for f in glob.glob(os.path.join(root, 'log', f'*ch{n:04d}*'))
              if any(k in os.path.basename(f).lower() for k in ('门禁', 'gate', 'menjin'))]
        if not fs:
            gmiss.append(n)
            continue
        g = rd(fs[0]) or ''
        lost = [k for k in ('步数账', '感知', '机检', '附录1') if not re.search(k + r'\s*[：:＝=]\s*\S', g)]
        if lost:
            gbad.append(f'ch{n:04d}缺{"/".join(lost)}')
        elif not re.search(r'未过\s*0\s*项', g):
            gbad.append(f'ch{n:04d}机检未过≠0')
    add(not gmiss and not gbad and not g7,
        f'门禁记录（硬线 14、15；起始章{g0}；须脚本生成）' +
        (f'；缺文件：{gmiss[:8]}' if gmiss else '') + (f'；字段不全：{gbad[:5]}' if gbad else '') +
        '')
    emp = [f for f in ('bible/02_规则册.md', 'bible/04_人物册.md', 'bible/05_声音圣经.md') if not (rd(os.path.join(root, f)) or '').strip()]
    add(not emp, '首环关键文件非空' + (f'；空或缺：{emp}' if emp else ''))
    return res, chs

def cmd_state(root, floor):
    res, _ = run(root, floor)
    for ok, m in res:
        print(('✓ ' if ok else '✗ ') + m)
    p = sum(1 for ok, _ in res if ok)
    print(f'【体检】通过 {p}/{len(res)}' + ('' if p == len(res) else '　→ 先修✗项再写下一章'))
    return p == len(res)

def tail(p, n):
    t = rd(p)
    return [] if not t else [l for l in t.split('\n') if l.strip()][-n:]

def cmd_diag(root, floor):
    print('【诊断包】')
    print(f'环境：python {platform.python_version()}｜root={os.path.abspath(root)}')
    for l in tail(os.path.join(root, 'state', 'ENV.md'), 12):
        print('ENV｜' + l[:100])
    for l in (rd(os.path.join(root, 'state', 'CONTROL.md')) or '').split('\n')[:10]:
        if l.strip():
            print('CONTROL｜' + l[:100])
    chs = chapters(root)
    print(f'已发章：{len(chs)}')
    for n, p in chs[-6:]:
        t = rd(p) or ''
        b = body_of(t)
        print(f'  ch{n:04d} 字数{nchars(b)} 首句：{re.sub(chr(10), "", b.strip())[:28]}')
    for lab, f, k in (('RESUME', 'state/RESUME.md', 8), ('故障', 'log/故障.md', 8), ('偏差', 'ledger/偏差.md', 6), ('状态账尾', 'ledger/状态与墓碑.md', 8)):
        ls = tail(os.path.join(root, f), k)
        print(f'{lab}（{f}）' + ('：缺失或空' if not ls else ''))
        for l in ls:
            print('  ' + l[:110])
    print('文件清单：' + '；'.join(f'{d}={len(glob.glob(os.path.join(root, d, "**", "*"), recursive=True))}' for d in ('bible', 'ledger', 'plan', 'chapters', 'summary', 'log', 'draft')))
    print('—— 体检结果 ——')
    cmd_state(root, floor)


PERC2 = re.compile(r'看清|看得清|读出|读到|读懂|认出|辨出|辨认出|瞥见|瞥到|扫到|扫见|瞄到|瞄见|一眼(?:就)?(?:看|认)(?:到|出|清)|(?:写着|印着|刻着|绣着|标着)')
TEXTV2 = re.compile(r'读出|读到|读懂|写着|印着|刻着|绣着|标着')
CLR2 = re.compile(r'看清|看得清')
GR2 = {'轮廓': 0, '大致': 1, '细节': 2, '读字': 3}


def beat_text(root, n):
    pats = [os.path.join(root, 'draft', f'ch{n:04d}.beat.md')]
    pats += glob.glob(os.path.join(root, 'plan', '**', 'beats', '*.md'), recursive=True)
    pats += glob.glob(os.path.join(root, 'draft', '*.beat.md'))
    for p in pats:
        tx = rd(p)
        if tx and (f'ch{n:04d}' in tx or f'第{n}章' in tx):
            return tx
    return ''


def cmd_gate(root, floor):
    """生成门禁记录（硬线 14、15）。四行全部由脚本按断言结果写入。"""
    chs = chapters(root)
    if not chs:
        print('没有任何已发章')
        return False
    os.makedirs(os.path.join(root, 'log'), exist_ok=True)
    pk = rd(os.path.join(root, 'pack', '导演包.md')) or ''
    app_ok = '附录 1' in pk and 'v7.6s' in pk[:300]
    allok = True
    for n, p in chs:
        body = body_of(rd(p) or '')
        bt = beat_text(root, n)
        steps = []
        if '步数账' in bt:
            for ln in bt.split('\n'):
                if '｜' in ln and '→' in ln:
                    m2 = re.search(r'([^｜\n]+)→([^｜\n]+)', ln)
                    if m2:
                        steps.append((m2.group(1), m2.group(2)))
        chain_ok = bool(steps) and all(steps[i][1].strip() == steps[i + 1][0].strip() for i in range(len(steps) - 1))
        regs = []
        for ln in bt.split('\n'):
            if '｜' in ln:
                ps = [x.strip() for x in ln.split('｜')]
                if len(ps) >= 4 and ps[3] in GR2 and ps[0]:
                    regs.append((ps[0], GR2[ps[3]]))
        ph = [s for s in re.split(r'[。！？\n]', body) if PERC2.search(s)]
        bad = 0
        for s in ph:
            need = 3 if TEXTV2.search(s) else (2 if CLR2.search(s) else 1)
            if not any(o in s and g >= need for o, g in regs):
                bad += 1
        items, un = 3, 0
        if not chain_ok:
            un += 1
        if bad:
            un += 1
        if not app_ok:
            un += 1
        if floor:
            items += 1
            if nchars(body) < 0.8 * floor:
                un += 1
        allok = allok and un == 0
        gate = (f'步数账：{"✓ 链条连续" if chain_ok else "✗ 缺步数账或链条断裂"}（{len(steps)}拍）\n'
                f'感知：登记{len(regs)}条，断言通过{len(ph) - bad}，未过{bad}\n'
                f'机检：断言共{items}项，未过{un}项（明细见 verify state）\n'
                f'附录1：速查卡与本包版本{"✓ 一致" if app_ok else "✗ 不一致或缺包"}（v7.6s 生成）\n')
        with open(os.path.join(root, 'log', f'门禁_ch{n:04d}.md'), 'w', encoding='utf-8') as f:
            f.write(gate)
        print(f'ch{n:04d} 门禁已生成：未过{un}项')
    return allok

def main(a):
    if not a or a[0] not in ('state', 'diag', 'gate'):
        return print(__doc__)
    root = find_root(a)
    floor = int(a[a.index('--floor') + 1]) if '--floor' in a else None
    ok = {'state': cmd_state, 'diag': cmd_diag, 'gate': cmd_gate}[a[0]](root, floor)
    sys.exit(0 if ok in (True, None) else 1)

if __name__ == '__main__':
    main(sys.argv[1:])
