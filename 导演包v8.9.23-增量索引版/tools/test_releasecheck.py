#!/usr/bin/env python3
"""Release-wrapper regression tests with a deterministic gate/lint harness."""
from pathlib import Path
from types import SimpleNamespace
import importlib.util, sys, tempfile, hashlib

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('v83_releasecheck_tested', ROOT/'tools'/'releasecheck.py')
release = importlib.util.module_from_spec(spec); sys.modules[spec.name] = release; spec.loader.exec_module(release)
ledger_spec = importlib.util.spec_from_file_location('v83_ledger_tested', ROOT/'tools'/'ledger.py')
ledger = importlib.util.module_from_spec(ledger_spec); sys.modules[ledger_spec.name] = ledger; ledger_spec.loader.exec_module(ledger)
scan_spec = importlib.util.spec_from_file_location('v86_change_scan_tested', ROOT/'tools'/'change_scan.py')
change_scan = importlib.util.module_from_spec(scan_spec); sys.modules[scan_spec.name] = change_scan; scan_spec.loader.exec_module(change_scan)

CARD = """# 单章执行卡
- 章号/标题：第0001章 门口的电话
- 视点/时间/地点：第三人称单视点｜上午｜公司门口
- 主角本章主动目标：拿到工资结算单
- 起始状态（位置/朝向/双手持有/伤势/疲劳）：主角站在公司门外，右手拿手机
- 视点人物已知/未知：已知工资被拖欠；未知老板是否会到场
- 本章必须发生的事件：主角当面索要结算单
- 允许动作/禁止结果/结束必须成立：允许协商和拒绝；不得凭空转账；结尾拿到盖章回执
- 到期P行：无到期行
- 关键道具状态链：无关键道具
- 步数账/场景路线：
  - 公司门口→公司门口｜0步
- 感知登记：无感知登记
- 节拍表（3–7拍）：
  - 拍1｜公司门口｜拿到结算单｜前台拒绝｜主角递交申请→被退回｜申请被退回｜OBS｜门口风声｜100
  - 拍2｜前台｜要求主管签字｜主管推诿｜主角打电话→主管到场｜主管到场｜FACT｜手机震动｜100
  - 拍3｜大厅｜拿到回执｜主管要求补材料｜主角补齐材料→盖章｜回执盖章｜FACT｜印泥气味｜100
- 字数骨架与填充维度：目标字数=300；三拍各100字
- 本章适用模块条款：M.5、S.11、硬线14
- 适用性扫描：通用条款=E.4；事件触发=索要工资；已启用模块=M/S；交叉引用/例外=无（核查本章引用，无额外例外）；不确定项=按适用读取
- 本章禁止事项：不得新增未登记关键实体
- 预期机检输入：lint.py chapter draft/ch0001.md；verify.py state 与 verify.py gate
- 章末状态：主角持有盖章回执，仍在公司大厅
- 来源索引：STATE、RESUME、plan/arc01/排期.md、bible/人物.md
- 未解决缺口/阻塞：无
"""

def check(name, fn):
    try:
        ok = bool(fn()); detail = ''
    except Exception as e:
        ok = False; detail = f'{type(e).__name__}: {e}'
    tests.append((name, ok, detail))

def prepare_scan_review(root, draft, chapter=1):
    result = change_scan.scan(root, draft, chapter)
    review = change_scan._load_json(result['json'])
    review['dimension_review'] = {x: True for x in change_scan.DIMENSIONS}
    review['new_character_reviewed'] = True
    review['manual_review_note'] = '已核查五维状态和新人物，确认无扫描器遗漏变化。'
    change_scan._write_json(result['json'], review)
    return result


