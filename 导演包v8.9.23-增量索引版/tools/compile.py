#!/usr/bin/env python3
"""v8.3 rules compiler: route exact v7.6s modules, preserve explicit intensities,
and reject malformed project/arc/batch/viewpoint inputs. Standard library only.
It does not draft a plan or certify story quality.
"""
from pathlib import Path
import argparse, json, shutil, sys, hashlib, re, os, tempfile, uuid
ROOT=Path(__file__).resolve().parent.parent
RULEBOOK=ROOT/'rules'/'v7.6s-完整规则.md'
MODULES=['R','D','K','V','A','P','S','G','L','I','W','M','N','X','U','Z','T']
ALLOWED_CONFIG_KEYS={
 'book_title','background','total_chapters','current_arc_chapters','cumulative_chapters',
 'has_segment_reset','batch_chapters','continue_token','word_count','display_mode',
 'viewpoint','viewpoint_switch','type_intensity','topics','topic_mappings','keywords',
 'style_terms','named_preset','outside_menu_terms','flags','explicit_intensities',
 'notes','narrative_person','format_terms'
}
ALLOWED_FLAGS={
 'request_probe','archive_or_continue','project_setup','revision',
 'self_awareness_world','main_cluster_name','disable_style_module','disable_reader_module'
}

# v7.6s G package names and default (爽、悬、沉、人物、情绪、智斗) vectors.
GENRES={
 '玄幻':(['玄幻','仙侠','修真','升级','凡人流'],[65,45,50,55,40,30]),
 '都市':(['都市','都市番茄','异能','商战','职场逆袭'],[60,40,45,55,45,40]),
 '历史':(['历史','架空历史','宫斗','宅斗','权谋'],[45,60,65,55,35,70]),
 '科幻':(['科幻','硬科幻','星际','赛博','末世科技'],[40,60,70,50,40,60]),
 '悬疑':(['悬疑','推理','刑侦','本格'],[25,80,55,50,35,75]),
 '言情':(['言情','甜宠','虐恋','先婚后爱','双向暗恋'],[30,35,50,70,80,25]),
 '生存':(['末日','生存','种田','基建','经营','慢热日常'],[45,50,70,50,40,40]),
 '无限流':(['无限流','规则怪谈','副本','末日游戏'],[50,75,55,55,35,65]),
 '恐怖':(['克苏鲁','恐怖','灵异','诡异'],[20,75,70,45,40,40]),
 '武侠':(['武侠','江湖'],[55,50,60,65,55,40]),
 '游戏':(['游戏','电竞','网游','系统流'],[65,45,45,55,35,55]),
 '校园':(['校园','青春','成长'],[35,40,60,65,60,30]),
 '军事':(['军事','战争'],[50,55,65,50,35,60]),
 '西幻':(['西幻','奇幻','魔法'],[55,50,65,55,45,45]),
 '轻喜':(['轻小说','日常','治愈','搞笑'],[35,30,55,70,55,20]),
 '觉醒':(['觉醒','觉醒流','NPC觉醒','自我意识','穿书','世界是书','模拟世界'],[45,70,55,70,45,60]),
}
TYPE_KEYS=['爽感','悬念','沉浸','人物','情绪','智斗']
VIEWPOINT_MODES={'单视点','双视点','群像'}
VIEWPOINT_ALIASES={'单视角':'单视点','主角视角':'单视点','第一人称单线':'单视点','跟随主角':'单视点',
                   '双视角':'双视点','双主角':'双视点','双线视角':'双视点',
                   '多视点':'群像','多视角':'群像','POV轮换':'群像','群像剧':'群像'}
NARRATIVE_PERSONS={'第一人称','第三人称'}
PERSON_ALIASES={'第一人称单线':'第一人称','第三人称单视点':'第三人称'}

def source_sha256():
    return hashlib.sha256(RULEBOOK.read_bytes()).hexdigest()

def extract_module(module, text=None):
    """Extract one exact module section from the single frozen rulebook."""
    if text is None: text=RULEBOOK.read_text(encoding='utf-8')
    matches=list(re.finditer(r'^## 模块 ([A-Z]) ·[^\n]*$', text, re.M))
    for i, match in enumerate(matches):
        if match.group(1)==module:
            if i+1 < len(matches):
                end=matches[i+1].start()
            else:
                appendix=re.search(r'^## 附录 1', text[match.end():], re.M)
                end=match.end()+appendix.start() if appendix else len(text)
            return text[match.start():end]
    raise FileNotFoundError(f'完整规则原文中找不到模块：{module}')

