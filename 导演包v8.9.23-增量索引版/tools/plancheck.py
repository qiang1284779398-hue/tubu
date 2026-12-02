#!/usr/bin/env python3
"""v8.3 plan-block preflight.
Checks formulas, arc range, first-payoff deadline, main-pressure registration cutoff,
concurrent-thread cap, main/light dependencies, D limits, triads, pointer uniqueness,
row counts, quota caps, supplement syntax, quota accounting, and anchor-skeleton
template detection (v8.9.5: one function-word skeleton dominating the anchor set
means the anchors were template-generated, not written).
It cannot prove semantic feasibility, true prior overdue status, story quality,
causality, or emotional validity; those remain source-rule/ledger checks.
"""
from pathlib import Path
import argparse, importlib.util, re, sys
ROOT=Path(__file__).resolve().parent.parent
spec=importlib.util.spec_from_file_location('v7calc',ROOT/'tools'/'calc.py')
calcmod=importlib.util.module_from_spec(spec); sys.modules[spec.name]=calcmod; spec.loader.exec_module(calcmod)
espec=importlib.util.spec_from_file_location('v89expr',ROOT/'tools'/'expression.py')
exprmod=importlib.util.module_from_spec(espec); sys.modules[espec.name]=exprmod; espec.loader.exec_module(exprmod)

def fields(line): return [x.strip() for x in re.split(r'[｜|]',line.strip())]
def number(x):
    """Parse a whole numeric field; reject stray digits embedded in prose."""
    value=(x or '').strip()
    patterns=(r'[+-]?\d+',r'ch0*(\d+)',r'(?:第\s*)?0*(\d+)\s*章')
    for pattern in patterns:
        m=re.fullmatch(pattern,value,re.I)
        if m:
            return int(m.group(1) if m.lastindex else m.group())
    return None

def extract_rows(text, marker, expected_cols):
    rows=[]; in_table=False
    for line in text.splitlines():
        st=line.strip()
        if st.startswith(marker+'｜') or st.startswith(marker+'|'):
            in_table=True
            c=fields(st)
            if len(c)>1 and c[1] in ('编号','编号（P）','编号/P'): continue
            if len(c)!=expected_cols: rows.append(('BAD',c)); continue
            rows.append(('ROW',c))
        elif in_table and st.startswith(('轻｜','轻|','主｜','主|')):
            continue
        elif in_table and st.startswith(('四、','四｜','四|','诊断：','合计')):
            break
    return rows