def setup(td):
    base = Path(td); root = base/'novel'; root.mkdir()
    (root/'pack').mkdir(); (root/'pack'/'导演包.md').write_bytes((ROOT/'rules'/'v7.6s-完整规则.md').read_bytes())
    (root/'draft').mkdir()
    card = root/'draft'/'ch0001.card.md'; card.write_text(CARD, encoding='utf-8')
    draft = root/'draft'/'ch0001.md'; draft.write_text('# 第0001章 门口的电话\n主角把申请交给前台。前台检查材料后通知主管。主管拿出结算单，双方逐项核对并完成签字。\n', encoding='utf-8')
    ledger.init_project(root, baseline_state={
        'world_model': {'schema':'ulf-world-v1','tracked_dimensions':['spatial','knowledge','memory','relationships','causality'],
                        'tracked_characters':['hero'],'strict_spatial':True},
        'characters': {'hero': {'location': {'place_id':'gate','certainty':'known'}, 'knowledge':{}, 'memory':{}}},
        'locations': {'gate': {'name':'公司门口','zones':[],'connections':{}}},
        'items': {}, 'relationships': {}, 'timeline': {'world_clock': {'tick':0}}, 'world_facts': {},
        'test': {'baseline': 'release-flow'}
    })
    change = root/'ledger'/'ulf'/'changes'/'ch0001.json'
    doc = ledger.read_json(change); doc['no_change_reason'] = '本测试章节没有额外状态变化，验证发布流程。'; doc['checked_dimensions'] = ['spatial','knowledge','memory','relationships','causality']
    ledger.write_json(change, doc)
    return root, card, draft


def prepare_pending(root, card, draft, chapter=1, volume=1):
    change = root/'ledger'/'ulf'/'changes'/f'ch{chapter:04d}.json'
    if change.is_file():
        doc = ledger.read_json(change)
        if not doc.get('events') and not doc.get('no_change_reason'):
            doc['no_change_reason'] = f'第{chapter}章测试中没有额外状态变化，验证发布流程。'; doc['checked_dimensions'] = ['spatial','knowledge','memory','relationships','causality']
            ledger.write_json(change, doc)
    return ledger.preflight(root, chapter, draft, card, volume=volume)

def args(root, card, draft):
    return SimpleNamespace(root=str(root), card=str(card), draft=str(draft), chapter=1,
        volume=1, floor=1, ceil=1000, pack=None, urban=False,
        underfloor_approved=False, deviation_ref='')

tests=[]
def preflight_success():
    with tempfile.TemporaryDirectory() as td:
        root, card, draft = setup(td)
        inline_card = CARD.replace('- 到期P行：无到期行', '- 到期P行：P0001｜回执上盖章｜主管在回执上盖章｜回执必须形成盖章结果｜拍3')\
            .replace('- 步数账/场景路线：\n  - 公司门口→公司门口｜0步', '- 步数账/场景路线：公司门口→公司门口｜0步')\
            .replace('- 感知登记：无感知登记', '- 感知登记：公司门口玻璃｜看｜2步｜细节')
        card.write_text(inline_card, encoding='utf-8')
        draft.write_text('# 第0001章 门口的电话\n主角把申请交给前台。前台检查材料后通知主管。主管在回执上盖章，双方逐项核对并完成签字。\n', encoding='utf-8')
        old = release.run_cmd; seen = {'anchor': False, 'beat': False, 'gate_appendix': False}
        def stub(command, cwd=None):
            if any(str(x).endswith('lint.py') for x in command):
                seen['anchor'] = ('--anchor' in command and '主管在回执上盖章' in command)
                return 0, '【字数】300\n【汇总】A类0｜B类超限0项｜结构超限0项｜感知未过0句\n', ''
            stage = Path(command[command.index('--root')+1])
            beat = (stage/'draft'/'ch0001.beat.md').read_text(encoding='utf-8')
            seen['beat'] = ('公司门口→公司门口｜0步' in beat and '公司门口玻璃｜看｜2步｜细节' in beat)
            gate = '步数账：✓ 链条连续（1拍）\n感知：登记1条，断言通过1，未过0\n机检：断言共3项，未过0项\n附录1：速查卡与本包版本✓ 一致（v7.6s 生成）\n'
            seen['gate_appendix'] = '附录1：速查卡与本包版本✓ 一致' in gate
            (stage/'log').mkdir(exist_ok=True)
            (stage/'log'/'门禁_ch0001.md').write_text(gate, encoding='utf-8')
            return 0, 'ch0001 门禁已生成：未过0项\n', ''
        release.run_cmd = stub
        try:
            release.prepublish(args(root, card, draft))
            gate = root/'log'/'门禁_ch0001.md'
            record = gate.read_text(encoding='utf-8') if gate.is_file() else ''
            return (gate.is_file() and '预检正文SHA256：' in record and '预检单章卡SHA256：' in record
                    and not (root/'chapters').exists() and draft.is_file()
                    and 'CHANGE_FASTCHECK：线索' in record
                    and all(seen.values()))
        finally:
            release.run_cmd = old
