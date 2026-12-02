#!/usr/bin/env python3
"""End-to-end smoke tests for the frozen v7.6s verify.py release gate."""
from pathlib import Path
import subprocess, sys, tempfile

ROOT=Path(__file__).resolve().parent.parent
VERIFY=ROOT/'tools'/'verify.py'

def make_project(root):
    for d in ('pack','state','bible','ledger','log','plan','chapters/vol01','summary','draft'):
        (root/d).mkdir(parents=True,exist_ok=True)
    source=(ROOT/'rules'/'v7.6s-完整规则.md').read_text(encoding='utf-8')
    (root/'pack'/'导演包.md').write_text(source,encoding='utf-8')
    paras=[]
    for i in range(35):
        paras.append(f'第{i+1}次记录里，值班员把门口的纸牌翻到背面，核对编号，再沿着走廊走到值班台。他没有跳过任何一步，而是把刚才看见的变化写进交接簿。交接簿放在桌面左侧，笔压在封皮上，窗外的雨声没有停。')
    (root/'chapters/vol01/ch0001.md').write_text('第0001章 测试章\n\n'+'\n\n'.join(paras),encoding='utf-8')
    (root/'draft/ch0001.beat.md').write_text('第1章节拍纸\n步数账\n值班台→走廊｜4步\n走廊→门口｜6步\n门口→走廊｜6步\n走廊→值班台｜4步\n',encoding='utf-8')
    (root/'summary/vol01.md').write_text('ch0001｜测试章｜约1500字｜第三人称｜值班员完成巡查并记录变化｜值班台｜无｜平稳/收束\n',encoding='utf-8')
    (root/'ledger/状态与墓碑.md').write_text('ch0001 末：值班员｜值班台｜交接簿｜已记录门口变化\n',encoding='utf-8')
    (root/'state/RESUME.md').write_text('最后已发章号：ch0001\n下一章号：ch0002\n',encoding='utf-8')
    (root/'state/CONTROL.md').write_text('门禁起始章：1\n',encoding='utf-8')
    (root/'state/ENV.md').write_text('C6：可\n',encoding='utf-8')
    for f in ('02_规则册.md','04_人物册.md','05_声音圣经.md'):
        (root/'bible'/f).write_text('测试用非空占位资料。\n',encoding='utf-8')

def run(root, command):
    return subprocess.run([sys.executable,str(VERIFY),command,'--root',str(root),'--floor','1000'],capture_output=True,text=True)

def test_gate_and_state_pass():
    with tempfile.TemporaryDirectory() as td:
        root=Path(td); make_project(root)
        gate=run(root,'gate')
        gatefile=root/'log'/'门禁_ch0001.md'
        if gate.returncode or not gatefile.is_file(): return False
        g=gatefile.read_text(encoding='utf-8')
        if '未过0项' not in g or '附录1：速查卡与本包版本✓ 一致' not in g: return False
        state=run(root,'state')
        return state.returncode==0 and '【体检】通过 14/14' in state.stdout

def test_missing_gate_is_blocked():
    with tempfile.TemporaryDirectory() as td:
        root=Path(td); make_project(root)
        result=run(root,'state')
        return result.returncode!=0 and '门禁记录' in result.stdout and '缺文件' in result.stdout

def test_missing_pack_is_blocked():
    with tempfile.TemporaryDirectory() as td:
        root=Path(td); make_project(root)
        (root/'pack'/'导演包.md').unlink()
        result=run(root,'gate')
        gatefile=root/'log'/'门禁_ch0001.md'
        return result.returncode!=0 and gatefile.is_file() and '附录1：速查卡与本包版本✗ 不一致或缺包' in gatefile.read_text(encoding='utf-8')

tests=[
 ('v7.6s门禁生成＋工作区体检端到端通过',test_gate_and_state_pass),
 ('缺失门禁记录被工作区体检拦截',test_missing_gate_is_blocked),
 ('缺失原包被门禁拦截',test_missing_pack_is_blocked),
]
failed=0
for name,fn in tests:
    try: ok=bool(fn()); detail=''
    except Exception as e: ok=False; detail=f'{type(e).__name__}: {e}'
    print(('PASS' if ok else 'FAIL')+'｜'+name+(('｜'+detail) if detail else ''))
    failed+=not ok
print(f'v7.6s verify端到端测试：{len(tests)-failed}/{len(tests)} 通过；失败 {failed}')
sys.exit(1 if failed else 0)
