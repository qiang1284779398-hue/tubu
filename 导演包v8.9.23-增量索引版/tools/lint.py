#!/usr/bin/env python3
"""tools/lint.py  字数、清洁扫描(模块S)、感知断言、锚句核对、锁定校验。只用标准库。v7.6s
用法：
  python3 tools/lint.py count FILE
  python3 tools/lint.py chapter FILE [--floor L] [--ceil U] [--anchor 句子]... [--anchors-file 文件] [--urban] [--sense 感知登记文件] [--must-contain 词]...
  python3 tools/lint.py hash FILE...
说明：只清坏味，不证明好看；命中只改句子，不改事件。含对话诊断（乒乓、回声、连续对话）、同章重复子句与结构扫描（S.11）。字数＝除空白外全部字符(含标点)，不含章标题行与场景分隔行。
--urban：按 U.9 都市档判（破折号、感叹号 5/千字，≤8字行 55%，连续对话 8 行，加 U.9 的 A/B 增补）；不加则默认阈值不变。
"""
import sys, re, hashlib, statistics

DLG = re.compile(r'“[^”]*”|「[^」]*」|『[^』]*』|"[^"]*"')
BREAK = re.compile(r'^\s*([*＊\-—_·]\s*){3,}$')
TITLE = re.compile(r'^\s*(#+\s*)?第\s*[0-9零一二三四五六七八九十百千]+\s*章')
Q = '“「『"'

# A类：命中必改（全文）
A = [
 r'嘴角(微微)?(勾起|扬起|上扬|浮起|牵起|露出)了?(一抹|一丝|一个)', r'(眼中|眼底|眸中|眼里|眸底|眼神中)(闪过|掠过|划过|浮现|闪烁)了?(一丝|一抹|一道)',
 r'(眼中|眼里|眼底|眸中|眸底|目光中|眼神中|眼神里)(满是|尽是|充满了?|透着|透出|带着|写满了?)(一丝|一抹|几分|浓浓的?)?(震惊|惊讶|错愕|不可置信|难以置信|愤怒|担忧|疑惑|不解|欣慰|宠溺|笑意|寒意|杀意|冷意|玩味|戏谑|狠厉|坚定|决绝|惊恐|复杂)',
 r'瞳孔(骤缩|猛缩|骤然收缩|猛地一缩|猛然收缩|剧烈收缩|地震)', r'倒吸了?一口(凉气|冷气)',
 r'心(头|中|底|里)(猛地|猛然)?(一震|一颤|一紧|一沉|一凛|一惊|一暖|一酸|一软|一热|一动|咯噔)', r'(目光|神色|眼神|表情)复杂', r'五味杂陈|百感交集|难以言喻|难以名状',
 r'说不清是.{1,12}还是', r'空气(仿佛|似乎|好像)?(瞬间|骤然|一下子)?(凝固|凝滞|冻结|安静了下来)',
 r'时间(仿佛|似乎|好像)?(静止|凝固|停滞)了?', r'气氛(压抑|凝重)到了?极点', r'无形的压力', r'(温度|气温)骤降',
 r'命运的齿轮', r'注定(不平凡|无眠|不平静)', r'一切(才)?刚刚开始', r'(这|而这)(仅仅|只是|不过)是?(开始|序幕|开端)',
 r'风暴(将至|即将来临)', r'殊不知|不知道的是', r'所谓.{1,12}[，,]不过是', r'真正的.{1,10}[，,]从来不是', r'世上本无',
 # v7.3s 增补
 r'目光如炬|意味深长|若有所思', r'(深邃|幽深)的(眼眸|眸子|双眸)', r'眸光(一闪|微动|闪烁)',
 r'(一股)?寒意(从|自)(脚底|脚心|尾椎|脊背|后背|心底)', r'脑(子|袋|海)里?(嗡|轰)的一声',
 r'脑海(中|里)?(闪过|浮现出?|划过|掠过|回荡)|脑(中|子里)(闪过|浮现出?|划过)', r'身体(比|先于)(大脑|意识|思维|脑子)',
 r'心(中|里)暗(道|想|忖)', r'死(一般|一样)的(寂静|沉默|安静)', r'落针可闻|针落可闻',
 r'值得一提的是', r'尽收眼底', r'映入(他的|她的|我的)?眼(帘|中|里)',
 r'(一种|一股)(莫名|说不出|说不上来|难以形容|无法形容|难以描述)的',
 r'(这一刻|那一刻|此刻)[，,]?(他|她|我|他们|她们)?(终于|才|忽然|突然)?(彻底)?(明白|懂|读懂|意识到)了', r'原来所谓', r'有些(东西|人|事|话)[，,]?一旦',
 r'事情(远|并|似乎|恐怕)?(没有|没)(想象中|看上去|表面上)?(这么|那么)简单',
 r'如遭雷击|如坠冰窟|五雷轰顶|石破天惊|晴天霹雳|醍醐灌顶', r'(如有|宛如|化为|凝为)实质',
 r'声音不大[，,]却', r'夜色如墨|月光如水|如墨的夜色', r'一切都将(不同|改变|不一样|不再)', r'传(进|入|到)了?(在场)?(每个人|所有人)的?耳(中|朵|里)',
]
# 只查叙述(去掉对话)
A_NARR = [r'显然', r'毫无疑问(?!的)', r'不得不说', r'(?:^|(?<=[。！？…；\n]))这就是',
 r'某种意义上', r'换句话说|换言之', r'这意味着', r'不可否认|毋庸置疑', r'总而言之|综上所述|归根结底',
 r'没有人注意到|谁也没有?注意到|无人察觉', r'首先[^\n]{0,120}其次',
 r'(心想|暗想|心道|想道)[：:，,]?[^\n]{0,30}(首先|其次|综上|由此可见|换言之)',
 r'(镜头|画面)(缓缓)?(拉远|拉近|推近|推进|一转|切换|定格)|慢镜头|特写镜头|定格在(这一|那一)(刻|瞬间|幕)']