check('内联路线/感知/P锚句进入原门禁，真实附录1输出格式可通过且不提前发布', preflight_success)

def candidate_review_files_are_not_required():
    with tempfile.TemporaryDirectory() as td:
        root, card, draft = setup(td)
        # Normal fast path must not create or require v8.6 review JSON/Markdown.
        if (root/'ledger'/'change_candidates').exists():
            return False
        old = release.run_cmd
        def stub(command, cwd=None):
            if any(str(x).endswith('lint.py') for x in command):
                return 0, '【字数】300\n【汇总】A类0｜B类超限0项｜结构超限0项｜感知未过0句\n', ''
            stage = Path(command[command.index('--root')+1]); (stage/'log').mkdir(exist_ok=True)
            gate = '步数账：✓ 链条连续（1拍）\n感知：登记0条，断言通过0，未过0\n机检：断言共3项，未过0项\n附录1：速查卡与本包版本✓ 一致（v7.6s 生成）\n'
            (stage/'log'/'门禁_ch0001.md').write_text(gate, encoding='utf-8')
            return 0, 'ch0001 门禁已生成：未过0项\n', ''
        release.run_cmd = stub
        try:
            release.prepublish(args(root, card, draft))
            return ((root/'log'/'门禁_ch0001.md').is_file()
                    and not (root/'ledger'/'change_candidates').exists())
        finally:
            release.run_cmd = old
check('发布预检不再要求每章建立候选JSON/Markdown审阅文件', candidate_review_files_are_not_required)


def release_preflight_autofills_before():
    with tempfile.TemporaryDirectory() as td:
        root, card, draft = setup(td)
        change = root/'ledger'/'ulf'/'changes'/'ch0001.json'
        doc = ledger.read_json(change)
        doc['no_change_reason'] = ''
        doc['events'] = [{
            'id': 'ch0001-e001', 'op': 'set', 'kind': 'state',
            'path': '/world_facts/application_status', 'before_auto': True,
            'after': 'submitted', 'reason': '申请已经递交前台',
            'causality': {'mode': 'autonomous', 'caused_by': [],
                          'explanation': '主角按照本章目标主动把申请递交给前台。'},
            'evidence': {'source': 'draft/ch0001.md', 'anchor': '主角把申请交给前台'}
        }]
        ledger.write_json(change, doc)
        old = release.run_cmd
        def stub(command, cwd=None):
            if any(str(x).endswith('lint.py') for x in command):
                return 0, '【字数】300\n【汇总】A类0｜B类超限0项｜结构超限0项｜感知未过0句\n', ''
            stage = Path(command[command.index('--root')+1]); (stage/'log').mkdir(exist_ok=True)
            gate = '步数账：✓ 链条连续（1拍）\n感知：登记0条，断言通过0，未过0\n机检：断言共3项，未过0项\n附录1：速查卡与本包版本✓ 一致（v7.6s 生成）\n'
            (stage/'log'/'门禁_ch0001.md').write_text(gate, encoding='utf-8')
            return 0, 'ch0001 门禁已生成：未过0项\n', ''
        release.run_cmd = stub
        try:
            release.prepublish(args(root, card, draft))
            saved = ledger.read_json(change)
            record = (root/'log'/'门禁_ch0001.md').read_text(encoding='utf-8')
            event = saved['events'][0]
            return (event['before'] == {'$ulf_missing': True}
                    and event['before_auto'] is True
                    and 'ULF自动推导before：1条' in record
                    and ledger.sha256_file(change) == ledger.read_json(root/'ledger'/'ulf'/'pending'/'ch0001.json')['events_hash'])
        finally:
            release.run_cmd = old