def norm_list(x):
    if x is None: return []
    if isinstance(x,str):
        value=x.strip()
        return [value] if value else []
    if isinstance(x,list):
        if any(not isinstance(v,str) or not v.strip() for v in x):
            raise TypeError('数组字段的每一项都必须是非空字符串')
        return [v.strip() for v in x]
    raise TypeError('该字段必须为字符串或字符串数组')

def strict_int(value, field):
    if isinstance(value,bool):
        raise ValueError(f'{field}必须为整数，不能是布尔值')
    if isinstance(value,int):
        return value
    if isinstance(value,str) and re.fullmatch(r'[+-]?\d+',value.strip()):
        return int(value.strip())
    raise ValueError(f'{field}必须为整数；不接受小数、布尔值或其他类型')

def has_any(texts, tokens):
    return any(tok in text for text in texts for tok in tokens)

def select_genres(topics, keywords, topic_mappings=None):
    # Exact topic labels; longest alias wins within a keyword phrase.
    topic_mappings=topic_mappings or {}
    candidates=[]; unmapped=[]; format_tags=[]
    format_only={'同人','原创','衍生','二创'}
    for raw in topics:
        raw_s=str(raw).strip()
        if raw_s in format_only:
            format_tags.append(raw_s); continue
        t=str(topic_mappings.get(raw,raw)).strip()
        matched=None
        for category,(aliases,_vec) in GENRES.items():
            if t==category or t in aliases:
                matched=category; break
        if matched is None: unmapped.append(raw)
        else: candidates.append(matched)
    for kw in keywords:
        hits=[]
        for category,(aliases,_vec) in GENRES.items():
            for alias in aliases:
                if alias and alias in kw:
                    hits.append((len(alias),category,alias))
        if hits:
            max_len=max(x[0] for x in hits)
            winners={x[1] for x in hits if x[0]==max_len}
            candidates.extend(sorted(winners))
    return [k for k in GENRES if k in candidates],unmapped,format_tags