A_URBAN = [r'女人[，,]你成功引起了我的注意', r'你在玩火', r'整个人都不好了']

# B类：(名称, [(正则, 范围 b全文/n叙述)], 上限, 单位 'c'每章 / 'k'每千字)
B = [
 ('不是…而是/与其说', [(r'不是[^。！？\n]{1,30}而是|与其说[^。！？\n]{1,30}不如说', 'b'), (r'不是[^。！？\n，,而]{1,12}[，,](?:更|只)?是', 'n')], 2, 'c'),
 ('比喻词(含像)', [(r'仿佛|宛如|如同|好似|犹如|(?<![图影想相雕肖画录偶佛头映成声])像(?![样话素])', 'b')], 3, 'k'),
 ('回避答话', [(r'没答|没有答|没回答|没有回答|没说话|没吭声', 'b')], 2, 'c'),
 ('看了一眼', [(r'(?:看|瞥|扫)了(?:他|她|它|我|你)?一眼', 'b')], 2, 'c'),
 ('眨眼', [(r'眨了眨眼|眨眼', 'b')], 2, 'c'),
 ('副词', [(r'缓缓|淡淡|微微|轻轻|默默|冷冷|静静', 'b')], 4, 'k'),
 ('不禁类', [(r'不由得|不禁|不由自主|忍不住|竟然', 'b')], 2, 'k'),
 ('深吸一口气', [(r'深吸了?一口气', 'b')], 1, 'c'), ('沉默片刻', [(r'沉默(了)?(片刻|几秒|一会)|一时无言|良久|半晌', 'b')], 1, 'c'),
 ('点头', [(r'点了点头|点点头', 'b')], 1, 'c'), ('摇头', [(r'摇了摇头|摇摇头', 'b')], 1, 'c'),
 ('皱眉', [(r'皱起眉|皱了皱眉|皱眉|蹙眉|眉头(紧锁|微皱|一皱|紧皱|微蹙)|眉心一(皱|蹙)', 'b')], 1, 'c'),
 ('喉结', [(r'喉结(滚动|动了动)', 'b')], 1, 'c'), ('指节泛白', [(r'指节(泛白|发白)', 'b')], 1, 'c'), ('拳头', [(r'拳头紧握|攥紧了拳头|青筋暴起', 'b')], 1, 'c'),
 ('眼眶', [(r'眼眶(微红|泛红|发红)', 'b')], 1, 'c'),
 ('一丝一抹', [(r'一(丝|抹|股|阵)(?!不苟|子|风|雨|脑)', 'b')], 2, 'k'),
 ('破折号', [(r'——|—', 'b')], 3, 'k'), ('感叹号', [(r'！|!', 'b')], 3, 'k'),
 ('带副词的对话标签', [(r'(冷冷|淡淡|沉声|低声|轻声|冷声|缓缓)地?(说道|说|道|开口|问道|问)', 'b')], 2, 'c'),
 ('感到+情绪词', [(r'(感到|觉得|意识到)(一阵|一种|一股)?[^，。]{0,4}(愤怒|恐惧|害怕|悲伤|难过|开心|喜悦|绝望|失落|羞愧|不安|紧张|疲惫|痛苦)', 'b')], 3, 'c'),
 # v7.3s 增补
 ('笑套(嘴角微扬/冷笑一声)', [(r'嘴角(微微)?(微扬|上扬|一扬|扬起|勾起|翘起)|淡淡一笑|微微一笑|冷笑一声|轻笑一声|冷哼一声|嗤笑一声|笑而不语', 'b')], 1, 'c'),
 ('不动声色类', [(r'不动声色|波澜不惊|面不改色|若无其事', 'b')], 1, 'c'),
 ('身形一顿类', [(r'身(子|形|体)(猛地|猛然)?(一僵|一顿|一震|一颤|一滞)|浑身一(震|颤|僵)', 'b')], 1, 'c'),
 ('下意识', [(r'下意识', 'b')], 1, 'c'),
 ('暗自/暗暗', [(r'暗自|暗暗', 'n')], 1, 'c'),
 ('话音刚落类', [(r'话音(刚|未)落|此话一出|此言一出|这话一出', 'b')], 1, 'c'),
 ('全场哗然类', [(r'全场(哗然|哄然|震惊|沸腾|寂静)|一片哗然|鸦雀无声|所有人都(惊呆|愣住|傻眼)了', 'b')], 1, 'c'),
 ('时间转场词', [(r'与此同时|就在这时|就在此时|就在这一刻|下一秒|下一刻|那一刻|这一刻|一瞬间|瞬间|刹那间?|霎时间?|顷刻间|不知过了多久', 'n')], 3, 'c'),
 ('事实上/也就是说', [(r'事实上|实际上|也就是说|说白了', 'n')], 1, 'c'),
 ('递进连词', [(r'不仅[^。！？\n]{1,20}(更|还|甚至|也)|不但[^。！？\n]{1,20}(甚至|而且|还|更)|既[^。！？\n]{1,12}又[^。！？\n]{1,12}还', 'n')], 1, 'c'),
 ('没有丝毫类', [(r'没有(丝毫|一丝|半分|半点)|毫无(?!疑问)', 'b')], 2, 'c'),
 ('莫名/说不出的', [(r'莫名(?!其妙)|说不上来的|说不出的', 'n')], 1, 'c'),
 ('顿悟词', [(r'(忽然|突然|猛然|终于|这才)(明白|懂了|意识到)', 'n')], 1, 'c'),
 ('不由分说类', [(r'不由分说|鬼使神差|情不自禁', 'b')], 1, 'c'),
 ('如释重负类', [(r'如释重负|恍然大悟|长舒一口气|长出了?一口气', 'b')], 1, 'c'),
 ('翻译腔虚动词', [(r'进行(?!曲)了?(一番|一次|一场|简单的|深入的)?(交流|沟通|检查|调查|讨论|分析|处理|思考|观察|搜索|攻击|反击|尝试|确认|整理|评估|询问|审视|回应)'
                 r'|做出了?(一个|一些)?(决定|选择|反应|回应|让步|努力|判断)|给予了|展现出了?|呈现出了?|伴随着|对于[^，。！？\n]{1,10}(而言|来说)|被[^，。！？\n]{1,8}所(?!在|谓|以|有|长|属|能)(?=[\u4e00-\u9fff])', 'n')], 2, 'c'),
 ('揣测词(似乎/或许/也许)', [(r'似乎|或许|也许', 'n')], 2, 'k'),
 ('一道身影类', [(r'一道(身影|人影|声音|目光|视线|倩影)', 'b')], 1, 'c'),
 ('一种…的感觉', [(r'一种[^，。！？\n]{1,8}的(感觉|错觉)', 'b')], 1, 'c'),
 ('空气中弥漫', [(r'空气(中|里)弥漫着', 'b')], 1, 'c'),
 ('一字一顿', [(r'一字一(顿|句)', 'b')], 1, 'c'),
 ('物件声响套式(S.5改法同构)', [(r'(放下|搁下|放回|搁回|放在|搁在|扔在|拍在|磕在|砸在|撂在|按在)[^。！？\n]{0,14}(响了一声|一声|声响|闷响|脆响|咔|哒|啪|咚|嗒|当的)', 'n')], 2, 'c'),
]
B_URBAN = [
 ('都市:你知道我是谁吗', [(r'你知道我是谁吗|你到底是什么人', 'b')], 1, 'c'),
 ('都市:不过如此/区区/蝼蚁/找死', [(r'不过如此|区区|蝼蚁|找死', 'b')], 2, 'c'),
]