check('正式发布预检自动写回before并将解析后的事件哈希绑定', release_preflight_autofills_before)

def refuses_published_chapter():
    with tempfile.TemporaryDirectory() as td:
        root, card, draft = setup(td)
        final = root/'chapters'/'vol01'/'ch0001.md'; final.parent.mkdir(parents=True); final.write_text('已发布', encoding='utf-8')
        old = release.run_cmd; called = []
        release.run_cmd = lambda *a, **k: (called.append(1) or (0, '', ''))
        try:
            try: release.prepublish(args(root, card, draft))
            except SystemExit as e: return '已经存在' in str(e) and not called
            return False
        finally: release.run_cmd = old
check('已经发布的章节不可被预检覆盖', refuses_published_chapter)



def postpublish_hash_match():
    with tempfile.TemporaryDirectory() as td:
        root, card, draft = setup(td)
        prepare_pending(root, card, draft)
        final = root/'chapters'/'vol01'/'ch0001.md'; final.parent.mkdir(parents=True); final.write_bytes(draft.read_bytes())
        digest = hashlib.sha256(final.read_bytes()).hexdigest()
        log = root/'log'; log.mkdir()
        (log/'门禁_ch0001.md').write_text(
            '步数账：✓ 链条连续（1拍）\n感知：登记0条，断言通过0，未过0\n机检：断言共3项，未过0项\n附录1：✓ 一致\n预检正文SHA256：'+digest+'\n', encoding='utf-8')
        old = release.run_cmd
        release.run_cmd = lambda *a, **k: (0, '✓ 体检通过\n', '')
        try:
            release.postpublish(SimpleNamespace(root=str(root), floor=1))
            return True
        finally: release.run_cmd = old
check('发布后正文与预检哈希完全一致时通过', postpublish_hash_match)

def postpublish_hash_mismatch():
    with tempfile.TemporaryDirectory() as td:
        root, card, draft = setup(td)
        prepare_pending(root, card, draft)
        final = root/'chapters'/'vol01'/'ch0001.md'; final.parent.mkdir(parents=True); final.write_text('被修改的发布稿', encoding='utf-8')
        log = root/'log'; log.mkdir()
        (log/'门禁_ch0001.md').write_text(
            '步数账：✓ 链条连续（1拍）\n感知：登记0条，断言通过0，未过0\n机检：断言共3项，未过0项\n附录1：✓ 一致\n预检正文SHA256：'+'0'*64+'\n', encoding='utf-8')
        old = release.run_cmd
        release.run_cmd = lambda *a, **k: (0, '✓ 体检通过\n', '')
        try:
            try: release.postpublish(SimpleNamespace(root=str(root), floor=1))
            except SystemExit as e: return 'SHA256不一致' in str(e)
            return False
        finally: release.run_cmd = old
check('发布正文与预检稿不一致时被阻止', postpublish_hash_mismatch)


