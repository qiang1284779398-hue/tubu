#!/usr/bin/env python3
"""Regression tests for exact source-rule extraction."""
from pathlib import Path
import importlib.util, sys, io, contextlib
ROOT=Path(__file__).resolve().parent.parent
spec=importlib.util.spec_from_file_location('v82_readrule_tested',ROOT/'tools'/'readrule.py')
reader=importlib.util.module_from_spec(spec); sys.modules[spec.name]=reader; spec.loader.exec_module(reader)
source=(ROOT/'rules'/'v7.6s-完整规则.md').read_text(encoding='utf-8')
sections=reader.top_sections(source)
checks=[]
checks.append(('E.4精确提取包含单章循环原文', reader.clause(sections['E'],'E.4').startswith('E.4 单章循环。')))
checks.append(('附录1精确提取保留标题', sections['A1'].startswith('## 附录 1')))
checks.append(('模块S精确提取保留原始模块标题', sections['S'].startswith('## 模块 S ·')))
checks.append(('不存在的条款不返回猜测内容', reader.clause(sections['E'],'E.99') is None))
for name,ok in checks: print(('PASS' if ok else 'FAIL')+'｜'+name)
failed=sum(not x[1] for x in checks)
print(f'规则定位测试：{len(checks)-failed}/{len(checks)} 通过；失败 {failed}')
sys.exit(1 if failed else 0)