PRON = ('他们', '她们', '我们', '他', '她', '我', '它', '你')
CONJ = re.compile(r'^(然而|但是|可是|不过|于是|接着|随后|随即|紧接着|然后|此时|此刻|这时|与此同时|就在这时|就在此时|下一秒|下一刻|据此|因此|所以|同时)')
MOTIVE = r'之所以|为的是|是为了|好让|生怕自己|(?:是因为|因为)(?:[^。！？\n]{0,10})(?:想要|想|要|怕|希望|好让)'
KNOW = re.compile(r'^(他|她|我)(很|心里|心底)?(知道|明白|清楚)[，,]')
GLOSS = r'言下之意|弦外之音|话里的意思|这话的意思|意思(很|再)?明显|潜台词|他的意思是|她的意思是'
SUM = r'(?:或许|也许)[，,]?(?:这一切|这就是|人生|命运)|终究|注定(?:如此|无眠|不平凡)|从此以后|原来所谓|所谓[^。]{1,12}不过|人生(?:就是|不过)|命运(?:就是|不过)|这一夜|才刚刚开始|一切都(?:将|会|要)|终于(?:明白|懂了)|再也回不去|新的开始|有些.{0,6}一旦'
BOOKISH = r'因此|然而|此外|并且|首先|其次|事实上|换句话说|也就是说|意味着|综上|总而言之|从而|进而'


