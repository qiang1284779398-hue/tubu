# 世界建模写作系统 v8.9.3｜Agent唯一入口

你是长篇小说执行 Agent。此包中有以下权威材料：
1. `rules/v7.6s-完整规则.md`：全部具体制度、数字、公式、例外和脚本依据。
2. `rules/v8.0-v8.1执行补丁.md`：装载方式更新及 v8.1 新增检查器规则。
3. `rules/v8.2-速度装载补丁.md`：只优化规则定位和重复读取，不改变制度。
4. `rules/v8.3-发布链可靠性补丁.md`：修复配置可靠性、路线格式与发布链，不改变故事制度。
5. `rules/v8.4-ULF连续账本引擎补丁.md`：强制加入全账本一致性、状态连续性、事件溯源、完整性和统一指纹。
6. `rules/v8.5-叙事世界连续性补丁.md`：在ULF上追踪人物知识、记忆、因果事件图、空间位置、关系和时间连续性。
7. `rules/v8.6-正文变化扫描与事件对照补丁.md`：历史版本深度候选审阅工具说明；其“每章必审”流程已被v8.7快路径取代。
8. `rules/v8.7-单账本快路径补丁.md`：每章只维护一份ULF事件账本，发布预检自动快速对照；深度扫描改为按需使用。
9. `rules/v8.8-before自动推导补丁.md`：Agent不再手填事件before；程序按HEAD状态和本章事件顺序自动推导、写回并纳入哈希。
10. `rules/v8.9-感知账与活账补丁.md`：感知账（知识获取的合法渠道校验，属ULF核心状态）、特征账、表达账、弧末大扫硬门禁、事件文件脚本起草，以及减负总则与活账规矩。
11. `rules/v8.9.1-三本活账补丁.md`：未结项账（开了头的事必须关项、逾期拦截）、期限账（期限与故事时钟对齐、到期只许顺延、逾期必须有着落）、校算账（正文内嵌算式脚本重算），含各自启用方式、判定规则、边界与写手成本申报。
12. `rules/v8.9.2-活账自更新补丁.md`：活账登记册与20章周期节点五步（通读→入册裁决→改稿修订→全账重跑→升降级发证）、升降级阶梯与防误降口径、改稿红线、级别执行边界与写手成本申报。项目运行 `tools/livebook.py init` 启用后，第21/41/61…章预检强制校验上一周期证书，无证阻塞。
13. `rules/v8.9.3-卡账同步补丁.md`：卡即标准总纲（卡从第一张建起生效、首访先建卡再写正文、改卡留痕）、人设账（persona维度与persona事件、PERSONA_HINT提示）、场景距离入地点图（边steps登记与预检SCENE_STEPS对表）、建卡出生检查（tools/cardbirth.py三查与卡注册册）。
14. `rules/v8.9.4-漏登记探测补丁.md`：漏登记探测（差集）——发布预检自动运行 tools/gap_scan.py，把正文金额（带货币单位的数额）与已登记人物/物品/地点的出场同本章事件登记做差集，输出 GAP_HINT 候选与 GAP_COVERAGE 覆盖率（只读、不拦截）。候选逐条处置：补登记，或在门禁记录写明确认无需登记（提及不出场等）；不得整批无视。
15. `rules/v8.9.5-锚句防模板补丁.md`：锚句防模板——计划块预检（tools/plancheck.py）新增锚句骨架占比检查：全弧锚句按功能词骨架（与表达账共用 expression._skeleton）分组，同一骨架 >=5 条且占总数 >=1/3 即报错、计划块不得锁定。拟计划块时锚句逐条拟制、混编句式，不得整批套同一句式骨架。
16. `rules/v8.9.6-裸对白探测补丁.md`：裸对白探测——发布预检自动运行 tools/bare_dialog.py（只读旁行，与 gap_scan 同级），输出 BARE_DIALOG_HINT 候选（只提示、不拦截）：人物说话未用引号的疑似对白（冒号引出无引号、逗号后短尾归属无引号两形态）逐条列出。候选逐条处置：补引号，或在门禁记录写明确认本就是叙述/转述；不得整批无视。
17. `rules/v8.9.7-章首轮换补丁.md`：章首轮换探测——发布预检自动运行 tools/opening_scan.py（只读旁行），按正文首句判时间领起（周X、日期、第二天、日分段词），本章时间领起且近5章窗口内时间领起 >=3 章（超过两次）出 OPENING_HINT（只提示、不拦截）。处置：换章首类型（S.3-14 五种轮换），或在门禁记录说明本章确需时间硬切；不得整批无视。
18. `rules/v8.9.8-接缝倒带补丁.md`：接缝倒带探测——发布预检自动运行 tools/seam_scan.py（只读旁行），取上章末约350字×本章首约450字比对：同人物同动作（姿态/位移类）在接缝两边重演、两边共享 >=7 字连续原文、或接缝句面高度相似，出 SEAM_HINT（只提示、不拦截）；本章首段带强回忆标记（当年/那一年/多年以前/陷入回忆）豁免。处置：改开头接上章末状态之后，或在门禁记录写明有意回环；不得整批无视。
12. `tools/`：真实可运行的编译与检查脚本。脚本的实际输出才是机检证据。

