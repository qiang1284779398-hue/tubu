#!/usr/bin/env python3
"""Unified package self-test: completeness, hashes, syntax, and regressions."""
from pathlib import Path
import hashlib, py_compile, subprocess, sys, re

ROOT=Path(__file__).resolve().parent.parent
TOOLS=ROOT/'tools'
REQUIRED=[
 '先给Agent.md','操作者只看这个.md','升级说明/升级说明_v8.3.md','升级说明/升级说明_v8.4.md','升级说明/升级说明_v8.5.md','升级说明/升级说明_v8.6.md','升级说明/升级说明_v8.7.md','升级说明/升级说明_v8.8.md','升级说明/升级说明_v8.9.md','升级说明/升级说明_v8.9.1.md','升级说明/升级说明_v8.9.2.md','升级说明/升级说明_v8.9.3.md','project.template.json','log/骰.md',
 'rules/v7.6s-完整规则.md','rules/v8.0-v8.1执行补丁.md','rules/v8.2-速度装载补丁.md','rules/v8.3-发布链可靠性补丁.md','rules/v8.4-ULF连续账本引擎补丁.md','rules/v8.5-叙事世界连续性补丁.md','rules/v8.6-正文变化扫描与事件对照补丁.md','rules/v8.7-单账本快路径补丁.md','rules/v8.8-before自动推导补丁.md','rules/v8.9-感知账与活账补丁.md','rules/v8.9.1-三本活账补丁.md','rules/v8.9.2-活账自更新补丁.md','rules/v8.9.3-卡账同步补丁.md',
 'templates/批次卡模板.md','templates/单章执行卡模板.md','templates/ULF-初始状态模板.json','templates/ULF-章节事件模板.json','templates/章事件计划.template.json','templates/周期观察.template.json','templates/周期申报.template.json','templates/卡注册.template.json',
 'tools/calc.py','tools/compile.py','tools/readrule.py','tools/plancheck.py','tools/cardcheck.py','tools/ledger.py','tools/worldstate.py','tools/change_scan.py',
 'tools/lint.py','tools/readcheck.py','tools/family.py','tools/dice.py','tools/verify.py','tools/releasecheck.py','tools/expression.py','tools/draft_events.py','tools/arith_scan.py','tools/livebook.py','tools/cardbirth.py',
 'tools/selftest.py','tools/machine_signal.py','tools/test_msl.py','tools/test_compile.py','tools/test_plancheck.py','tools/test_cardcheck.py','tools/test_ledger.py',
 'tools/test_verify.py','tools/test_readrule.py','tools/test_releasecheck.py','tools/test_worldstate.py','tools/test_change_scan.py','tools/test_perception.py','tools/test_expression.py','tools/test_arc_gate.py','tools/test_draft_events.py','tools/test_open_ledgers.py','tools/test_arith_scan.py','tools/test_livebook.py','tools/test_cardsync.py','tools/test_gapscan.py','tools/test_bare_dialog.py','tools/test_opening_scan.py','tools/test_seam_scan.py'
]
errors=[]
for rel in REQUIRED:
    if not (ROOT/rel).is_file(): errors.append(f'缺少必需文件：{rel}')

# Exact manifest validation: valid SHA256, no duplicates/path traversal,
# and every distributable regular file appears exactly once.
manifest=ROOT/'SHA256SUMS.txt'
manifest_entries={}
if manifest.exists():
    for line_no,line in enumerate(manifest.read_text(encoding='utf-8').splitlines(),1):
        line=line.strip()
        if not line or line.startswith('#'): continue
        try: digest,rel=line.split('  ',1)
        except ValueError:
            errors.append(f'校验清单第{line_no}行格式错误：{line}'); continue
        if not re.fullmatch(r'[0-9a-f]{64}',digest):
            errors.append(f'校验清单第{line_no}行不是64位小写SHA256：{rel}')
        relpath=Path(rel)
        if relpath.is_absolute() or '..' in relpath.parts or rel.startswith('./'):
            errors.append(f'校验清单含非法相对路径：{rel}')
        if rel in manifest_entries:
            errors.append(f'校验清单存在重复对象：{rel}')
        manifest_entries[rel]=digest
        target=ROOT/rel
        if not target.is_file():
            errors.append(f'校验对象缺失：{rel}'); continue
        actual=hashlib.sha256(target.read_bytes()).hexdigest()
        if actual!=digest: errors.append(f'SHA256不匹配：{rel}')
else:
    errors.append('缺少 SHA256SUMS.txt，无法完成包内文件完整性核对')

def distributable_files():
    items=[]
    for p in ROOT.rglob('*'):
        if not p.is_file() or p==manifest: continue
        if '__pycache__' in p.parts or p.suffix=='.pyc' or p.name=='.DS_Store': continue
        items.append(p.relative_to(ROOT).as_posix())
    return set(items)

