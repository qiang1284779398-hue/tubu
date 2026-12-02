#!/usr/bin/env python3
"""Plan preflight regression tests."""
from pathlib import Path
import importlib.util,sys,tempfile

ROOT=Path(__file__).resolve().parent.parent
spec=importlib.util.spec_from_file_location('v83_plancheck_tested',ROOT/'tools'/'plancheck.py')
plancheck=importlib.util.module_from_spec(spec); sys.modules[spec.name]=plancheck; spec.loader.exec_module(plancheck)
spec=importlib.util.spec_from_file_location('v83_calc_for_plan_tests',ROOT/'tools'/'calc.py')
calcmod=importlib.util.module_from_spec(spec); sys.modules[spec.name]=calcmod; spec.loader.exec_module(calcmod)
def errors(text):
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'plan.md'; p.write_text(text,encoding='utf-8')
        return plancheck.run(p)[0]
def valid():
    r=calcmod.calc(20,80)
    mains=[("P01",1,3,5),("P02",2,6,8),("P03",3,10,12),("P04",6,13,15),("P05",9,17,19)]
    triads=['关系／交换／持续性','信息／揭露／一次性','资源／阻断／复利型','规则／让渡／持续性','时间／拖延／一次性']
    ml=[]
    for i,(pid,reg,method,due) in enumerate(mains):
        ptr=f"物件{pid}"; anchor=f"物件{pid}已经完成状态改变"
        ml.append(f"主｜{pid}｜主压力{pid}｜{reg}｜{method}｜{due}｜20｜合同从未签变为已签｜{triads[i]}｜{ptr}｜{anchor}｜否")
    groups=[("P01",[2,3,3,4,4,5]),("P02",[6,6,7,7,8]),("P03",[9,9,10,10,11]),("P04",[12,13,13,14,14]),("P05",[15,16,16,17,17,18])]
    ll=[]; idx=6
    for parent,chapters in groups:
        for ch in chapters:
            pid=f"P{idx:02d}"; idx+=1; ptr=f"动作{pid}"
            ll.append(f"轻｜{pid}｜{parent}｜{ch}｜独立锚句｜{ptr}｜人物完成{ptr}并留下记录")
    ids={}
    for line in ml+ll:
        c=line.split('｜'); ids.setdefault(int(c[5] if c[0]=='主' else c[3]),[]).append(c[1])
    q=[]
    for ch in range(1,21):
        mn=sum(int(x.split('｜')[5])==ch for x in ml)
        ln=sum(int(x.split('｜')[3])==ch for x in ll)
        q.append(f"{ch}｜{mn}｜{ln}｜{mn+ln}｜{r['cap'][ch]}｜{'、'.join(ids.get(ch,[])) or '无'}｜无")
    return ("# 测试计划\n机器校验参数：N=20｜s=80｜P=32｜弧首章=1｜兑现型=事件\n"
      "三、排期表\n"+"\n".join(ml+ll)+"\n"
      "四、契约清单\n问题｜兑现条件｜计划兑现章｜最晚兑现章\n"
      "终局问题｜主角完成最终交接｜20｜20\n"
      "核心关系｜双方完成公开确认｜12｜14\n"
      "信息谜题｜主角查明原始记录｜15｜18\n"
      "五、封闭实体登记\n名称｜为何关键｜入场章\n"
      "六、每章配额表\n章号｜主｜轻｜合计｜cap｜本章到期行号｜备注\n"+
      "\n".join(q)+"\n")
tests=[]
def check(n,fn):
    try: ok=bool(fn()); detail=''
    except Exception as e: ok=False; detail=f'{type(e).__name__}: {e}'
    tests.append((n,ok,detail))
check("合法计划通过",lambda:len(errors(valid()))==0)
def first_late():
    lines=[]
    for line in valid().splitlines():
        if line.startswith(('主｜','轻｜')):
            c=line.split('｜'); ix=5 if c[0]=='主' else 3
            if int(c[ix])<6: c[ix]='6'; line='｜'.join(c)
        lines.append(line)
    return any('第一笔兑现' in e for e in errors('\n'.join(lines)))