def split_text(path):
    raw = open(path, encoding='utf-8').read()
    lines = raw.split('\n')
    body = []
    for i, ln in enumerate(lines):
        if i < 3 and TITLE.match(ln):
            continue
        if BREAK.match(ln):
            continue
        body.append(ln)
    return raw, '\n'.join(body)


def n_chars(text):
    return len(re.sub(r'\s', '', text))


def ctx(text, m, w=12):
    a, b = max(0, m.start() - w), min(len(text), m.end() + w)
    return text[a:b].replace('\n', ' ')


def sentences(text):
    t = DLG.sub('', text)
    out = [x.strip() for x in re.findall(r'[^。！？…\n]+[。！？…]*', t)]
    return [re.sub(r'\s', '', x) for x in out if re.sub(r'\s', '', x)]


def structure(body, narr):
    """S.11 结构扫描。返回 (超限项数, 输出行)。"""
    out, flags = [], 0
    ps = [p.strip() for p in body.split('\n') if p.strip()]
    np_ = [p for p in ps if p[0] not in Q]
    # 1 段首代词连续≥4、同两字连续≥3、段首连词
    lead = lambda p: next((w for w in PRON if p.startswith(w)), None)
    pr = [lead(p) if p[0] not in Q else None for p in ps]
    streaks, run = [], 1
    for i in range(1, len(pr) + 1):
        if i < len(pr) and pr[i] and pr[i] == pr[i - 1]:
            run += 1
        else:
            if pr[i - 1] and run >= 4:
                streaks.append(f'{pr[i - 1]}×{run}')
            run = 1
    two, run = [], 1
    for i in range(1, len(ps) + 1):
        if i < len(ps) and ps[i][0] not in Q and ps[i][:2] == ps[i - 1][:2]:
            run += 1
        else:
            if run >= 3 and ps[i - 1][0] not in Q:
                two.append(f'「{ps[i - 1][:2]}」×{run}')
            run = 1
    cj = [bool(CONJ.match(p)) for p in ps]
    ncj, adj = sum(cj), any(a and b for a, b in zip(cj, cj[1:]))
    cjlim = max(3, round(len(ps) * 0.08))
    # 2 动机注脚
    mot = len(re.findall(MOTIVE, narr))
    know = sum(1 for s in sentences(body) if KNOW.match(s))
    # 3 先写后说、说完再注
    rest = 0
    for a, b in zip(ps, ps[1:]):
        na = re.sub(r'[^\u4e00-\u9fff]', '', DLG.sub('', a))
        db = re.sub(r'[^\u4e00-\u9fff]', '', ''.join(DLG.findall(b)))
        if len(na) >= 6 and len(db) >= 6 and any(db[i:i + 6] in na for i in range(len(db) - 5)):
            rest += 1
    gloss = len(re.findall(GLOSS, narr))
    # 4 章末升华（末两段，去对话）
    tail = DLG.sub('', '\n'.join(ps[-2:]))
    sm = re.findall(SUM, tail)
    # 5 对白过整
    qs = [re.sub(r'^[“「『"]|[”」』"]$', '', x) for x in DLG.findall(body)]
    broken = sum(1 for x in qs if re.search(r'……|…|——|—', x) or len(re.sub(r'[^\u4e00-\u9fff]', '', x)) <= 3
                 or not re.search(r'[。！？!?]$', x.strip()))
    book = len(re.findall(BOOKISH, ''.join(qs)))
    # 6 句长过匀
    ls = [len(x) for x in sentences(body)]
    flat = len(ls) >= 20 and statistics.pstdev(ls) < 0.3 * statistics.median(ls)
    short6 = sum(1 for x in ls if x <= 6)
    # 7 句式签名同构（S.11-7 机检）：功能词骨架同章出现 ≥3 次
    FUNC = '被在上把了着过向从给让叫朝往就又也都还才已正'
    skc = {}
    for s in sentences(body):
        k = ''.join(c for c in DLG.sub('', s) if c in FUNC)
        if len(k) >= 3:
            skc[k] = skc.get(k, 0) + 1
    iso = sorted(((k, v) for k, v in skc.items() if v >= 3), key=lambda x: -x[1])
    # 8 段内三件套候选（S.11-8 机检·启发式）：连续 ≥3 段以判断句收尾
    JUDGE = re.compile(r'原来|难怪|看来|显然|这就是|不过是|正是|也就是|意味着')
    trio, run = 0, 0
    for p in np_:
        last = sentences(p)
        if last and JUDGE.search(last[-1]):
            run += 1
            trio = max(trio, run)
        else:
            run = 0
    items = [
        ('段首同一代词连续≥4段', bool(streaks), '、'.join(streaks) or '0'),
        ('段首同两字连续≥3段', bool(two), '、'.join(two) or '0'),
        (f'段首连词(限{cjlim}，不连续两段)', ncj > cjlim or adj, f'{ncj}段' + ('，有连续' if adj else '')),
        ('动机注脚(之所以/为的是/好让/因为＋想要怕，限3)', mot > 3, f'{mot}处'),
        ('「他知道，」起句(限2)', know > 2, f'{know}句'),
        ('叙述后对白复述(共享≥6字，限0)', rest > 0, f'{rest}处'),
        ('对白后注解(言下之意…，限0)', gloss > 0, f'{gloss}处'),
        ('章末升华(末两段，限0)', bool(sm), '、'.join(sm) or '0'),
        ('对白过整(≥8行而无一行破句)', len(qs) >= 8 and broken == 0, f'对白{len(qs)}句 破句{broken}'),
        ('对白书面连接词(限2)', book > 2, f'{book}处'),
        ('叙述句长过匀(≥20句且标准差<0.3中位)', flat, '是' if flat else '否'),
        ('无≤6字叙述句(≥20句时；长句体笔风可注明)', len(ls) >= 20 and short6 == 0, f'{short6}句'),
        ('句式签名同构≥3(S.11-7机检)', bool(iso), '、'.join(f'{k}×{v}' for k, v in iso[:4]) or '0'),
        ('段内三件套候选连续≥3段(S.11-8机检)', trio >= 3, f'最长{trio}段'),
    ]
    for name, bad, val in items:
        flags += bad
        if bad or val not in ('0', '0处', '0句', '0段', '否'):
            out.append(f"  {'※' if bad else ' '} {name}：{val}")
    return flags, out