def build(cfg, rulebook_text=None):
    source_hash=(hashlib.sha256(rulebook_text.encode('utf-8')).hexdigest() if rulebook_text is not None else source_sha256())
    errors=[]; warnings=[]
    if not isinstance(cfg,dict):
        return {'active_modules':[],'reasons':{},'genres':[],'unmapped_topics':[],
                'effective_type_intensity':{k:50 for k in TYPE_KEYS},'preset_source':'无效配置',
                'explicit_intensities':[],'warnings':[],'errors':['项目配置根节点必须是JSON对象'],
                'source_sha256':source_hash,'narrative_person':'第一人称'}
    unknown_config=sorted(set(cfg)-ALLOWED_CONFIG_KEYS)
    if unknown_config: errors.append('未知项目配置字段：'+ '、'.join(unknown_config))
    book_title=cfg.get('book_title','未命名作品')
    if not isinstance(book_title,str) or not book_title.strip():
        errors.append('book_title 必须是非空字符串'); book_title='未命名作品'
    elif any(ch in book_title for ch in '<>:\"/\\|?*') or '..' in book_title or book_title.strip()!=book_title or any(ord(ch)<32 for ch in book_title):
        errors.append('book_title 含路径/文件名禁用字符或首尾空格；请使用普通书名')
    background_value=cfg.get('background','')
    if not isinstance(background_value,str):
        errors.append('background 必须是字符串；不得把对象或数组隐式转成文本'); background=''
    else: background=background_value
    notes=cfg.get('notes','')
    if not isinstance(notes,str): errors.append('notes 必须是字符串')
    token=cfg.get('continue_token','go')
    if (not isinstance(token,str) or not token.strip()
            or any(ord(ch)<32 or ord(ch)==127 for ch in token)):
        errors.append('continue_token 必须是非空单行字符串，且不得含控制字符'); token='go'
    else: token=token.strip()
    display_mode=cfg.get('display_mode','全文')
    if display_mode not in ('全文','仅路径'):
        errors.append('display_mode 只允许：全文／仅路径')
    word_cfg=cfg.get('word_count',{'min':2000,'max':3000})
    if not isinstance(word_cfg,dict):
        errors.append('word_count 必须是含 min/max 的JSON对象'); word_cfg={'min':2000,'max':3000}
    elif set(word_cfg)-{'min','max'}:
        errors.append('word_count 只允许 min、max 两个字段')
    try: word_min=strict_int(word_cfg.get('min',2000),'word_count.min')
    except ValueError as e: errors.append(str(e)); word_min=2000
    try: word_max=strict_int(word_cfg.get('max',3000),'word_count.max')
    except ValueError as e: errors.append(str(e)); word_max=3000
    if word_min<1 or word_max<word_min: errors.append('word_count 必须满足 1≤min≤max')
    flags=cfg.get('flags',{})
    if flags is None: flags={}
    if not isinstance(flags,dict):
        errors.append('flags 必须是JSON对象'); flags={}
    else:
        for flag_name,flag_value in flags.items():
            if flag_name not in ALLOWED_FLAGS:
                errors.append(f'未知flags字段：{flag_name}')
            if not isinstance(flag_value,bool):
                errors.append(f'flags.{flag_name} 必须为布尔值 true/false')
    try:
        topics=norm_list(cfg.get('topics'))
        keywords=norm_list(cfg.get('keywords'))
        styles=norm_list(cfg.get('style_terms'))
        format_terms=norm_list(cfg.get('format_terms'))
    except TypeError as e:
        errors.append(str(e)); topics=[]; keywords=[]; styles=[]; format_terms=[]
    allterms=topics+keywords+styles+format_terms
    intensity=cfg.get('type_intensity',{})
    if intensity is None: intensity={}
    if not isinstance(intensity,dict):
        errors.append('type_intensity 必须是对象，键为六个类型强度名称'); intensity={}
    unknown_intensities=sorted(set(intensity)-set(TYPE_KEYS))
    if unknown_intensities: errors.append('未知类型强度字段：'+ '、'.join(unknown_intensities))
    clean_intensity={}
    for k,v in intensity.items():
        if k not in TYPE_KEYS: continue
        try: n=strict_int(v,k)
        except ValueError as e:
            errors.append(str(e)); continue
        if not 0<=n<=100: errors.append(f'{k}={n}超出0–100范围'); continue
        clean_intensity[k]=n
    intensity=clean_intensity
    try:
        explicit_list=norm_list(cfg.get('explicit_intensities'))
        explicit=set(explicit_list)
        if len(explicit_list)!=len(set(explicit_list)):
            errors.append('explicit_intensities 存在重复维度')
    except TypeError as e:
        errors.append(str(e)); explicit=set()
    unknown_explicit=sorted(explicit-set(TYPE_KEYS))
    if unknown_explicit: errors.append('explicit_intensities含未知维度：'+ '、'.join(unknown_explicit))
    # Backward compatibility: if explicit_intensities is absent, treat every supplied
    # type_intensity key as explicit; if the key is absent, use package/default values.
    if 'explicit_intensities' not in cfg:
        explicit=set(intensity.keys())
    else:
        missing_values=sorted(explicit-set(intensity.keys()))
        if missing_values:
            errors.append('explicit_intensities 声明了强度维度但 type_intensity 未提供数值：'+ '、'.join(missing_values))
    counts={}
    raw_total=cfg.get('total_chapters',30)
    try: total_for_default=strict_int(raw_total,'total_chapters')
    except ValueError: total_for_default=30
    defaults={'total_chapters':30,'current_arc_chapters':min(50,total_for_default),'cumulative_chapters':0,'batch_chapters':5}
    for k,d in defaults.items():
        try: counts[k]=strict_int(cfg.get(k,d),k)
        except ValueError as e:
            errors.append(str(e)); counts[k]=d
    total=counts['total_chapters']; arc=counts['current_arc_chapters']; cumulative=counts['cumulative_chapters']; batch=counts['batch_chapters']
    if total<1: errors.append('total_chapters 必须≥1')
    if arc<1 or arc>50: errors.append('current_arc_chapters 必须在1–50之间；长篇应按卷/弧拆分，不能把总章数当单弧长度')
    if arc>total: errors.append('current_arc_chapters 不能大于 total_chapters')
    if cumulative<0: errors.append('cumulative_chapters 不能为负数')
    if cumulative+arc>total: errors.append('cumulative_chapters + current_arc_chapters 不能超过 total_chapters')
    if batch<1: errors.append('batch_chapters 必须≥1')
    if batch>arc: errors.append('batch_chapters 不能大于当前弧章数')
    mappings=cfg.get('topic_mappings',{})
    if mappings is None: mappings={}
    if not isinstance(mappings,dict): errors.append('topic_mappings 必须是对象'); mappings={}
    else:
        for raw_topic,target_topic in mappings.items():
            if not isinstance(raw_topic,str) or not isinstance(target_topic,str):
                errors.append('topic_mappings 的键和值必须都是字符串')
    segmented=cfg.get('has_segment_reset',False)
    if not isinstance(segmented,bool): errors.append('has_segment_reset 必须为布尔值 true/false'); segmented=False
    for bool_field in ('viewpoint_switch','named_preset','outside_menu_terms'):
        if bool_field in cfg and not isinstance(cfg[bool_field],bool):
            errors.append(f'{bool_field} 必须为布尔值 true/false')
    viewpoint_value=cfg.get('viewpoint','单视点')
    if not isinstance(viewpoint_value,str): errors.append('viewpoint 必须是字符串'); viewpoint='单视点'
    else: viewpoint=viewpoint_value.strip()
    person_value=cfg.get('narrative_person','')
    if not isinstance(person_value,str): errors.append('narrative_person 必须是字符串'); narrative_person=''
    else: narrative_person=person_value.strip()
    if viewpoint in NARRATIVE_PERSONS and not narrative_person:
        narrative_person=viewpoint
        viewpoint='单视点'
        warnings.append(f'兼容处理：viewpoint={narrative_person} 识别为叙述人称；视点结构按单视点处理。建议迁移到 narrative_person 字段。')
    elif viewpoint in PERSON_ALIASES and not narrative_person:
        narrative_person=PERSON_ALIASES[viewpoint]
        viewpoint='单视点'
    else:
        viewpoint=VIEWPOINT_ALIASES.get(viewpoint,viewpoint)
    if viewpoint not in VIEWPOINT_MODES:
        errors.append('viewpoint 只允许：单视点／双视点／群像；第一/第三人称请填写 narrative_person')
        viewpoint='单视点'
    if narrative_person and narrative_person not in NARRATIVE_PERSONS:
        errors.append('narrative_person 只允许：第一人称／第三人称')
    if not narrative_person:
        narrative_person='第一人称'
        warnings.append('叙述人称未显式填写：按 v7.6s 第1节缺省为第一人称。若背景明确为第三人称，请在 narrative_person 中填写第三人称。')
    reasons={}
    def add(m,why): reasons.setdefault(m,[]).append(why)
    # Always-on by v7.6s table.
    add('M','v7.6s 第0节：文件模式默认启用；模式c也执行')
    add('N','v7.6s 第0节：默认启用')
    if not flags.get('disable_style_module',False) and not has_any(allterms,['关闭去味']):
        add('S','v7.6s 第0节：默认启用；未声明关闭去味')
    if arc>25 or (cumulative>25 and not segmented):
        add('R',f'章数条件：当前弧={arc}；累计={cumulative}；已切段={segmented}')
    if styles or cfg.get('named_preset') or cfg.get('outside_menu_terms'):
        add('K','v7.6s 第0节：给定笔风词、命名预设或菜单外自由词')
    if viewpoint!='单视点' or cfg.get('viewpoint_switch'):
        add('V','v7.6s 第0节：非单视点或预设视点切换')
    if flags.get('archive_or_continue') or has_any(allterms,['存档','旧稿','接续']) or arc>50 or cumulative>50:
        add('A','v7.6s 第0节：存档/旧稿/接续，或弧/累计章数>50')
    if flags.get('request_probe') or has_any(allterms,['探针','盲测','验收成色']):
        add('P','v7.6s 第0节：用户要求探针、盲测或成色验收')
    genres,unmapped_topics,format_tags=select_genres(topics,keywords,mappings)
    format_tags.extend(x for x in format_terms if x not in format_tags)
    # G is activated by explicit topic inputs, including an out-of-table genre that must be mapped.
    if topics or genres:
        add('G','v7.6s 第0节：明确提供题材词；按 G 表映射')
    if total>50: add('L',f'总章数={total}>50')
    if len(background.strip())<300 or flags.get('project_setup') or has_any(allterms,['帮我立项','开书','只有一句话']):
        add('I','v7.6s 第0节：背景不足300字或要求立项/开书')
    if flags.get('revision') or has_any(allterms,['修订','改已发章','回炉重写','改设定']):
        add('W','v7.6s 第0节：明确要求修订已发内容或改设定')
    x_terms=['觉醒','NPC觉醒','自我意识','穿书','世界是书','模拟世界']
    if flags.get('self_awareness_world') or has_any(allterms,x_terms) or has_any([background],['人物看穿世界来历','看穿世界来历','发现自己是被设计','世界是被叙述的']):
        add('X','v7.6s 第0节：觉醒触发词或背景人物看穿世界来历')
    urban=any('都市' in t for t in topics+keywords)
    urban_trigger=has_any(allterms,['番茄']) or (urban and has_any(allterms,['快读','无脑','爽文']))
    z_trigger=has_any(allterms,['创意版','创新','新梗','原创度','专项创意'])
    if urban_trigger: add('U','v7.6s 第0节/U.0：都市番茄或都市+快读/无脑/爽文')
    if z_trigger:
        add('Z','v7.6s 第0节：创意版/创新/新梗/原创度/专项创意')
        add('I','Z 依赖：与 I 同时生效'); add('U','Z 依赖：与 U 同时生效'); add('M','Z 依赖：与 M 同时生效')
    if 'G' in reasons: add('K','G 依赖：与 K 同时启用')
    if 'U' in reasons:
        add('G','U 依赖：与 G 同时启用'); add('K','U 依赖：与 K 同时启用')
    if has_any(allterms,['小白读者','蠢逼读者','看懂测试','通顺测试']): add('T','v7.6s 第0节：明确要求小白读者/看懂/通顺测试')
    if 'U' in reasons and not flags.get('disable_reader_module',False): add('T','U 依赖：默认启用 T')
    if flags.get('disable_reader_module',False) or has_any(allterms,['关闭小白读者']): reasons.pop('T',None)
    # More than two genre packages is a hard routing ambiguity, not a silent truncation.
    if len(genres)>2:
        errors.append('G题材包超过2个：'+ '、'.join(genres) +'；按 v7.6s G 规则最多同时采用两个，请明确主/副题材后再编译。')
    if unmapped_topics:
        errors.append('以下题材词尚未映射到G表：'+ '、'.join(unmapped_topics) +'；请在 topic_mappings 中映射到最接近的类别（键为原词，值为类别名）。')
    # Effective start values. Explicit dimensions always win.
    base={k:int(intensity.get(k,50)) for k in TYPE_KEYS}
    preset=[]
    if 'U' in reasons:
        preset=[80,40,30,65,35,20]
        preset_name='U.2 都市番茄'
    elif genres:
        preset_name='G题材起始强度：'+ '、'.join(genres)
        preset=[max(GENRES[g][1][i] for g in genres) for i in range(6)]
    else:
        preset_name='第1节缺省值/用户配置'
        preset=[base[k] for k in TYPE_KEYS]
    effective={}
    for i,k in enumerate(TYPE_KEYS):
        effective[k]=intensity.get(k,50) if k in explicit else preset[i]
    # G/U preset defaults also count as effective type strengths for D activation.
    if any(int(v)>=70 for v in effective.values()) or has_any(allterms,['科幻','硬设定','深度','主簇名']) or flags.get('main_cluster_name'):
        add('D','v7.6s 第0节/G：有效类型强度（含未显式覆盖的G/U预设）任一≥70，或科幻/硬设定/深度/主簇名触发')
    active=[m for m in MODULES if m in reasons]
    return {'active_modules':active,'reasons':reasons,'genres':genres,'unmapped_topics':unmapped_topics,'format_tags':format_tags,'effective_type_intensity':effective,
            'preset_source':preset_name,'explicit_intensities':sorted(explicit),'warnings':warnings,'errors':errors,
            'source_sha256':source_hash,'narrative_person':narrative_person,
            'word_count':{'min':word_min,'max':word_max},'display_mode':display_mode,'continue_token':token,'book_title':book_title.strip()}