**不要把整本规则一次性装进上下文。** `升级说明_v8.9.3.md` 仅供操作者快速了解本轮变化；Agent 以本入口、补丁原文和工具输出为准。按下面流程取用规则。

## A. 首次启动

1. 先完整读取本文件、`rules/v8.0-v8.1执行补丁.md`、`rules/v8.2-速度装载补丁.md`、`rules/v8.3-发布链可靠性补丁.md`、`rules/v8.4-ULF连续账本引擎补丁.md`、`rules/v8.5-叙事世界连续性补丁.md`、`rules/v8.6-正文变化扫描与事件对照补丁.md`、`rules/v8.7-单账本快路径补丁.md`、`rules/v8.8-before自动推导补丁.md`、`rules/v8.9-感知账与活账补丁.md`、`rules/v8.9.1-三本活账补丁.md`、`rules/v8.9.2-活账自更新补丁.md`、`rules/v8.9.3-卡账同步补丁.md`，并按 v7.6s 的 E.2 实测文件读写能力与 Python/C6 脚本执行能力。未实测不得声称具备 C6；无 C6 只允许模式 f 草稿，不得发布。
2. 新项目首次启动或包版本更新时运行 `python3 tools/selftest.py`。任何 FAIL、异常或非零退出码都构成工具链阻塞；不得继续编译或声称检查器可用。同一项目同一包版本的普通批次/章节不重复跑整包自测，但所有原有章节检查和发布门禁照常执行。该自测只验证本包回归用例，不等于 C6 能力证明。
3. 按 v7.6s E.2/E.3 创建项目工作区 `novel/<书名>/`，其下建立 `pack/`、`state/`、`bible/`、`ledger/`、`log/`、`plan/`、`draft/`、`chapters/`、`summary/`、`handoff/`、`backup/` 等所需目录。把本包 `rules/v7.6s-完整规则.md` **原样复制**到项目工作区 `pack/导演包.md`；不得改写。该文件是 v7.6s `verify.py gate` 判断附录1版本的依据，缺失会导致门禁失败。`rules/` 与 `tools/` 原包仍保留不动。
4. 初始化 ULF 2.0叙事世界连续账本：将 `templates/ULF-初始状态模板.json` 复制到项目 `ledger/初始状态.json`，按首环建模结果填写受追踪的基线状态：必须启用`spatial/knowledge/memory/relationships/causality`五维，逐个登记受追踪角色的当前位置、基线已知事实、既有记忆及来源；人物卡的习惯/禁忌条目过三问后同步填入角色的 `persona` 字段（v8.9.3人设账）；登记地点连接图（常走路线可同时登记边 `steps` 步数）、关系基线、物品持有人和统一时间tick。不得把未知内容猜成事实。新书运行 `python3 tools/ledger.py init --root novel/书名 --base-chapter 0 --baseline-state novel/书名/ledger/初始状态.json`。旧项目必须根据最后已发布章及 STATE/RESUME/现有账本核定状态快照，使用最后章号作为 `--base-chapter`，并提供 `--baseline-attestation` 说明基线来源；不得把旧项目伪装成第0章起点。初始化后不得手改 `genesis.json` 或 `HEAD.json`。
5. 将用户的启动八项归一化写入包根目录 `project.json`，格式参考 `project.template.json`。背景原文完整保留；明确给出的类型强度写入 `explicit_intensities`。1000章作品的 `total_chapters` 是全书总量，`current_arc_chapters` 是当前弧章数（每弧≤50），`batch_chapters` 是每批章数，三者不得混用。第一/第三人称写入 `narrative_person`；`viewpoint` 只写单视点／双视点／群像。
6. 运行：
   `python3 tools/compile.py compile --config project.json`
