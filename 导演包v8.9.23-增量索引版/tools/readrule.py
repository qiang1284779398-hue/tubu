#!/usr/bin/env python3
"""Print exact v7.6s source sections by stable selector; never summarizes rules."""
from pathlib import Path
import re, sys
ROOT=Path(__file__).resolve().parent.parent
SOURCE=ROOT/'rules'/'v7.6s-完整规则.md'

def top_sections(text):
    lines=text.splitlines(keepends=True); heads=[]
    for i,line in enumerate(lines):
        m=re.match(r'^## (.+?)\s*$',line.rstrip('\n'))
        if not m: continue
        title=m.group(1); sid=None
        if title.startswith('E. '): sid='E'
        elif re.match(r'^\d+\.',title): sid=title.split('.',1)[0]
        elif title.startswith('模块 '):
            mm=re.match(r'^模块 ([A-Z]) ',title); sid=mm.group(1) if mm else None
        elif title.startswith('附录 '):
            mm=re.match(r'^附录 (\d+)',title); sid='A'+mm.group(1) if mm else None
        if sid: heads.append((i,sid))
    result={}
    for j,(start,sid) in enumerate(heads):
        end=heads[j+1][0] if j+1<len(heads) else len(lines)
        result[sid]=''.join(lines[start:end])
    return result

def clause(text, selector):
    # E.0, E.4, etc. are standalone numbered clauses inside the E section.
    m=re.fullmatch(r'E\.(\d+)',selector)
    if not m: return None
    lines=text.splitlines(keepends=True); start=None; end=len(lines)
    pat=re.compile(r'^E\.'+re.escape(m.group(1))+r'(?:\s|$)')
    nxt=re.compile(r'^E\.\d+(?:\s|$)')
    for i,line in enumerate(lines):
        if start is None and pat.match(line): start=i; continue
        if start is not None and nxt.match(line): end=i; break
    return ''.join(lines[start:end]) if start is not None else None

def main(args):
    if not args:
        print('用法：python3 tools/readrule.py E | 0..11 | E.0 | E.4 | R | A1'); return 2
    sections=top_sections(SOURCE.read_text(encoding='utf-8'))
    failed=False
    for selector in args:
        value=clause(sections.get('E',''),selector) if selector.startswith('E.') else sections.get(selector)
        if not value:
            print(f'RULE_NOT_FOUND｜{selector}',file=sys.stderr); failed=True
        else:
            if len(args)>1: print(f'\n===== SOURCE {selector} =====\n')
            sys.stdout.write(value)
            if not value.endswith('\n'): sys.stdout.write('\n')
    return 1 if failed else 0
if __name__=='__main__': raise SystemExit(main(sys.argv[1:]))