def _top_sections(text):
    """Return exact top-level v7.6s slices keyed by E, 0..11, module letter, A1..A3."""
    lines=text.splitlines(keepends=True)
    heads=[]
    for i,line in enumerate(lines):
        m=re.match(r'^## (.+?)\s*$',line.rstrip('\n'))
        if not m: continue
        title=m.group(1)
        sid=None
        if title.startswith('E. '): sid='E'
        elif re.match(r'^\d+\.',title): sid=title.split('.',1)[0]
        elif title.startswith('模块 '):
            mm=re.match(r'^模块 ([A-Z]) ',title); sid=mm.group(1) if mm else None
        elif title.startswith('附录 '):
            mm=re.match(r'^附录 (\d+)',title); sid='A'+mm.group(1) if mm else None
        if sid: heads.append((i,sid,'## '+title))
    out={}
    for j,(start,sid,heading) in enumerate(heads):
        end=heads[j+1][0] if j+1<len(heads) else len(lines)
        out[sid]=(heading,''.join(lines[start:end]),start+1,end)
    return out

def write_outputs(cfg,outdir):
    """Stage a complete output tree before switching it into place."""
    source=RULEBOOK.read_text(encoding='utf-8')
    result=build(cfg, rulebook_text=source)
    if result['errors']:
        raise SystemExit('编译阻塞：\n'+'\n'.join(result['errors']))
    raw_out=Path(outdir).expanduser().absolute()
    if raw_out.is_symlink():
        raise SystemExit('拒绝写入：编译输出目录不能是符号链接')
    out=raw_out.resolve()
    root=ROOT.resolve()
    if out==root or out in root.parents:
        raise SystemExit('拒绝写入：输出目录不能是工具包根目录或其上级目录')
    for dirname in ('rules','tools','templates','log'):
        protected=(root/dirname).resolve()
        if out==protected or protected in out.parents:
            raise SystemExit(f'拒绝写入：输出目录不能覆盖或嵌入工具包核心目录 {dirname}/')
    if out.exists() and not out.is_dir():
        raise SystemExit('拒绝写入：输出路径已存在但不是目录')
    out.parent.mkdir(parents=True,exist_ok=True)
    tmp=Path(tempfile.mkdtemp(prefix=f'.{out.name}.building-',dir=str(out.parent)))
    backup=None
    try:
        mods=tmp/'modules'
        mods.mkdir(parents=True)
        # All generated section slices and the reported hash come from this one snapshot.
        sections=_top_sections(source)
        startup_ids=['E','0','1','2','3','4','5','8','10']+result['active_modules']
        startup_parts=[]
        for sid in startup_ids:
            if sid not in sections:
                raise FileNotFoundError(f'完整规则原文缺少启动必读节：{sid}')
            startup_parts.append(sections[sid][1])
        (tmp/'BOOTSTRAP_RULES.md').write_text('\n\n---\n\n'.join(startup_parts),encoding='utf-8')
        index_lines=['# v7.6s 原文定位索引（由编译器生成）','','源文件：rules/v7.6s-完整规则.md','源 SHA256：'+result['source_sha256'],'','| 选择器 | 原文标题 | 起始行 | 结束行 |','|---|---|---:|---:|']
        for sid,(heading,body,start,end) in sections.items():
            index_lines.append(f'| `{sid}` | {heading[3:]} | {start} | {end} |')
        (tmp/'RULE_INDEX.md').write_text('\n'.join(index_lines)+'\n',encoding='utf-8')
        for m in result['active_modules']:
            if m not in sections:
                raise FileNotFoundError(f'完整规则原文缺少启用模块：{m}')
            (mods/f'{m}.md').write_text(sections[m][1],encoding='utf-8')
        lines=['# 本项目规则装载清单','',f"作品：{result['book_title']}",
          f"总章数：{cfg.get('total_chapters',30)}｜当前弧：{cfg.get('current_arc_chapters',min(50,int(cfg.get('total_chapters',30))))}｜累计：{cfg.get('cumulative_chapters',0)}",'',
          '**启用模块：'+('、'.join(result['active_modules']) if result['active_modules'] else '无')+'**','',
          '## 题材映射','、'.join(result['genres']) if result['genres'] else '无已识别 G 题材；题材词若在 G 表外，须人工映射。',
          '', '## 有效类型强度（爽／悬／沉／人／情／智）',
          '／'.join(str(result['effective_type_intensity'][k]) for k in TYPE_KEYS),
          f"来源：{result['preset_source']}",
          '显式强度维度：'+('、'.join(result['explicit_intensities']) if result['explicit_intensities'] else '无；全部由预设/缺省提供'),
          '作品形式标签：'+('、'.join(result.get('format_tags',[])) if result.get('format_tags') else '无'),
          '叙述人称：'+result['narrative_person'],
          f"每章字数：{result['word_count']['min']}–{result['word_count']['max']}｜展示：{result['display_mode']}｜继续词：{result['continue_token']}",'',
          '## 启用原因']
        for m in result['active_modules']:
            for why in result['reasons'][m]: lines.append(f'- {m}：{why}')
        if result['warnings']:
            lines+=['','## 警告']+['- '+x for x in result['warnings']]
        lines+=['','## 必须遵守的装载顺序',
          '1. 会话常驻：v8.0/v8.1/v8.2/v8.3补丁、项目STATE/RESUME/CONTROL/ENV；v7.6s权威原文固定在rules/v7.6s-完整规则.md。',
          '2. 首次立项规则在compiled/BOOTSTRAP_RULES.md；它是原文切片，不是摘要，覆盖E、0–5、8、10与全部启用模块。',
          '3. compiled/RULE_INDEX.md记录源文件行号和SHA256；后续用python3 tools/readrule.py按编号精确读取，不凭记忆补规则。',
          '4. 每批开始：读取E.0/E.4/E.6/E.7/E.11中适用条款；E.9只在新会话/崩溃接续时读取。',
          '5. 每章开始：附录1、E.4/E.6相关条款、单章卡和本章相关档案；适用模块条款必须回源读取。',
          '6. 发布前使用tools/releasecheck.py预检；发布并更新档案后运行verify.py state。',
          '7. 无C6仍按模式f只许起草；任何编译或预检通过都不代表小说好看。','',
          '## 原文模块副本']
        for m in result['active_modules']: lines.append(f'- compiled/modules/{m}.md')
        lines+=['','## 编译器边界','- 只处理模块路由、G/U默认强度补缺和原文复制，不生成计划块、不检查正文质量。',
          '- 显式强度必须填写explicit_intensities；旧配置未提供该字段时，兼容地把已有type_intensity键视为显式。',
          '- 数字字符串会按整数解析；小数、布尔值、越界值和未知配置字段均阻塞。',
          '- 编译先在临时目录完整生成，再切换旧compiled目录；可捕获的编译异常会恢复上一版产物。',
          '- 编译成功不代表出门闸通过；模块清单必须与用户启动原文逐项复核。',
          '- 任何具体制度以冻结的v7.6s原文及适用补丁为准。','']
        (tmp/'LOAD_MANIFEST.md').write_text('\n'.join(lines),encoding='utf-8')
        (tmp/'module_manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        # Swap only after every output has been generated successfully.
        if out.exists():
            backup=out.parent/f'.{out.name}.previous-{os.getpid()}-{uuid.uuid4().hex[:8]}'
            if backup.exists():
                raise OSError(f'安全停止：备份路径已存在：{backup}')
            os.replace(out,backup)
        os.replace(tmp,out)
        if backup is not None and backup.exists():
            shutil.rmtree(backup,ignore_errors=True)
            backup=None
    except Exception:
        if backup is not None and backup.exists() and not out.exists():
            os.replace(backup,out)
        raise
    finally:
        if tmp.exists(): shutil.rmtree(tmp,ignore_errors=True)
    return result

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('command',choices=['compile','explain'])
    ap.add_argument('--config',required=True)
    ap.add_argument('--out',default=str(ROOT/'compiled'))
    a=ap.parse_args()
    try:
        cfg=json.loads(Path(a.config).read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise SystemExit(f'配置文件不存在：{a.config}')
    except json.JSONDecodeError as e:
        raise SystemExit(f'配置文件不是合法JSON：第{e.lineno}行第{e.colno}列：{e.msg}')
    except UnicodeError as e:
        raise SystemExit(f'配置文件编码错误：{e}')
    if a.command=='explain':
        r=build(cfg)
        print(json.dumps({k:r[k] for k in ['active_modules','genres','effective_type_intensity','preset_source','narrative_person','word_count','display_mode','continue_token','warnings','errors']},ensure_ascii=False,indent=2)); return
    try:
        r=write_outputs(cfg,a.out)
    except (OSError, UnicodeError, ValueError) as e:
        raise SystemExit(f'编译失败：{e}')
    print('编译完成：'+('、'.join(r['active_modules']) or '无'))
    print('类型强度：'+'／'.join(str(r['effective_type_intensity'][k]) for k in TYPE_KEYS))
    print(f"叙述人称：{r['narrative_person']}｜字数：{r['word_count']['min']}–{r['word_count']['max']}｜展示：{r['display_mode']}｜继续词：{r['continue_token']}")
    for w in r['warnings']: print('警告：'+w)
    print('注意：这是装载编译结果，不是计划块或正文验收结果。')
if __name__=='__main__': main()