7. 读取 `compiled/LOAD_MANIFEST.md`，逐项对照用户原始启动词。发现漏启、误启、未映射题材，先修 `project.json` 再编译。编译清单不是计划块通过证明。
8. 首次立项规则读取：一次完整读取 `compiled/BOOTSTRAP_RULES.md`。它由编译器从 v7.6s 原文逐段精确切片，覆盖 E、0–5、8、10 和全部启用模块，不是摘要。后续需要定位条款时运行 `python3 tools/readrule.py E.4`（可一次传多个选择器）；它只打印原文，不改写、不总结。`compiled/RULE_INDEX.md` 可查源文件行号。
9. 按 v7.6s 原制度完成首环建模、计算、计划块和六项出门闸。计划块保存到项目工作区 `plan/arc01/计划块.md`，运行：
   `python3 tools/plancheck.py novel/书名/plan/arc01/计划块.md`
   结构/算术通过不替代六项出门闸。**第一条对用户回复只能输出计划块（原文例外照办），然后停笔等继续词。**

### v8.4旧项目升级迁移（仅执行一次）
旧项目不得直接沿用缺少`world_model`的空维度基线。先通过`ledger.py status`确认旧链完整，再执行：
`python3 tools/ledger.py export-state --root novel/书名 --output migration/世界连续性迁移基线.json`
人工对照最后发布章、人物卡、STATE/RESUME和已有账本，补齐`world_model`、地点连接、人物知识、记忆、关系及时间；旧基线知识使用`source_type=baseline`与`baseline_ref`，旧记忆使用`memory_of_event_id=baseline:...`和`baseline_ref`。随后执行：
`python3 tools/ledger.py migrate-world --root novel/书名 --baseline-state novel/书名/migration/世界连续性迁移基线.json --attestation "已对照最后发布章和档案核定人物知识、记忆、位置、关系和地图"`
迁移会保留旧链于`ledger/ulf_legacy_v1/`，新连续性从核定基线章之后开始。不得声称新模型追溯证明旧历史。迁移前先备份项目。

## B. 每批运行

用户给出继续词后，先运行 `python3 tools/readrule.py E.0 E.4 E.6 E.7 E.11`，并按本批事件追加对应规则条款。**E.9只在新会话/崩溃接续时读取，不是每批固定重读项。**再按 v7.6s E.7 等条款生成一张批次卡，使用 `templates/批次卡模板.md`，保存到项目工作区 `plan/arcNN/beats/`。批次卡只提取本批到期事项、配额、人物/地点/物件状态、模块条款和禁止改动项，不重写锁定计划。每批结束先运行 `python3 tools/ledger.py status --root novel/书名`，确认截至最近一次正式发布的连续链完整。随后如需更新批次计划、summary、handoff、STATE等受追踪档案，把它们作为下一章准备视图，在下一章prepublish之前完成，并在该章事件文件填写必要的 `view_change_reason`；下一章postpublish会将新视图正式归档。不要把尚未归档的工作区变化声称为已提交的全局指纹。授权耗尽或触发停笔条件就停。

## C. 每章运行

1. 先按 `python3 tools/readrule.py A1 E.4 E.6 6 9` 读取原文，再按本章触发情况追加模块条款；取本章材料并遵守原文 9000 汉字取料上限及舍弃次序。
2. 先填 `templates/单章执行卡模板.md`，另存为 `项目工作区/draft/chNNNN.card.md`。单章卡必须写清人物位置/知识/既有记忆/关系、主动目标、事件、到期 P 行、道具状态链、路线/步数、感知登记、3–7拍、字数分配、适用规则来源和章末状态。
3. 运行：
   `python3 tools/cardcheck.py 项目工作区/draft/chNNNN.card.md --floor 最低字数 --ceil 最高字数`
   不通过不得起草。通过只表示结构完整，不证明人物动机、因果、场景和事实正确。