def run(path):
    text=Path(path).read_text(encoding='utf-8'); errors=[]; warns=[]
    pm=re.search(r'机器校验参数\s*[：:]\s*N\s*=\s*(-?\d+)\s*[｜|]\s*s\s*=\s*(-?\d+)\s*[｜|]\s*P\s*=\s*(-?\d+)\s*[｜|]\s*弧首章\s*=\s*(-?\d+)\s*[｜|]\s*兑现型\s*=\s*([^｜|\n]+)',text)
    if not pm:
        return ['缺少机器校验参数行：N=...｜s=...｜P=...｜弧首章=...｜兑现型=...'],[],{}
    N,s,P,start=int(pm.group(1)),int(pm.group(2)),int(pm.group(3)),int(pm.group(4)); payoff=pm.group(5).strip()
    if N<1 or N>50 or not 0<=s<=100 or start<1 or P<0:
        return ['当前弧N必须为1–50、弧首章必须≥1、P必须≥0、s必须在0–100'],[],{'N':N,'s':s,'P':P}
    calc_result=calcmod.calc(N,s)
    experience=payoff in ('体验','体验型') or (payoff.startswith('体验型（') and payoff.endswith('）'))
    expected=0 if experience else calc_result['P_raw']
    if P!=expected: errors.append(f'计划填写P={P}，按calc.py(N={N},s={s})应为P={expected}')
    main_raw=extract_rows(text,'主',12); light_raw=extract_rows(text,'轻',7)
    bad=[x for x in main_raw+light_raw if x[0]=='BAD']
    if bad: errors.append('排期表存在列数错误：'+repr(bad[:2]))
    mains=[c for typ,c in main_raw if typ=='ROW']; lights=[c for typ,c in light_raw if typ=='ROW']
    allids=[]; due={}; all_pointers=[]; triad_sequence=[]; anchor_rows=[]
    # Contract names are valid light-row parents as an alternative to a main-pressure ID.
    contracts={}; contract_order=[]
    in_contracts=False
    for line in text.splitlines():
        st=re.sub(r'^#{1,6}\s*','',line.strip())
        if st.startswith('四、契约清单'):
            in_contracts=True; continue
        if in_contracts and st.startswith(('五、','五｜','五|')):
            break
        if in_contracts and ('｜' in st or '|' in st):
            cols=fields(st)
            if len(cols)>=4 and cols[0] not in ('问题','问题名称','契约'):
                contracts[cols[0]]={'planned':number(cols[2]),'latest':number(cols[3])}
                contract_order.append(cols[0])
    if not 3<=len(contract_order)<=5:
        errors.append(f'契约清单应有3–5条，当前{len(contract_order)}条')
    if len(contract_order)!=len(set(contract_order)):
        errors.append('契约清单存在重复名称')
    for name,info in contracts.items():
        planned,latest=info['planned'],info['latest']
        if planned is None or latest is None:
            errors.append(f'契约{name}计划/最晚兑现章必须为数字')
        elif not (start<=planned<=latest<start+N):
            errors.append(f'契约{name}计划/最晚兑现章必须在当前弧范围内且计划≤最晚')
    # Key entities cannot be introduced after the no-new-mainline cutoff.
    in_entities=False
    for line in text.splitlines():
        st=re.sub(r'^#{1,6}\s*','',line.strip())
        if st.startswith('五、封闭实体登记'):
            in_entities=True; continue
        if in_entities and st.startswith(('六、','六｜','六|')):
            break
        if in_entities and ('｜' in st or '|' in st):
            cols=fields(st)
            if len(cols)>=3 and cols[0] not in ('名称','实体名称'):
                entry=number(cols[2])
                if entry is None:
                    errors.append(f'关键实体{cols[0]}入场章必须为数字')
                elif entry<start or entry>=start+N:
                    errors.append(f'关键实体{cols[0]}入场章{entry}不在当前弧范围内')
                elif entry-start+1>calc_result['no_new']:
                    errors.append(f'关键实体{cols[0]}在禁新主线时点后第{entry}章入场')
    main_ids={c[1] for c in mains}
    main_by_id={c[1]:c for c in mains}
    for idx,c in enumerate(mains,1):
        pid=c[1]; allids.append(pid)
        reg,method,delivery,deadline=map(number,c[3:7])
        result,triad,ptr,anchor=c[7],c[8],c[9],c[10]
        triad_parts=[x.strip() for x in re.split(r'[／/|]',triad)]
        valid_faces={'关系','信息','资源','规则','身体','时间'}
        valid_actions={'取用','阻断','交换','揭露','胁迫','让渡','拖延'}
        valid_costs={'一次性','持续性','复利型'}
        if len(triad_parts)!=3 or triad_parts[0] not in valid_faces or triad_parts[1] not in valid_actions or triad_parts[2] not in valid_costs:
            errors.append(f'主行{pid}三元组必须依次为有效施压面／动作类型／代价类型')
        if None in (reg,method,delivery,deadline): errors.append(f'主行{pid}登记/手段/兑现/最迟章必须为数字')
        elif not (reg<=method<delivery<=deadline): errors.append(f'主行{pid}时间顺序须登记≤手段＜兑现≤最迟')
        if None not in (reg,method,delivery,deadline) and any(x<start or x>=start+N for x in (reg,method,delivery,deadline)):
            errors.append(f'主行{pid}时间章号必须落在当前弧{start}–{start+N-1}范围内')
        if not result or not triad: errors.append(f'主行{pid}物理必需结果或三元组为空')
        if len(ptr)>12: errors.append(f'主行{pid}指针超过12字')
        if len(anchor)>40: errors.append(f'主行{pid}锚句超过40字')
        anchor_rows.append((pid,anchor))
        all_pointers.append((pid,ptr))
        triad_sequence.append((pid,tuple(triad_parts)))
        waiver=c[11].strip()
        if waiver not in ('是','否','无','—','-'):
            errors.append(f'主行{pid}豁免延迟字段必须为是/否')
        if method is not None and delivery is not None and waiver not in ('是',) and delivery>method+calc_result['D']:
            errors.append(f'主行{pid}兑现章{delivery}超过手段章+D（{method+calc_result["D"]}），且未声明豁免')
        if not ptr or ptr not in anchor: errors.append(f'主行{pid}指针不是锚句连续子串')
        if delivery is not None: due.setdefault(delivery,[]).append(pid)
        if reg is not None:
            if reg-start+1 > calc_result['no_new']:
                errors.append(f'主行{pid}登记章{reg}晚于禁新主线时点第{start+calc_result["no_new"]-1}章')
    # A pressure remains open from registration through the chapter before its payoff.
    for local_ch in range(1,N+1):
        absolute_ch=start+local_ch-1
        open_ids=[]
        for c in mains:
            reg0,delivery0=number(c[3]),number(c[5])
            if reg0 is not None and delivery0 is not None and reg0<=absolute_ch<delivery0:
                open_ids.append(c[1])
        if len(open_ids)>calc_result['threads']:
            errors.append(f'第{absolute_ch}章同时开放主压力{len(open_ids)}条，超过线程上限{calc_result["threads"]}：'+ '、'.join(open_ids))
    for idx,c in enumerate(lights,1):
        pid=c[1]; allids.append(pid)
        parent,delivery,method,ptr,anchor=c[2],number(c[3]),c[4],c[5],c[6]
        if delivery is None: errors.append(f'轻行{pid}兑现章必须为数字')
        elif delivery<start or delivery>=start+N: errors.append(f'轻行{pid}兑现章{delivery}不在当前弧{start}–{start+N-1}范围内')
        if method not in ('独立锚句','同章依附'): errors.append(f'轻行{pid}命中方式必须是独立锚句/同章依附')
        if len(ptr)>12 or not ptr: errors.append(f'轻行{pid}指针为空或超过12字')
        all_pointers.append((pid,ptr))
        if method=='独立锚句':
            if len(anchor)>40 or not anchor or ptr not in anchor: errors.append(f'轻行{pid}独立锚句不合长度/指针子串要求')
            if anchor: anchor_rows.append((pid,anchor))
        par=main_by_id.get(parent)
        if not par and parent not in contracts:
            errors.append(f'轻行{pid}依附项{parent}既非已登记主压力，也非契约清单项目')
        if par:
            parent_delivery=number(par[5]); parent_method=number(par[4])
            if parent_delivery is not None and delivery is not None and delivery>parent_delivery:
                errors.append(f'轻行{pid}兑现章{delivery}晚于父压力{parent}兑现章{parent_delivery}')
            if method=='同章依附' and parent_delivery!=delivery:
                errors.append(f'轻行{pid}同章依附必须与父行同兑现章')
            if method=='独立锚句' and parent_method is not None and delivery is not None and delivery>parent_method+calc_result['D']:
                errors.append(f'轻行{pid}兑现章{delivery}晚于父行手段章+ D（{parent_method+calc_result["D"]}）')
        if not par and parent in contracts:
            planned=contracts[parent]['planned']
            if planned is None:
                errors.append(f'契约{parent}计划兑现章不是数字，无法验证轻行{pid}')
            elif delivery is not None and delivery>planned:
                errors.append(f'轻行{pid}兑现章{delivery}晚于所依附契约{parent}计划兑现章{planned}')
        if method=='同章依附':
            if not par: errors.append(f'轻行{pid}同章依附必须依附主压力行，不能只依附契约')
            if anchor not in ('无','—','-',''): errors.append(f'轻行{pid}同章依附的独立锚句应写无')
        if delivery is not None: due.setdefault(delivery,[]).append(pid)
    for i in range(len(triad_sequence)-3):
        window=triad_sequence[i:i+4]
        if len({x[1] for x in window})==1:
            errors.append('连续4行主压力三元组完全相同：'+ '、'.join(x[0] for x in window))
    for i,(id_a,ptr_a) in enumerate(all_pointers):
        for id_b,ptr_b in all_pointers[i+1:]:
            if ptr_a and ptr_b and (ptr_a in ptr_b or ptr_b in ptr_a):
                errors.append(f'检索指针存在重复/包含关系：{id_a}={ptr_a}；{id_b}={ptr_b}')
    # v8.9.5 锚句骨架防模板：骨架与表达账共用 expression._skeleton（功能词序列）。
    # 骨架长<2 不成组（单个功能字是自然句法，不构成模板证据）；锚句总数<8 不判。
    # 同一骨架成堆（>=5条且占锚句总数>=1/3）即判定模板化拟制，计划块不得出门。
    if len(anchor_rows)>=8:
        skel_groups={}
        for pid,anchor in anchor_rows:
            skel=exprmod._skeleton(anchor)
            if len(skel)<2: continue
            skel_groups.setdefault(skel,[]).append((pid,anchor))
        if skel_groups:
            top_skel,top_rows=max(skel_groups.items(),key=lambda kv:len(kv[1]))
            share=len(top_rows)/len(anchor_rows)
            if len(top_rows)>=5 and share>=1/3:
                samples='；'.join(f'{pid}「{a}」' for pid,a in top_rows[:3])
                errors.append(f'锚句骨架模板化：骨架「{top_skel}」占{len(top_rows)}/{len(anchor_rows)}条锚句（{share:.0%}），如{samples}；锚句须逐条拟制、混编句式，同一骨架不得成堆')
    if P>0 and due:
        first_payoff=min(due)
        if first_payoff>start+calc_result['first_by']-1:
            errors.append(f'第一笔兑现落在第{first_payoff}章，超过最迟第{start+calc_result["first_by"]-1}章')
    elif P>0:
        errors.append('P>0但未解析到任何兑现行')
    if len(allids)!=len(set(allids)): errors.append('排期表编号重复')
    if len(allids)!=P: errors.append(f'排期行数{len(allids)}≠P={P}')
    if len(mains)>min(8,(N+3)//4): errors.append(f'主行数{len(mains)}超过主压力上限{min(8,(N+3)//4)}')
    if experience and allids: errors.append('体验型计划的排期表应为空（P=0）')
    # Parse quota table: rows must be chapter|main|light|sum|cap|IDs|remark.
    quota=[]; quota_chapters=[]; in_q=False
    for line in text.splitlines():
        st=re.sub(r'^#{1,6}\s*','',line.strip())
        if st.startswith('六、每章配额表'): in_q=True; continue
        if in_q and st.startswith(('七、','七｜','七|')): break
        if in_q and (st.startswith('章号｜') or st.startswith('章号|')): continue
        if in_q and (st.startswith('ch') or re.match(r'^第?\d+章?[｜|]',st)):
            c=fields(st)
            if len(c)!=7:
                errors.append('配额行必须恰好7列（章号｜主｜轻｜合计｜cap｜本章到期行号｜备注）：'+st[:100]); continue
            ch=number(c[0]); a,b,total,cap=map(number,c[1:5]); ids=re.findall(r'P?\d+',c[5],re.I)
            if None in (ch,a,b,total,cap): errors.append('配额行数字字段无效：'+st[:80]); continue
            if min(ch,a,b,total,cap)<0:
                errors.append('配额行章号/数量/cap 不得为负数：'+st[:80]); continue
            if a+b!=total: errors.append(f'配额章{ch}：主{a}+轻{b}≠合计{total}')
            local=ch-start+1
            quota_chapters.append(ch)
            if ch<start or ch>=start+N: errors.append(f'配额章{ch}不在当前弧{start}–{start+N-1}范围内')
            expected_cap=calc_result['cap'].get(local)
            if expected_cap is None: errors.append(f'配额章{ch}没有对应的cap公式项')
            elif cap!=expected_cap: errors.append(f'配额章{ch} cap={cap}，公式应为{expected_cap}')
            if local==1 and total!=0: errors.append('弧首章配额必须为0')
            if total>cap:
                marked=re.findall(r'(?:^|[、,，\s])((?:P)?\d+)(?:补|\(补\)|（补）)',c[5])
                remark_ids=re.findall(r'P?\d+',c[6])
                valid_supplement=(total==cap+1 and len(marked)==1 and marked[0] in remark_ids)
                if not valid_supplement:
                    errors.append(f'配额章{ch}合计{total}>cap{cap}；仅允许恰好1条已逾期补行并在备注中登记行号')
                else:
                    warns.append(f'配额章{ch}使用补行例外；脚本核对了标记、数量和备注，但“此前确已逾期”需由账本/上一批对账证明')
            expected_ids=sorted(due.get(ch,[])); got_ids=sorted(ids)
            if expected_ids!=got_ids: errors.append(f'配额章{ch}行号{got_ids}与排期兑现行{expected_ids}不一致')
            quota.append((ch,a,b,total,cap))
    if experience:
        if quota: errors.append('体验型计划的配额表必须写“不适用”，不得列逐章配额')
        if '不适用' not in text: errors.append('体验型计划必须明确标注“排期与配额：不适用”')
    else:
        if len(quota)!=N: errors.append(f'配额表应覆盖当前弧全部{N}章，当前只读到{len(quota)}行')
        expected_chapters=list(range(start,start+N))
        if len(quota_chapters)!=len(set(quota_chapters)): errors.append('配额表存在重复章号')
        if sorted(quota_chapters)!=expected_chapters: errors.append(f'配额表章号应恰为{expected_chapters}，实际为{sorted(quota_chapters)}')
        if sum(r[3] for r in quota)!=P: errors.append(f'配额合计{sum(r[3] for r in quota)}≠P={P}')
        if quota and sum(r[1] for r in quota)!=len(mains): errors.append('配额表主行计数合计≠排期主行数')
        if quota and sum(r[2] for r in quota)!=len(lights): errors.append('配额表轻行计数合计≠排期轻行数')
    return errors,warns,{'N':N,'s':s,'P':P,'expected_P':expected,'main_rows':len(mains),'light_rows':len(lights),'quota_rows':len(quota)}

def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('plan'); a=ap.parse_args()
    e,w,stats=run(a.plan)
    if stats: print(f"计划块结构检查：N={stats['N']} s={stats['s']} P={stats['P']}（公式应为{stats['expected_P']}）；主{stats['main_rows']} 轻{stats['light_rows']}；配额行{stats['quota_rows']}")
    for x in w: print('WARN：'+x)
    for x in e: print('FAIL：'+x)
    if e: print(f'未通过：{len(e)}项；计划块不得出门。'); sys.exit(1)
    print('计划块结构与可计算账目通过（不代表叙事可行性或出门闸其余项目通过）。')
if __name__=='__main__': main()