check("首笔兑现超期被拦截",first_late)
def no_new():
    t=valid().replace("主｜P05｜主压力P05｜9｜17｜19｜20","主｜P05｜主压力P05｜11｜17｜19｜20")
    return any('禁新主线' in e for e in errors(t))
check("禁新主线时点后登记被拦截",no_new)
def threads():
    t=valid().replace("主｜P04｜主压力P04｜6｜13｜15","主｜P04｜主压力P04｜3｜13｜15").replace("主｜P05｜主压力P05｜9｜17｜19","主｜P05｜主压力P05｜3｜17｜19")
    return any('线程上限' in e for e in errors(t))
check("并发主压力超线程上限被拦截",threads)
check("51章单弧被拦截",lambda:any('N必须为1–50' in e for e in errors(valid().replace("N=20｜s=80｜P=32","N=51｜s=80｜P=32"))))
check("孤立轻兑现被拦截",lambda:any('依附项' in e for e in errors(valid().replace("轻｜P06｜P01｜2｜","轻｜P06｜—｜2｜",1))))
check("无效三元组被拦截",lambda:any('三元组' in e for e in errors(valid().replace("关系／交换／持续性","关系／魔法／持续性",1))))
check("主压力超过D且未豁免被拦截",lambda:any('超过手段章+D' in e for e in errors(valid().replace("主｜P01｜主压力P01｜1｜3｜5｜20","主｜P01｜主压力P01｜1｜2｜5｜20"))))
def repeated():
    lines=valid().splitlines(); n=0
    for i,line in enumerate(lines):
        if line.startswith('主｜'):
            c=line.split('｜'); c[8]='关系／交换／持续性'; lines[i]='｜'.join(c); n+=1
            if n==4: break
    return any('连续4行主压力三元组' in e for e in errors('\n'.join(lines)))
check("连续4行相同三元组被拦截",repeated)
def dup_ptr():
    t=valid().replace("轻｜P06｜P01｜2｜独立锚句｜动作P06｜人物完成动作P06并留下记录",
                      "轻｜P06｜P01｜2｜独立锚句｜物件P01｜人物完成物件P01并留下记录")
    return any('指针存在重复/包含关系' in e for e in errors(t))
check("重复/包含检索指针被拦截",dup_ptr)
def supplement():
    t=valid().replace("轻｜P07｜P01｜3｜独立锚句","轻｜P07｜P01｜2｜独立锚句")
    t=t.replace("2｜0｜1｜1｜1｜P06｜无","2｜0｜2｜2｜1｜P06、P07补｜P07")
    t=t.replace("3｜0｜2｜2｜2｜P07、P08｜无","3｜0｜1｜1｜2｜P08｜无")
    return len(errors(t))==0
check("单条补行超cap一笔且备注登记通过",supplement)
def experience():
    t=("# 体验型计划\n"
       "机器校验参数：N=20｜s=80｜P=0｜弧首章=1｜兑现型=体验\n"
       "三、排期表\n排期与配额：不适用\n"
       "四、契约清单\n问题｜兑现条件｜计划兑现章｜最晚兑现章\n"
       "终局问题｜最终交接｜20｜20\n核心关系｜公开确认｜12｜14\n信息谜题｜查明记录｜15｜18\n"
       "五、封闭实体登记\n名称｜为何关键｜入场章\n")
    return len(errors(t))==0
check("体验型P=0接受排期配额不适用",experience)