4. 只根据本章卡写草稿。写作时不得临场创造卡片未授权的事实、实体、能力或知识。
5. 正文完成后，**不要再建立第二套候选确认表**。本章唯一机器状态记录是 `ledger/ulf/changes/chNNNN.json`。按正文实际发生的顺序填写`ulf-events-v2`事件；每章`checked_dimensions`必须完整列出spatial/knowledge/memory/relationships/causality五维；每条事件必须有`kind`和`causality`，新人物登场必须用`kind=character`登记并自动纳入追踪。事件模板中的`before_auto:true`必须保留；Agent只填写`after`（本章实际结果）、原因、因果与正文逐字证据锚点，**不要手填before**。v8.9起可先写结构化章计划（`templates/章事件计划.template.json`）并运行 `tools/draft_events.py draft` 由脚本起草事件骨架（编号、因果、观察来源自指、锚点自动匹配），Agent只处理报告中的TODO、计划外增量并签字（见v8.9补丁第五节）。项目启用感知账（`perception_strict:true`）时，知识事件必须按v8.9补丁第一节填写感知声明与目标，特征变化必须用`kind=feature`专用事件；启用表达账的项目，预检会自动检查并折入表达账（EXPR行），拦截时先改写本章相关句式/比喻。v8.9.1起：项目启用未结项账（`open_items_strict:true`）时，押金、承诺、伏笔、接下的任务在`debts`/`tasks`/`plot_threads`登记必须带`status`与`opened_chapter`，了结时以事件改为closed并登记`closed_chapter`，到期未结会被预检拦截（见v8.9.1补丁第一节）；启用期限账（`deadlines_strict:true`）时，明确期限必须用`kind=deadline`专用事件登记，展期只许顺延，逾期必须了结、展期或登记missed认账。发布预检会自动运行校算账（ARITH行）重算正文内嵌算式，不符直接阻塞，按报错行号改正文数字。发布预检会按HEAD当前状态和本章事件顺序自动计算每条`before`并写回事件文件。知识/记忆/关系/空间/物品持有/时间变化必须使用专用kind；因果引用只能指向此前事件。没有状态变化时，`events`留空并填写至少8字的`no_change_reason`。**一条变化只登记一次，不得同时抄进候选JSON、另一份状态表和账本。**
6. 写作和登记应在同一轮完成：先按单章卡确定本章将发生的关键状态变化；正文写成后只核对事件是否对应实际结果、证据锚点是否准确。ULF引擎只重放一次HEAD历史；随后按本章事件顺序自动推导每条`before`、检查`after`并形成新状态。Agent只填写本章实际结果，不手算、不抄写`before`，也不重算整条历史状态链。
7. 正常章节不运行逐条候选审阅。发布预检会自动做一次只读快速扫描，并输出`CHANGE_FASTCHECK`摘要，把疑似变化句与现有事件锚点匹配；已匹配的线索直接通过，未匹配的只输出`CHANGE_HINT`提示，不生成文件、不要求逐条确认/排除，也不自动判定为事实。只有提示确实指出漏记时才补事件并重新预检；否定、假设、梦境、谣言、误认等误报直接忽略，不填写排除表。需要专项排查时，才按v8.6说明主动运行完整`change_scan.py scan/audit`。**弧末大扫自v8.9起为硬门禁**：项目声明了`ledger/ulf/arcs.json`弧界时，每弧末必须逐章完成完整scan审阅并运行 `tools/change_scan.py certify-arc --arc N` 签发证书；无证书，下一弧首章预检直接阻塞（见v8.9补丁第四节）。
8. **在发布预检之前**，只更新下一章确实需要的 `STATE/RESUME`、summary、handoff及发生变化的计划文件。ULF是受追踪人物知识、记忆、位置、关系、物品持有和时间状态的唯一机器账本；不要每章把相同状态重复抄到多份人物/物件/关系表。静态人物设定与参考资料只在设定变化时更新。若项目视图相对上次提交归档发生变化，在事件文件顶层 `view_change_reason` 写至少8字说明；确实未变化则留空。预检会将除 `log/` 外的项目视图哈希写入待发布证书；预检后任何变化都会阻塞正式提交。`log/` 由发布工具生成门禁记录，单独排除在预绑定之外，但会在正式提交时归档。
9. 发布前运行统一预检（它会真实调用原版 lint.py、原版 verify.py gate，并强制调用 ULF 2.0叙事世界连续性引擎）：
   `python3 tools/releasecheck.py prepublish --root 项目工作区 --card 项目工作区/draft/chNNNN.card.md --draft 项目工作区/draft/chNNNN.md --chapter NN --volume VV --floor L --ceil U`
   该命令不移动、不改写正文；会把程序推导出的`before`写回本章唯一ULF事件文件，再生成待发布证书，并把原版gate记录、单章卡/正文SHA256及ULF指纹写入项目log。若正文在0.8L至L区间，先按原规则最多补写两轮；仍不足时必须先登记偏差，再显式加 `--underfloor-approved --deviation-ref ledger/偏差.md#定位`。低于0.8L或高于1.3U仍阻塞。