def postpublish_checks_all_bound_chapters():
    with tempfile.TemporaryDirectory() as td:
        root, card1, draft1 = setup(td)
        prepare_pending(root, card1, draft1, chapter=1, volume=1)
        ch1 = root/'chapters'/'vol01'/'ch0001.md'; ch1.parent.mkdir(parents=True); ch1.write_bytes(draft1.read_bytes())
        ledger.finalize(root, 1)
        # Prepare chapter 2 on top of committed chapter 1.
        card2 = root/'draft'/'ch0002.card.md'; card2.write_text(CARD.replace('第0001章','第0002章'),encoding='utf-8')
        draft2 = root/'draft'/'ch0002.md'; draft2.write_text('# 第0002章 门口的电话\n本章没有改变已追踪状态。\n',encoding='utf-8')
        prepare_pending(root, card2, draft2, chapter=2, volume=1)
        ch2 = root/'chapters'/'vol01'/'ch0002.md'; ch2.write_bytes(draft2.read_bytes())
        # Both release records bind their exact published chapter hashes.
        log=root/'log'; log.mkdir(exist_ok=True)
        (log/'门禁_ch0001.md').write_text('预检正文SHA256：'+hashlib.sha256(ch1.read_bytes()).hexdigest()+'\n',encoding='utf-8')
        (log/'门禁_ch0002.md').write_text('预检正文SHA256：'+hashlib.sha256(ch2.read_bytes()).hexdigest()+'\n',encoding='utf-8')
        # Mutate the old chapter after its commit; postpublish must catch it.
        ch1.write_text('旧章被事后修改',encoding='utf-8')
        old_run=release.run_cmd; release.run_cmd=lambda *a,**k:(0,'✓ 体检通过\n','')
        try:
            try: release.postpublish(SimpleNamespace(root=str(root),floor=1))
            except SystemExit as e: return '第1章发布正文与预检正文SHA256不一致' in str(e)
            return False
        finally: release.run_cmd=old_run
check('发布后检查覆盖所有已绑定的历史章节', postpublish_checks_all_bound_chapters)



def refuses_card_chapter_mismatch():
    with tempfile.TemporaryDirectory() as td:
        root, card, draft = setup(td)
        card.write_text(CARD.replace('第0001章 门口的电话','第0002章 门口的电话'), encoding='utf-8')
        old=release.run_cmd; called=[]
        release.run_cmd=lambda *a,**k: (called.append(1) or (0,'',''))
        try:
            try: release.prepublish(args(root,card,draft))
            except SystemExit as e: return '单章卡章号=2' in str(e) and not called
            return False
        finally: release.run_cmd=old
check('单章卡章号与发布命令章号不一致时阻塞', refuses_card_chapter_mismatch)

def refuses_modified_pack():
    with tempfile.TemporaryDirectory() as td:
        root, card, draft = setup(td)
        fake=Path(td)/'导演包.md'; fake.write_text('v7.6s 附录 1 but modified',encoding='utf-8')
        a=args(root,card,draft); a.pack=str(fake)
        old=release.run_cmd; called=[]
        release.run_cmd=lambda *a,**k: (called.append(1) or (0,'',''))
        try:
            try: release.prepublish(a)
            except SystemExit as e: return 'SHA256不一致' in str(e) and not called
            return False
        finally: release.run_cmd=old
check('预检使用的导演包必须与冻结原文哈希一致', refuses_modified_pack)


def missing_project_pack_blocks():
    with tempfile.TemporaryDirectory() as td:
        root, card, draft = setup(td)
        (root/'pack'/'导演包.md').unlink()
        old=release.run_cmd; called=[]
        release.run_cmd=lambda *a,**k: (called.append(1) or (0,'',''))
        try:
            try: release.prepublish(args(root,card,draft))
            except SystemExit as e: return '权威规则包文件不存在' in str(e) and not called
            return False
        finally: release.run_cmd=old
check('项目缺少pack/导演包.md时不得拿工具包自身原文冒充', missing_project_pack_blocks)


def refuses_stale_project_pack():
    with tempfile.TemporaryDirectory() as td:
        root, card, draft = setup(td)
        (root/'pack'/'导演包.md').write_text('stale rulebook',encoding='utf-8')
        old=release.run_cmd; called=[]
        release.run_cmd=lambda *a,**k:(called.append(1) or (0,'',''))
        try:
            try: release.prepublish(args(root,card,draft))
            except SystemExit as e: return '项目pack/导演包.md' in str(e) and 'SHA256不一致' in str(e) and not called
            return False
        finally: release.run_cmd=old
check('项目自己的规则副本过期时阻塞，不以工具包内原文代替', refuses_stale_project_pack)


