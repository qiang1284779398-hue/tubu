#!/usr/bin/env python3
"""tools/family.py  S.4 意象家族机检 ＋ 硬线9 视点句长机检。只用标准库。
用法：
  python3 tools/family.py family ch1.md ch2.md ...        按族统计，报批内与跨章超限
  python3 tools/family.py voice A.md B.md                 两视点叙述句长中位差、短句占比差
"""
import sys, re, statistics

DLG = re.compile(r'“[^”]*”|「[^」]*」|『[^』]*』')
TITLE = re.compile(r'^\s*(#+\s*)?第\s*[0-9零一二三四五六七八九十百千]+\s*章')

FAM = {
 '干脆类': ['干瓦','干叶','干纸','浆糊','薄霜','纸屑','干壳','枯','脆','起毛','发涩'],
 '湿水类': ['湿','水','潮','泡','渗','滴'],
 '铁冷类': ['铁','铜','钉','冷','硬','沉'],
 '光火类': ['灯','火','光','亮','灭'],
 '血色类': ['血','红','黑','青'],
 '土尘类': ['沙','泥','灰','尘','土'],
 '木绳类': ['木','绳','缆','板','桩'],
 '骨肉类': ['骨','肉','肋','皮'],
 '声味类': ['响','声','味','香','腥'],
}

def body(path):
    ls=open(path,encoding='utf-8').read().split('\n')
    return '\n'.join(l for i,l in enumerate(ls) if not (i<3 and TITLE.match(l)))

def narr(text):
    return DLG.sub('', text)

def sents(t):
    return [re.sub(r'\s','',x) for x in re.findall(r'[^。！？…\n]+[。！？…]*', t) if re.sub(r'\s','',x)]

VEH = re.compile(r'(?:像|仿佛|如同|宛如|好似|犹如)([^，。！？；\n]{1,8})')

def similes(t):
    return [m.group(1) for m in VEH.finditer(t)]

def family(paths):
    rows={}
    for p in paths:
        t=narr(body(p)); ch=re.search(r'ch0*(\d+)',p)
        n=int(ch.group(1)) if ch else 0
        vs=similes(t)
        per={}
        for v in vs:
            fam='其他'
            for f,words in FAM.items():
                if any(w in v for w in words): fam=f; break
            per[fam]=per.get(fam,0)+1
        for fam,c in per.items():
            rows.setdefault(fam,[]).append((n,c))
    bad=[]; tot=0
    for fam in sorted(rows):
        v=sorted(rows[fam]); tot+=sum(c for _,c in v)
        per=sum(c for _,c in v)
        hit=[]
        if len(v)>=2 and sum(1 for _,c in v if c>0)>=2: hit.append('批内≥2章')
        if per>=3: hit.append('累计≥3次')
        line=f'{fam}：{per}次｜' + '、'.join(f'ch{n:04d}×{c}' for n,c in v)
        if hit: line+='  ※'+'＋'.join(hit); bad.append(fam)
        print('  '+line)
    print(f'【家族】共 {tot} 次命中；超限族：{("、".join(bad) if bad else "无")}')

def voice(a,b):
    for p in (a,b):
        s=sents(narr(body(p)))
        m=statistics.median(len(x) for x in s)
        short=sum(1 for x in s if len(x)<=10)/max(1,len(s))*100
        print(f'  {p}：叙述句{len(s)}句｜中位{m:.0f}｜≤10字{short:.0f}%')
    sa=sents(narr(body(a))); sb=sents(narr(body(b)))
    ma=statistics.median(len(x) for x in sa); mb=statistics.median(len(x) for x in sb)
    ha=sum(1 for x in sa if len(x)<=10)/max(1,len(sa))*100
    hb=sum(1 for x in sb if len(x)<=10)/max(1,len(sb))*100
    d1=abs(ma-mb); d2=abs(ha-hb)
    ok = d1>=5 or d2>=20
    print(f'【区分度】中位差 {d1:.0f}（需≥5）｜短句占比差 {d2:.0f}（需≥20）｜判定：{"通过" if ok else "不通过"}')

if __name__=='__main__':
    if len(sys.argv)<3: print(__doc__); sys.exit(1)
    if sys.argv[1]=='family': family(sys.argv[2:])
    elif sys.argv[1]=='voice': voice(sys.argv[2],sys.argv[3])