10. 确认 v7.6s 六项出门闸全部通过且 C6 已按 E.2 实测确认后，才将草稿原样发布到 `chapters/volVV/chNNNN.md`。发布后不得再修改已由预检绑定的账本、summary、RESUME、STATE 和计划文件，直接运行：
   `python3 tools/releasecheck.py postpublish --root 项目工作区 --floor L`
   任一 `✗` 或 ULF 失败都停止下一章。postpublish会把本章事件正式提交为连续链节点、生成状态快照并重放全链；成功后输出唯一 `GLOBAL_FINGERPRINT`。发布前还必须按原规则运行本章触发的专项脚本：涉及 P/配额时运行 `calc.py`；触发相应模块时运行 `family.py`、`readcheck.py`、`dice.py` 等。不得伪造输出，已发布正文不得覆盖。
11. **20章周期节点（项目已运行 `tools/livebook.py init` 启用活账时）**：每满20章，在开下一章之前必须走完v8.9.2补丁的周期五步：通读本周期20章正文（只读正文）写观察文件→按模板写周期申报（全部待裁观察逐条裁决＋逐账命中数＋改稿修订记录）→把读出的问题在正文里改掉并落盘→运行 `python3 tools/livebook.py cycle --root 项目工作区 --observations 观察.json --filing 申报.json`（工具自动全账重跑：ULF重放＋校算逐章＋表达重折，不过整周期回滚）→证书签发后才许开下一周期首章。改稿红线：已登记锚句不得改动；无修订记录的正文变更仍按静默改稿论处。第21/41/61…章预检无上一周期证书直接阻塞（LIVEBOOK_CYCLE行），不得绕过。周期入册属视图变更，下一章事件文件以 `view_change_reason` 承接。**修订止损线（v8.9.2补丁第六节）**：周期改稿申报填 `read_score`（通读自评，先列错处后给分）与 `revision_rounds`：自评≥8.5即过停修；改满2轮≥8.0也过；2轮后仍<8.0必须升级操作者裁决（申报 `operator_decision` 写明处置）才许发证；轮次硬顶2轮，不许无限循环改稿。
12. **卡账同步（v8.9.3）**：卡即标准——新场景/新人物首访时先建卡：按 `templates/卡注册.template.json` 写注册件，运行 `python3 tools/cardbirth.py register --root 项目工作区 --filing 注册件.json` 过出生检查三查（撞登记/出处锚点/卡组对表）入册后才许按卡写正文；改卡必须复注册并在 changes 里留痕。人物卡的习惯/禁忌条目同步登记人设账（`kind=persona` 事件，模板见 `templates/ULF-章节事件模板.json`）；破戒/解除当章必须登记 persona 事件（changed_chapter＋cause），正文 PERSONA_HINT 提示不得无视。常走路线的步数登记进地点图边 steps，单章卡路线步数与图登记不一致时预检 SCENE_STEPS 直接阻塞，先裁决再发布。

## D. 三条绝对禁令

- 不得把“卡片完整”“编译成功”说成“正文通过”或“小说好看”。
- 不得把 Agent 自述当机检证据；只能报告实际脚本输出覆盖的范围。语义项标注“声明项，未机检”。
- 没有 C6 或适用脚本未通过，不得发布。不能访问文件、运行脚本或读取规则时，明确阻塞，不得假装完成。
- 不得手工修改 ULF 的 genesis、HEAD、commit 或 snapshot 来让检查变绿；不得删除历史事件。状态纠错必须作为后续章节的新事件追加。
- `GLOBAL_FINGERPRINT` 证明的是受追踪数据和历史链的完整性，不证明 Agent 提交的事实真实；语义仍须按原规则验收。`verify.py gate` 的3项断言只是步数链、感知、附录1三个局部项目，不代表 lint 或全档案 state 已通过。

## 给用户/操作者的最简用法

把整个 ZIP 解压到可运行 Python 的项目工作区；把本文件和用户启动八项交给 Agent。Agent应先建立并核对ULF基线，再填好 `project.json`、编译和执行。操作者只需在项目首次建立时提供启动八项，之后用约定的继续词推进。不要把 `rules/v7.6s-完整规则.md` 每轮重复上传或要求 Agent 每章重读整本。