def experience_bad():
    t=("# 体验型计划\n"
       "机器校验参数：N=20｜s=80｜P=0｜弧首章=1｜兑现型=体验\n"
       "三、排期表\n主｜P01｜错误行｜1｜2｜3｜20｜结果｜关系／交换／持续性｜指针｜指针锚句｜否\n排期与配额：不适用\n"
       "四、契约清单\n问题｜兑现条件｜计划兑现章｜最晚兑现章\n"
       "终局问题｜最终交接｜20｜20\n核心关系｜公开确认｜12｜14\n信息谜题｜查明记录｜15｜18\n"
       "五、封闭实体登记\n名称｜为何关键｜入场章\n")
    return any('体验型计划的排期表应为空' in e for e in errors(t))
check("体验型夹带兑现行被拦截",experience_bad)

def malformed_quota_row():
    lines=valid().splitlines()
    for i,line in enumerate(lines):
        if line.startswith('1｜'):
            lines[i]='｜'.join(line.split('｜')[:-1])
            break
    return any('恰好7列' in e for e in errors('\n'.join(lines)))
check("配额行不足7列被提示而不是触发异常",malformed_quota_row)

def embedded_digits():
    t=valid().replace('主｜P01｜主压力P01｜1｜3｜5｜20','主｜P01｜主压力P01｜第1章起｜3｜5｜20')
    return any('数字' in e or '必须为数字' in e for e in errors(t))
check("带数字的自然语言不能冒充整数单元格",embedded_digits)

def contract_late():
    t=valid().replace("终局问题｜主角完成最终交接｜20｜20","终局问题｜主角完成最终交接｜5｜20")
    # Redirect one independent light to the contract and place it after the contract's planned date.
    t=t.replace("轻｜P06｜P01｜2｜独立锚句","轻｜P06｜终局问题｜6｜独立锚句")
    return any('晚于所依附契约' in e for e in errors(t))
check("依附契约的轻兑现不得晚于契约计划章",contract_late)

def entity_late():
    t=valid().replace("五、封闭实体登记\n名称｜为何关键｜入场章\n",
                      "五、封闭实体登记\n名称｜为何关键｜入场章\n新人物｜关键对手｜11\n")
    return any('禁新主线时点后' in e for e in errors(t))
check("禁新主线时点后新增关键实体被拦截",entity_late)
def contract_count():
    t=valid().replace("信息谜题｜主角查明原始记录｜15｜18\n","")
    return any('契约清单应有3–5条' in e for e in errors(t))
check("契约数量不在3–5条被拦截",contract_count)

def anchor_template():
    # 回测《夺注》v7.5s第一弧事故型：轻行锚句全套「X被…在…上」同一骨架。
    lines=[]
    for line in valid().splitlines():
        if line.startswith('轻｜'):
            c=line.split('｜')
            if c[4]=='独立锚句': c[6]=f"{c[5]}被系在脚腕上"
            line='｜'.join(c)
        lines.append(line)
    return any('锚句骨架模板化' in e for e in errors('\n'.join(lines)))
check("锚句全套同一骨架被拦截（v7.5s事故回测）",anchor_template)
def anchor_mixed():
    frames=[lambda p:f"他把{p}按进泥里",
            lambda p:f"{p}的事已经传遍了渡口",
            lambda p:f"没人知道{p}从哪儿来",
            lambda p:f"她对着{p}看了很久",
            lambda p:f"{p}被风吹得哗哗响",
            lambda p:f"从那天起{p}就压在他心口"]
    lines=[]; k=0
    for line in valid().splitlines():
        if line.startswith('轻｜'):
            c=line.split('｜')
            if c[4]=='独立锚句': c[6]=frames[k%len(frames)](c[5]); k+=1
            line='｜'.join(c)
        lines.append(line)
    return len(errors('\n'.join(lines)))==0
check("锚句混编句式合法计划仍通过（负控）",anchor_mixed)

failed=0
for name,ok,detail in tests:
    print(('PASS' if ok else 'FAIL')+'｜'+name+(('｜'+detail) if detail else ''))
    failed+=not ok
print(f'计划检查器测试：{len(tests)-failed}/{len(tests)} 通过；失败 {failed}')
sys.exit(1 if failed else 0)
