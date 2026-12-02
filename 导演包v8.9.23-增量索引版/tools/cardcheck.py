#!/usr/bin/env python3
"""Validate the structure of a v8.3 single-chapter execution card.
This checks completeness/format only; it cannot prove facts, causality, motivation,
spatial truth, or literary quality. Standard library only.
"""
from pathlib import Path
import argparse,re,sys
FIELDS=[
 '章号/标题','视点/时间/地点','主角本章主动目标','起始状态（位置/朝向/双手持有/伤势/疲劳）',
 '视点人物已知/未知','本章必须发生的事件','允许动作/禁止结果/结束必须成立','到期P行',
 '关键道具状态链','步数账/场景路线','感知登记','节拍表（3–7拍）','字数骨架与填充维度',
 '本章适用模块条款','适用性扫描','本章禁止事项','预期机检输入','章末状态','来源索引','未解决缺口/阻塞']
EMPTY={'','待填写','待填','TBD','TODO','XXX','___','（填写）','[填写]'}
NONE={'无','暂无','无。','不适用','不启用','无到期行','无关键道具','无感知登记','无新增模块','无阻塞'}
PLACEHOLDER=re.compile(r'待填写|待补|TODO|TBD|XXX|\[填写[^]]*\]|_{3,}|<[^>]+>')

def parse(path):
    text=Path(path).read_text(encoding='utf-8')
    data={}; duplicates=[]
    for ln in text.splitlines():
        m=re.match(r'^\s*[-*]\s*([^：:]+)[：:](.*)$',ln)
        if m:
            key=m.group(1).strip()
            if key in data: duplicates.append(key)
            data[key]=m.group(2).strip()
    return text,data,duplicates

def split_rows(text,label):
    rows=[]; active=False
    for ln in text.splitlines():
        if re.match(r'^\s*[-*]\s*'+re.escape(label)+r'[：:]',ln): active=True; continue
        if active:
            if ln.lstrip().startswith('#'): break
            if re.match(r'^\s*[-*]\s*[^｜|：:]+[：:]',ln): break
            s=ln.strip().lstrip('-* ').strip()
            if s and not s.startswith(('格式：','>')): rows.append(s)
    return rows

