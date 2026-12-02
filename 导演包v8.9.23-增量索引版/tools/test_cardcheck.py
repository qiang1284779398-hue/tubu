#!/usr/bin/env python3
"""Single-chapter card regression tests."""
from pathlib import Path
import importlib.util,sys,tempfile
ROOT=Path(__file__).resolve().parent.parent
spec=importlib.util.spec_from_file_location('v83_cardcheck_tested',ROOT/'tools'/'cardcheck.py')
cardcheck=importlib.util.module_from_spec(spec); sys.modules[spec.name]=cardcheck; spec.loader.exec_module(cardcheck)
def run(text):
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'card.md'; p.write_text(text,encoding='utf-8')
        return cardcheck.run(p,300,300)[0]
def valid():
    return """# 单章执行卡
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
tests=[]
def check(n,fn):
    try: ok=bool(fn()); detail=''
    except Exception as e: ok=False; detail=f'{type(e).__name__}: {e}'
    tests.append((n,ok,detail))
check("完整合法单章卡通过",lambda:len(run(valid()))==0)
check("缺少字段被拦截",lambda:any('缺字段' in e for e in run(valid().replace('- 章末状态：主角持有盖章回执，仍在公司大厅\n',''))))
check("重复字段被拦截",lambda:any('字段重复' in e for e in run(valid().replace('- 章号/标题：第0001章 门口的电话','- 章号/标题：第0001章 门口的电话\n- 章号/标题：第0001章 重复标题'))))
check("两拍卡被拦截",lambda:any('行数应为3–7' in e for e in run(valid().replace('  - 拍3｜大厅｜拿到回执｜主管要求补材料｜主角补齐材料→盖章｜回执盖章｜FACT｜印泥气味｜100\n',''))))
check("节拍字数不等于目标字数被拦截",lambda:any('节拍字数合计' in e for e in run(valid().replace('拍3｜大厅｜拿到回执｜主管要求补材料｜主角补齐材料→盖章｜回执盖章｜FACT｜印泥气味｜100','拍3｜大厅｜拿到回执｜主管要求补材料｜主角补齐材料→盖章｜回执盖章｜FACT｜印泥气味｜99'))))
def bad_pointer():
    t=valid().replace('- 到期P行：无到期行','- 到期P行：\n  - P01｜回执编号｜老板签字了｜回执从未签变为已签｜拍1')
    return any('指针不是锚句连续子串' in e for e in run(t))
check("P指针不在锚句内被拦截",bad_pointer)
def duplicate_p():
    t=valid().replace('- 到期P行：无到期行','- 到期P行：\n  - P01｜回执编号｜回执编号已经从草稿变为正式件｜正式回执落入主角手中｜拍1\n  - P01｜签字位置｜签字位置已经从空白变为已签｜对应位置出现签名｜拍2')
    return any('编号重复' in e for e in run(t))
check("重复P编号被拦截",duplicate_p)
def route_break():
    t=valid().replace('公司门口→公司门口｜0步','公司门口→前台｜12步\n  - 大厅→办公室｜8步')
    return any('路线断链' in e for e in run(t))
check("场景路线断链被拦截",route_break)
def route_format():
    t=valid().replace('公司门口→公司门口｜0步','公司门口｜0步｜公司门口')
    return any('格式必须为' in e for e in run(t))
check("旧式路线列序与原门禁不一致时被拦截",route_format)
def missing_route():
    t=valid().replace('- 步数账/场景路线：\n  - 公司门口→公司门口｜0步','- 步数账/场景路线：无')
    return any('必须至少登记一条' in e for e in run(t))
check("路线缺失被拦截",missing_route)
def missing_lint():
    t=valid().replace('lint.py chapter draft/ch0001.md；verify.py state 与 verify.py gate','仅检查正文')
    return any('必须明确列出 lint.py 与 verify.py' in e for e in run(t))
check("缺少发布机检输入被拦截",missing_lint)
check("缺少适用性扫描被拦截",lambda:any("缺字段：适用性扫描" in e for e in run(valid().replace("- 适用性扫描：通用条款=E.4；事件触发=索要工资；已启用模块=M/S；交叉引用/例外=无（核查本章引用，无额外例外）；不确定项=按适用读取\n", ""))))
check("感知对象名不含箭头以免旧gate误判路线",lambda:any('对象名不得含→' in e for e in run(valid().replace('公司门口→公司门口｜0步','公司门口→公司门口｜0步').replace('无感知登记','无感知登记').replace('- 感知登记：无感知登记','- 感知登记：公司门口→前台｜看｜2步｜细节'))))

def empty_scan_entries():
    text=valid().replace('通用条款=E.4；事件触发=索要工资；已启用模块=M/S；交叉引用/例外=无（核查本章引用，无额外例外）；不确定项=按适用读取', '通用条款=；事件触发=；已启用模块=；交叉引用/例外=；不确定项=按适用读取')
    return any('栏目不得留空' in e for e in run(text))

check('适用性扫描五个栏目不能只留空占位', empty_scan_entries)

def no_without_reason():
    text=valid().replace('交叉引用/例外=无（核查本章引用，无额外例外）','交叉引用/例外=无')
    return any('必须附核查依据' in e for e in run(text))
check('适用性扫描的无/不适用必须附核查依据', no_without_reason)

failed=0
for name,ok,detail in tests:
    print(('PASS' if ok else 'FAIL')+'｜'+name+(('｜'+detail) if detail else ''))
    failed+=not ok
print(f'单章卡检查器测试：{len(tests)-failed}/{len(tests)} 通过；失败 {failed}')
sys.exit(1 if failed else 0)