def deviation_ref_must_be_real_and_project_local():
    with tempfile.TemporaryDirectory() as td:
        root, card, draft = setup(td)
        ledger_dir=root/'ledger'; ledger_dir.mkdir(exist_ok=True)
        record=ledger_dir/'偏差.md'
        record.write_text('## 第0001章\n正文不足最低字数，补写两轮后仍不足，记录本章偏差。\n',encoding='utf-8')
        try:
            release.validate_deviation_reference(root,'ledger/偏差.md#第0001章',1)
        except SystemExit:
            return False
        for bad in ('ledger/missing.md#第0001章','../outside.md#第0001章','ledger/偏差.md#第0002章'):
            try: release.validate_deviation_reference(root,bad,1)
            except SystemExit: continue
            return False
        return True
check('低于L的偏差引用必须真实存在、项目内且定位到本章补写记录', deviation_ref_must_be_real_and_project_local)


def original_scripts_real_pipeline_smoke():
    with tempfile.TemporaryDirectory() as td:
        root, card, draft = setup(td)
        try:
            release.prepublish(args(root,card,draft))
        except SystemExit:
            return False
        gate=root/'log'/'门禁_ch0001.md'
        if not gate.is_file(): return False
        text=gate.read_text(encoding='utf-8')
        return ('步数账：✓' in text and '感知：' in text and '附录1：速查卡与本包版本✓ 一致' in text
                and '预检正文SHA256：' in text and '预检单章卡SHA256：' in text
                and draft.is_file() and not (root/'chapters').exists())
check('真实调用冻结原版lint.py与verify.py gate的端到端冒烟测试', original_scripts_real_pipeline_smoke)



def preflight_with_real_state_event():
    with tempfile.TemporaryDirectory() as td:
        root, card, draft = setup(td)
        with draft.open('a', encoding='utf-8') as f:
            f.write('主角把盖章回执放进背包。\n')
        change = root/'ledger'/'ulf'/'changes'/'ch0001.json'
        ledger.write_json(change, {'schema':'ulf-events-v2','chapter':1,'no_change_reason':'', 'view_change_reason':'', 'checked_dimensions':['spatial','knowledge','memory','relationships','causality'], 'events':[
            {'id':'ch0001-e001','op':'set','kind':'state','path':'/test/baseline','before':'release-flow',
             'after':'receipt-in-bag','reason':'本章取得并收纳盖章回执',
             'causality':{'mode':'autonomous','caused_by':[],'explanation':'主角主动完成索取和收纳回执的行动。'},
             'evidence':{'source':'draft/ch0001.md','anchor':'主角把盖章回执放进背包'}}]})
        old = release.run_cmd
        def stub(command, cwd=None):
            if any(str(x).endswith('lint.py') for x in command):
                return 0, '【字数】300\n【汇总】A类0｜B类超限0项｜结构超限0项｜感知未过0句\n', ''
            stage = Path(command[command.index('--root')+1]); (stage/'log').mkdir(exist_ok=True)
            gate = '步数账：✓ 链条连续（1拍）\n感知：登记0条，断言通过0，未过0\n机检：断言共3项，未过0项\n附录1：速查卡与本包版本✓ 一致（v7.6s 生成）\n'
            (stage/'log'/'门禁_ch0001.md').write_text(gate,encoding='utf-8')
            return 0, 'ch0001 门禁已生成：未过0项\n', ''
        release.run_cmd = stub
        try:
            release.prepublish(args(root,card,draft))
            pending = ledger.read_json(root/'ledger'/'ulf'/'pending'/'ch0001.json')
            return pending['event_count'] == 1 and pending['state_after']['test']['baseline'] == 'receipt-in-bag'
        finally: release.run_cmd = old
check('原发布链确实调用ULF并预检真实状态事件', preflight_with_real_state_event)

failed=0
for name, ok, detail in tests:
    print(('PASS' if ok else 'FAIL')+'｜'+name+(('｜'+detail) if detail else ''))
    failed += not ok
print(f'发布流程检查器测试：{len(tests)-failed}/{len(tests)} 通过；失败 {failed}')
sys.exit(1 if failed else 0)