def run(path, floor=None, ceil=None):
    text,data,duplicates=parse(path); errors=[]; warns=[]
    if duplicates: errors.append('字段重复：'+'、'.join(sorted(set(duplicates))))
    for f in FIELDS:
        val=data.get(f)
        if val is None: errors.append(f'缺字段：{f}'); continue
        child_rows = split_rows(text,f)
        if (val in EMPTY or PLACEHOLDER.search(val)) and not child_rows and f!='节拍表（3–7拍）': errors.append(f'字段未完成：{f}＝{val[:50]}')
    # Chapter number/title must be explicit.
    chval=data.get('章号/标题','')
    if chval and not re.search(r'(?:第\s*0*\d+\s*章|ch0*\d+)',chval,re.I): errors.append('章号/标题须含明确章号，例如第0001章')
    # Required positive content. Some fields may explicitly be 无.
    for f in ['主角本章主动目标','视点人物已知/未知','本章必须发生的事件','允许动作/禁止结果/结束必须成立','字数骨架与填充维度','适用性扫描','预期机检输入','章末状态','来源索引']:
        if f in data and (not data[f] or data[f] in NONE): errors.append(f'关键字段不能留空/写无：{f}')
    if '未解决缺口/阻塞' in data and data['未解决缺口/阻塞'] not in NONE:
        errors.append('存在未解决缺口/阻塞：必须先裁决或明确停笔，不能进入起草')
    if '适用性扫描' in data:
        scan=data['适用性扫描']
        tokens=('通用条款=', '事件触发=', '已启用模块=', '交叉引用/例外=', '不确定项=')
        positions=[]
        for token in tokens:
            pos=scan.find(token)
            if pos<0: errors.append('适用性扫描缺少栏目：'+token)
            else: positions.append((pos,token))
        positions.sort()
        for i,(pos,token) in enumerate(positions):
            start=pos+len(token)
            end=positions[i+1][0] if i+1<len(positions) else len(scan)
            value=scan[start:end].strip(' ；;，,')
            if not value: errors.append('适用性扫描栏目不得留空：'+token)
            elif re.search(r'^(?:无|不适用)(?:$|[（(])',value) and not re.search(r'依据|核查|原因|未触发|未启用',value):
                errors.append('适用性扫描写“无/不适用”时必须附核查依据：'+token)
        if '按适用读取' not in scan: errors.append('适用性扫描必须声明不确定项按适用读取')
    if '预期机检输入' in data:
        v=data['预期机检输入']
        if 'lint.py' not in v or 'verify.py' not in v: errors.append('预期机检输入必须明确列出 lint.py 与 verify.py；按原文运行具体命令')
    # Beat rows: fixed 9-column pipe format, exactly 3–7.
    beats=split_rows(text,'节拍表（3–7拍）')
    if not (3<=len(beats)<=7): errors.append(f'节拍行数应为3–7，实际{len(beats)}')
    total=0; beat_ids=set()
    for i,row in enumerate(beats,1):
        cols=[x.strip() for x in re.split(r'[｜|]',row)]
        if len(cols)<9: errors.append(f'拍{i}字段不足9列：拍号｜场景｜想要｜阻碍｜动作→后果｜转折｜信息流｜质感｜字数'); continue
        beat_id=re.search(r'拍\s*(\d+)',cols[0])
        if not beat_id: errors.append(f'拍{i}缺拍号')
        elif beat_id.group(1) in beat_ids: errors.append(f'拍号重复：{beat_id.group(1)}')
        else: beat_ids.add(beat_id.group(1))
        if not re.search(r'^(FACT|OBS|MENTAL)(?:[／/、, +]+(?:FACT|OBS|MENTAL))*$',cols[6],re.I): errors.append(f'拍{i}信息流须标FACT/OBS/MENTAL')
        for j,lab in [(1,'场景'),(2,'想要'),(3,'阻碍'),(4,'动作→后果'),(5,'转折'),(6,'信息流'),(7,'质感')]:
            if not cols[j] or cols[j] in NONE: errors.append(f'拍{i}缺少{lab}')
        if not re.fullmatch(r'\d+',cols[8]) or int(cols[8])<=0: errors.append(f'拍{i}字数必须为正整数')
        else: total+=int(cols[8])
    target=None
    if '字数骨架与填充维度' in data:
        m=re.search(r'(?:目标字数|目标|合计)\s*[＝=:：]?\s*(\d+)',data['字数骨架与填充维度'])
        if m: target=int(m.group(1))
    if target is None: errors.append('字数骨架与填充维度必须给出明确的目标字数')
    elif target<=0: errors.append('目标字数必须大于0')
    if target and beats and total!=target: errors.append(f'节拍字数合计{total}≠目标字数{target}')
    if floor and target and target<floor: errors.append(f'目标字数{target}低于底线{floor}')
    if ceil and target and target>ceil: errors.append(f'目标字数{target}高于上限{ceil}')
    # P rows must preserve pointer/anchor relation if present.
    p_rows=split_rows(text,'到期P行')
    # Also accept a single structured row inline after the field label; multi-row
    # cases should use child bullets so each scheduled item remains independently auditable.
    if not p_rows and data.get('到期P行','') not in NONE and ('｜' in data.get('到期P行','') or '|' in data.get('到期P行','')):
        p_rows=[data['到期P行']]
    if data.get('到期P行','') not in NONE and not p_rows:
        errors.append('到期P行有内容但未按结构行列出；格式：P编号｜指针｜锚句｜物理必需结果｜所在拍')
    p_ids=[]; pointers=[]
    for n,row in enumerate(p_rows,1):
        if row in NONE: continue
        c=[x.strip() for x in re.split(r'[｜|]',row)]
        if len(c)!=5: errors.append(f'P行{n}必须恰好5列'); continue
        pid,ptr,anchor=c[0],c[1],c[2]
        if not re.fullmatch(r'P\d{1,4}',pid): errors.append(f'P行{n}编号格式必须为P+1至4位数字')
        p_ids.append(pid)
        pointers.append((pid,ptr))
        if any(not x for x in c[:5]): errors.append(f'P行{n}存在空字段')
        if len(ptr)>12: errors.append(f'P行{n}指针超过12字')
        if len(anchor)>40: errors.append(f'P行{n}锚句超过40字')
        if ptr and ptr not in anchor: errors.append(f'P行{n}指针不是锚句连续子串')
        if not re.search(r'拍\s*\d+',c[4]): errors.append(f'P行{n}未标所在拍')
    if len(p_ids)!=len(set(p_ids)): errors.append('单章卡到期P行编号重复')
    for i,(id_a,ptr_a) in enumerate(pointers):
        for id_b,ptr_b in pointers[i+1:]:
            if ptr_a and ptr_b and (ptr_a in ptr_b or ptr_b in ptr_a):
                errors.append(f'单章卡检索指针重复/包含：{id_a}={ptr_a}；{id_b}={ptr_b}')
    # Prop chain and perception rows are checked for columns only, not truth.
    for label,mincols in [('关键道具状态链',4),('步数账/场景路线',2),('感知登记',4)]:
        val=data.get(label,'')
        rows=split_rows(text,label)
        if not rows and val not in NONE and '｜' in val: rows=[val]
        if label=='步数账/场景路线' and val in NONE:
            errors.append('步数账/场景路线必须至少登记一条；未移动也写“原地→原地｜0步”')
        elif val not in NONE and not rows:
            errors.append(f'{label}有内容但没有结构化明细行')
        parsed=[]
        for n,row in enumerate(rows,1):
            c=[x.strip() for x in re.split(r'[｜|]',row)]
            if row in NONE: continue
            if len(c)<mincols: errors.append(f'{label}第{n}行少于{mincols}列'); continue
            if any(not x for x in c[:mincols]): errors.append(f'{label}第{n}行存在空字段'); continue
            if label=='步数账/场景路线':
                if len(c)!=2 or c[0].count('→')!=1:
                    errors.append(f'步数账路线第{n}行格式必须为“起点→终点｜步数/耗时”，以便原门禁脚本重算')
                    continue
                start_pos,end_pos=[x.strip() for x in c[0].split('→',1)]
                if not start_pos or not end_pos: errors.append(f'步数账路线第{n}行起点/终点为空')
                if c[1].lstrip().startswith('-') or not re.search(r'(?<![-\d])\d+',c[1]): errors.append(f'步数账路线第{n}行缺少非负数字步数/耗时')
                parsed.append((start_pos,end_pos))
            elif label=='感知登记':
                if '→' in c[0]: errors.append(f'感知登记第{n}行对象名不得含→；原版gate会把首列箭头误读为路线')
                if c[1] not in ('看','听','摸','闻'): errors.append(f'感知登记第{n}行方式须为看／听／摸／闻')
                if c[2].lstrip().startswith('-') or not re.search(r'(?<![-\d])\d+',c[2]): errors.append(f'感知登记第{n}行缺少非负数字步数')
                if c[3] not in ('轮廓','大致','细节','读字'): errors.append(f'感知登记第{n}行细粒度须为轮廓／大致／细节／读字')
        if label=='步数账/场景路线':
            for n,(prev,nxt) in enumerate(zip(parsed,parsed[1:]),1):
                if prev[1]!=nxt[0]: errors.append(f'步数账路线断链：第{n}行终点「{prev[1]}」≠下一行起点「{nxt[0]}」')
    # Rule references should be traceable, not merely “follow all rules”.
    if '本章适用模块条款' in data and data['本章适用模块条款'] not in NONE:
        if not re.search(r'(?:[A-Z](?:\.\d+){1,3}|硬线\s*\d+|宪法\s*\d+|E\.\d+)',data['本章适用模块条款']):
            errors.append('适用规则须标明具体编号（例如 M.5、S.11、硬线14）；不能只写“按导演包执行”')
    # Source index must include actual file/reference names.
    if '来源索引' in data and not re.search(r'(?:STATE|RESUME|排期|计划块|人物|地点|物件|规则册|章纲|批节拍|bible/|ledger/|plan/)',data['来源索引'],re.I):
        errors.append('来源索引没有可定位档案/文件名')
    # v8.9.13 补丁账：同一处补丁累计≥2 次仍标「补丁」→ 报错（下一次必须重排）；
    # 标「重排」必须给登记号。无补丁账/写无时不判（旧项目兼容）。
    for n,row in enumerate(split_rows(text,'补丁账'),1):
        if row in NONE: continue
        c=[x.strip() for x in re.split(r'[｜|]',row)]
        if len(c)<4: errors.append(f'补丁账第{n}行格式必须为“出处｜次数｜分类｜重排登记号”'); continue
        if not c[1].isdigit(): errors.append(f'补丁账第{n}行次数须为整数'); continue
        if c[2] not in ('补丁','重排'): errors.append(f'补丁账第{n}行分类须为补丁／重排'); continue
        if int(c[1])>=2 and c[2]!='重排': errors.append(f'补丁账第{n}行「{c[0]}」补丁已达上限（{c[1]}次），下一次修改必须重排并登记（见 v8.9.13 补丁）')
        if c[2]=='重排' and (not c[3] or c[3] in NONE): errors.append(f'补丁账第{n}行标重排但无登记号（log/重排_chNNNN.md）')
    return errors,warns,{'beats':len(beats),'beat_words':total,'target':target}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('card'); ap.add_argument('--floor',type=int); ap.add_argument('--ceil',type=int)
    a=ap.parse_args(); errors,warns,stats=run(a.card,a.floor,a.ceil)
    print(f"单章卡结构检查：{stats['beats']}拍；节拍字数={stats['beat_words']}；目标={stats['target']}")
    for w in warns: print('WARN：'+w)
    for e in errors: print('FAIL：'+e)
    if errors: print(f'未通过：{len(errors)}项；不得开始起草。'); sys.exit(1)
    print('结构字段完整：通过（仅结构通过，不代表语义、事实或正文通过）。')
if __name__=='__main__': main()