# v7.6s 感知断言（硬线 15）：感知句逐句比对节拍纸感知登记，未命中计入未过数；无登记全部未过
PERC = re.compile(r'看清|看得清|读出|读到|读懂|认出|辨出|辨认出|瞥见|瞥到|扫到|扫见|瞄到|瞄见|一眼(?:就)?(?:看|认)(?:到|出|清)|(?:写着|印着|刻着|绣着|标着)')


def perception(body):
    return [s for s in sentences(body) if PERC.search(s)]


TEXTV = re.compile(r'读出|读到|读懂|写着|印着|刻着|绣着|标着')
CLR = re.compile(r'看清|看得清')
GRAIN = {'轮廓': 0, '大致': 1, '细节': 2, '读字': 3}


def load_sense(path):
    regs = []
    for ln in open(path, encoding='utf-8'):
        ps = [x.strip() for x in ln.strip().split('｜')]
        if len(ps) >= 4 and ps[0] and not ps[0].startswith('#'):
            regs.append((ps[0], GRAIN.get(ps[3], 0)))
    return regs


def sense_check(ph, regs):
    bad = []
    for s in ph:
        need = 3 if TEXTV.search(s) else (2 if CLR.search(s) else 1)
        if not any(o in s and g >= need for o, g in regs):
            bad.append(s)
    return bad