actual_files=distributable_files()
manifest_files=set(manifest_entries)
for rel in sorted(actual_files-manifest_files): errors.append(f'文件未纳入SHA256清单：{rel}')
for rel in sorted(manifest_files-actual_files): errors.append(f'SHA256清单存在包外/非分发对象：{rel}')

pyfiles=sorted(TOOLS.glob('*.py'))
for p in pyfiles:
    try: py_compile.compile(str(p),doraise=True)
    except Exception as e: errors.append(f'Python语法失败：{p.name}：{e}')

startup=(ROOT/'先给Agent.md').read_text(encoding='utf-8') if (ROOT/'先给Agent.md').is_file() else ''
for required_phrase in ('pack/导演包.md','原样复制','E.0 E.4 E.6 E.7 E.11','releasecheck.py prepublish','releasecheck.py postpublish','ledger.py status','GLOBAL_FINGERPRINT','ulf-events-v2','checked_dimensions','kind=character','migrate-world','v8.5-叙事世界连续性补丁.md','v8.6-正文变化扫描与事件对照补丁.md','v8.7-单账本快路径补丁.md','v8.8-before自动推导补丁.md','before_auto','不要手填before','CHANGE_FASTCHECK','CHANGE_HINT','不要再建立第二套候选确认表','change_scan.py scan/audit'):
    if required_phrase not in startup: errors.append(f'启动说明缺少必要流程：{required_phrase}')
ref_pattern=re.compile(r'(?<![\w`])((?:rules|tools|templates)/[\w./\-\u4e00-\u9fff]+\.(?:md|py|json|txt))')
scan_files=list(ROOT.glob('*.md'))+list((ROOT/'rules').glob('*.md'))+list((ROOT/'templates').glob('*.md'))+list(TOOLS.glob('*.py'))
for source_file in scan_files:
    try: content=source_file.read_text(encoding='utf-8')
    except Exception: continue
    for match in ref_pattern.finditer(content):
        rel=match.group(1)
        if not (ROOT/rel).is_file(): errors.append(f'包内路径引用不存在：{source_file.relative_to(ROOT)} -> {rel}')

# Six original v7.6s scripts must remain byte-identical to Appendix 3.
rulebook=ROOT/'rules'/'v7.6s-完整规则.md'
if rulebook.is_file():
    source=rulebook.read_text(encoding='utf-8')
    for name in ('calc.py','lint.py','verify.py','dice.py','family.py','readcheck.py'):
        pattern=rf'#### 文件：tools/{re.escape(name)}[^\n]*\n\n```python\n(.*?)\n```'
        match=re.search(pattern,source,re.S)
        tool=TOOLS/name
        if not match:
            errors.append(f'v7.6s附录3缺少原脚本代码块：{name}')
        elif not tool.is_file() or tool.read_text(encoding='utf-8') != match.group(1)+'\n':
            errors.append(f'原v7.6s脚本与附录3不一致：{name}')
else:
    errors.append('缺少v7.6s完整规则原文，无法核对原脚本')

if errors:
    for e in errors: print('FAIL｜'+e)
    print(f'自测未通过：{len(errors)}项；停止使用工具包')
    sys.exit(1)

print(f'PASS｜必需文件完整：{len(REQUIRED)}项')
print(f'PASS｜SHA256清单完整：{len(manifest_entries)}项（无遗漏、无重复、哈希匹配）')
print(f'PASS｜Python语法检查：{len(pyfiles)}个脚本')
print('PASS｜v7.6s六个原始脚本与附录3逐字节一致')

failed=0
for script in ('test_compile.py','test_plancheck.py','test_cardcheck.py','test_verify.py','test_readrule.py','test_ledger.py','test_releasecheck.py','test_worldstate.py','test_change_scan.py','test_perception.py','test_expression.py','test_arc_gate.py','test_draft_events.py','test_open_ledgers.py','test_arith_scan.py','test_livebook.py','test_cardsync.py','test_gapscan.py','test_bare_dialog.py','test_opening_scan.py','test_seam_scan.py','test_msl.py'):
    p=subprocess.run([sys.executable,str(TOOLS/script)],cwd=str(ROOT),capture_output=True,text=True)
    print(f'--- {script} ---')
    if p.stdout: print(p.stdout.rstrip())
    if p.returncode:
        failed+=1
        if p.stderr: print(p.stderr.rstrip())
        print(f'FAIL｜{script} 退出码 {p.returncode}')
    else:
        print(f'PASS｜{script}')
if failed:
    print(f'自测未通过：{failed}个测试套件失败；停止使用工具包')
    sys.exit(1)
print('总自测通过：文件完整性、全量SHA256、语法、编译器、计划检查器、单章卡、规则定位、原版门禁、ULF连续性与单账本快路径回归全部通过。')