def run_chapter(path, floor, ceil, anchors, urban=False, sense_regs=None, must=None):
    raw, body = split_text(path)
    n = n_chars(body)
    kk = max(n, 1) / 1000
    print(f'【字数】{n}', end='')
    if floor:
        L, U = floor, ceil or floor * 3 // 2
        tag = ('<0.8L：作废重写' if n < 0.8 * L else '0.8L–L：先补写(≤2轮)，仍不足记偏差丙' if n < L
               else '>1.3U：压缩水段，不删事件' if n > 1.3 * U else '达标')
        print(f'（底线{L}，上限{U}：{tag}）')
    else:
        print()
    # A类
    narr = DLG.sub('', body)
    hitsA = []
    for p in A + (A_URBAN if urban else []):
        for m in re.finditer(p, body):
            hitsA.append(ctx(body, m))
    for p in A_NARR:
        for m in re.finditer(p, narr):
            hitsA.append('(叙述)' + ctx(narr, m))
    for i, ln in enumerate(body.split('\n')):
        s = ln.strip()
        if re.match(r'^(#{1,6}\s|[-*>]\s|\d+[.、]\s|\*\*)', s):
            hitsA.append('markdown标记：' + s[:20])
    print(f'【A类命中】{len(hitsA)}')
    for h in hitsA[:40]:
        print('  ·', h)
    # B类
    over = 0
    print('【B类】（超限标 ※）' + ('（都市档 U.9）' if urban else ''))
    for name, pats, lim, unit in B + (B_URBAN if urban else []):
        if urban and name in ('破折号', '感叹号'):
            lim = 5
        cnt = sum(len(re.findall(p, narr if sc == 'n' else body)) for p, sc in pats)
        val = cnt / kk if unit == 'k' else cnt
        flag = val > lim
        over += flag
        if cnt:
            print(f"  {'※' if flag else ' '} {name}：{cnt}次" + (f'（每千字{val:.1f}，限{lim}）' if unit == 'k' else f'（限{lim}/章）'))
    # 一句叠用两个比喻词
    stack = [s for s in sentences(body) if len(re.findall(r'仿佛|宛如|如同|好似|犹如', s)) >= 2]
    if stack:
        over += 1
        print(f'  ※ 一句叠用比喻词：{len(stack)}句，如「{stack[0][:30]}」')
    # 章末设问、三项并列
    sents = sentences(body)
    if body.strip().endswith(('？', '?')) and not body.strip().endswith(('”', '」')):
        over += 1
        print('  ※ 章末以设问句收尾')
    tri = len(re.findall(r'[^，。！？\n]{1,10}[，、][^，。！？\n]{1,10}[，、][^，。！？\n]{1,10}[，。]', narr))
    print(f'  （三项并列粗估：{tri}处，限1/章，仅供参考）')
    # 节奏
    if sents:
        ls = [len(x) for x in sents]
        run = best = 1
        for a, b in zip(ls, ls[1:]):
            run = run + 1 if abs(a - b) <= 3 else 1
            best = max(best, run)
        print(f'【节奏·叙述句】句数{len(ls)} 中位{statistics.median(ls):.0f} 标准差{(statistics.pstdev(ls) if len(ls) > 1 else 0):.1f} '
              f'≤10字占比{sum(1 for x in ls if x <= 10) / len(ls):.0%} ≤6字{sum(1 for x in ls if x <= 6)}句 最长{max(ls)} 连续等长(±3)最长{best}句')
    paras = [len(re.sub(r'\s', '', p)) for p in body.split('\n') if p.strip()]
    if paras:
        run = best = 1
        for a, b in zip(paras, paras[1:]):
            run = run + 1 if abs(a - b) <= max(10, 0.2 * a) else 1
            best = max(best, run)
        print(f'【段落】段数{len(paras)} 中位{statistics.median(paras):.0f} 单句成段{sum(1 for p in paras if p <= 15)}段 连续同长最长{best}段')
    d = DLG.findall(body)
    print(f'【对话占比】{sum(len(x) for x in d) / max(n, 1):.0%}')
    ps = [p.strip() for p in body.split('\n') if p.strip()]
    if ps:
        print('【章首句】', ps[0][:40])
        print('【章末句】', ps[-1][-40:])
    # 对话诊断
    lines = [x.strip() for x in body.split('\n') if x.strip()]
    dl = [x for x in lines if x[0] in '“「']
    if dl:
        qlen = lambda x: len(re.sub(r'[“”「」，。！？、…—\s]', '', ''.join(DLG.findall(x))))
        shortr = sum(1 for x in dl if qlen(x) <= 8) / len(dl)
        run = best = 0
        for x in lines:
            run = run + 1 if x[0] in '“「' else 0
            best = max(best, run)
        echo, prev = 0, None
        for x in dl:
            c = re.sub(r'[“”「」。？！，、…—\s]', '', ''.join(DLG.findall(x)))
            if prev and len(c) >= 3 and (c[:3] in prev or c[-3:] in prev):
                echo += 1
            prev = c
        ratio = sum(len(m) for m in DLG.findall(body)) / max(n, 1)
        sl, bl = (0.55, 8) if urban else (0.40, 6)
        fl = []
        if shortr > sl: fl.append(f'短句行>{sl:.0%}')
        if best > bl: fl.append(f'连续对话>{bl}行')
        if echo > 2: fl.append('回声句>2')
        over += len(fl)
        print(f'【对话诊断】占比{ratio:.0%} 对话行{len(dl)} ≤8字行{shortr:.0%} 最长连续对话{best}行 回声句{echo}' + (('  ※' + '、'.join(fl)) if fl else ''))
    cl = [re.sub(r'\s', '', c) for c in re.split(r'[，。！？；：、“”…\n]', body)]
    cc = {}
    for c in cl:
        if len(c) >= 4:
            cc[c] = cc.get(c, 0) + 1
    rp = sorted(((c, k) for c, k in cc.items() if k >= 3 or (k >= 2 and len(c) >= 8)), key=lambda x: -x[1])
    if rp:
        over += 1
        print('  ※ 同章重复子句：' + '；'.join(f'「{c}」×{k}' for c, k in rp[:8]))
    # 结构（S.11）
    sf, sout = structure(body, narr)
    print(f'【结构】（S.11；超限标 ※；句式签名与三件套为机检断言）')
    for x in sout:
        print(x)
    # 感知断言（第 6 节 + 硬线 15）：感知句逐句比对感知登记，未命中计入未过
    ph = perception(body)
    sbad = sense_check(ph, sense_regs or [])
    print(f'【感知】感知句{len(ph)}句，未过{len(sbad)}句' + ('（无登记：全部未过）' if not sense_regs else ''))
    for s in sbad[:12]:
        print('  ✗', s[:40])
    if must:
        miss = [w for w in must if w not in body]
        if miss:
            over += len(miss)
        print(f'【必含】登记落点词{len(must)}个，未命中{len(miss)}个' + (('：' + '、'.join(miss)) if miss else ''))
    # 锚句
    if anchors:
        print('【锚句】')
        flat = re.sub(r'\s', '', body)
        for a in anchors:
            if a in body:
                print('  ✓', a)
            elif re.sub(r'\s', '', a) in flat:
                print('  △ 仅空白差异，不计兑现：', a)
            else:
                print('  ✗ 未命中：', a)
    print(f'【汇总】A类{len(hitsA)}｜B类超限{over}项｜结构超限{sf}项｜感知未过{len(sbad)}句（只说明坏味，不说明好看）')


def main(a):
    if len(a) < 2:
        return print(__doc__)
    cmd = a[0]
    if cmd == 'count':
        print(n_chars(split_text(a[1])[1]))
    elif cmd == 'hash':
        for f in a[1:]:
            print(hashlib.sha256(open(f, 'rb').read()).hexdigest(), f)
    elif cmd == 'chapter':
        floor = int(a[a.index('--floor') + 1]) if '--floor' in a else None
        ceil = int(a[a.index('--ceil') + 1]) if '--ceil' in a else None
        anchors = [a[i + 1] for i, x in enumerate(a) if x == '--anchor' and i + 1 < len(a)]
        if '--anchors-file' in a:
            anchors += [x.strip() for x in open(a[a.index('--anchors-file') + 1], encoding='utf-8') if x.strip()]
        sense_regs = load_sense(a[a.index('--sense') + 1]) if '--sense' in a else None
        must = [a[i + 1] for i, x in enumerate(a) if x == '--must-contain' and i + 1 < len(a)]
        run_chapter(a[1], floor, ceil, anchors, '--urban' in a, sense_regs, must)
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
