#!/usr/bin/env python3
"""v8.9.9 下一章上下文包组装器（只做视图与传递，不取代 ULF 与正文）。

从项目既有档案组装 handoff/下一章上下文包.md：
- 来源只有既有档案：project.json、STATE、RESUME、summary、
  最近一章正文尾段、ledger.py status 输出。组装器不写新事实，
  每节标注来源文件与位置；状态真值仍以 ULF 与项目档案为准，
  有疑问按来源回原文，不在本工具内做事实审计。
- 缓存：包头记录全部来源文件的 SHA-256。重跑时来源未变则直
  接复用旧包（不重写、不重读全文）；任一来源变化才重组装。
  --force 强制重组装。无法确定版本时按变化处理（重组装）。
- 体积上限 8000 字符：超限时按既定次序截断（先截 summary 旧
  行，再缩短上章尾段），并在包内注明截断处。

用法：
  python3 tools/contextpack.py --root novel/书名
  python3 tools/contextpack.py --root novel/书名 --force
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

CAP = 8000


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def find(root: Path, *cands) -> Path | None:
    for c in cands:
        p = root / c
        if p.is_file():
            return p
    return None


def discover(root: Path) -> dict:
    src = {}
    src['project'] = find(root, 'project.json', 'state/project.json')
    src['state'] = find(root, 'state/STATE.md', 'STATE.md')
    src['resume'] = find(root, 'state/RESUME.md', 'RESUME.md')
    summaries = sorted((root / 'summary').glob('vol*.md')) if (root / 'summary').is_dir() else []
    src['summary'] = summaries[-1] if summaries else None
    chapters = sorted((root / 'chapters').rglob('ch*.md')) if (root / 'chapters').is_dir() else []
    chapters = [c for c in chapters if re.fullmatch(r'ch0*\d+\.md', c.name)]
    src['last_chapter'] = chapters[-1] if chapters else None
    return src


def ledger_status(root: Path) -> str:
    tool = find(root, 'tools/ledger.py')
    if tool is None:
        pkg_tool = Path(__file__).resolve().parent / 'ledger.py'
        tool = pkg_tool if pkg_tool.is_file() else None
    if tool is None:
        return '（未找到 ledger.py，跳过）'
    try:
        r = subprocess.run([sys.executable, str(tool), 'status', '--root', str(root)],
                           capture_output=True, text=True, timeout=60)
        out = (r.stdout or r.stderr or '').strip().split('\n')
        return '\n'.join(out[:12])
    except Exception as e:
        return f'（ledger status 执行失败：{e}）'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', required=True)
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    root = Path(a.root).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f'项目目录不存在：{root}')
    src = discover(root)
    hashes = {k: (sha(p) if p else None) for k, p in src.items()}
    out_dir = root / 'handoff'
    out_dir.mkdir(exist_ok=True)
    out = out_dir / '下一章上下文包.md'
    if out.is_file() and not a.force:
        old = out.read_text(encoding='utf-8')
        m = re.search(r'<!-- SOURCES_SHA256 (.*?) -->', old)
        if m:
            try:
                old_hashes = json.loads(m.group(1))
                if old_hashes == hashes:
                    print(f'上下文包未过期：来源文件全部未变化，复用 {out}（{len(old)} 字符）')
                    return
            except Exception:
                pass
    parts = ['# 下一章上下文包（自动组装视图，非真值源）', '',
             '> 状态真值以 ULF 账本与项目档案为准；本包只做快速记忆与传递。',
             '> 需要具体细节时按每节来源回原文读取，不要凭本包摘要写作。',
             f'<!-- SOURCES_SHA256 {json.dumps(hashes, ensure_ascii=False)} -->', '']
    if src['project']:
        try:
            pj = json.loads(src['project'].read_text(encoding='utf-8'))
            keys = ['title', '书名', 'total_chapters', 'current_arc_chapters', 'batch_chapters', 'narrative_person']
            brief = {k: pj[k] for k in keys if k in pj}
            parts += ['## 项目', f"来源：{src['project'].relative_to(root)}", '```json',
                      json.dumps(brief, ensure_ascii=False), '```', '']
        except Exception:
            pass
    parts += ['## 账本状态（ledger.py status）', '```', ledger_status(root), '```', '']
    if src['state']:
        t = src['state'].read_text(encoding='utf-8')
        parts += [f"## 人物与世界状态视图（来源：{src['state'].relative_to(root)}，全文 {len(t)} 字符）",
                  t[:2200], '']
    if src['resume']:
        t = src['resume'].read_text(encoding='utf-8')
        parts += [f"## 接续与下一章任务（来源：{src['resume'].relative_to(root)}，全文 {len(t)} 字符）",
                  t[:2200], '']
    if src['summary']:
        lines = src['summary'].read_text(encoding='utf-8').split('\n')
        tail = '\n'.join(lines[-14:])
        parts += [f"## 情节进度视图（来源：{src['summary'].relative_to(root)} 末 14 行）", tail, '']
    if src['last_chapter']:
        t = src['last_chapter'].read_text(encoding='utf-8')
        parts += [f"## 上一章尾段（来源：{src['last_chapter'].relative_to(root)}，末 500 字）",
                  t[-500:], '']
    parts += ['## 下一章开工提示', '',
              '- 先读本包，再按入口 C 节流程取本章材料；本章触发的规则用 tools/rulefind.py 定位后读原文。',
              '- 本包与档案冲突时以档案/ULF 为准，并回改本包来源，不要改本包正文凑数。', '']
    text = '\n'.join(parts)
    truncated = []
    if len(text) > CAP:
        # 截断次序：先缩上章尾段到 300，再整体硬顶并注明
        text = text.replace('末 500 字', '末 300 字（已截断）')
        if src['last_chapter']:
            t = src['last_chapter'].read_text(encoding='utf-8')
            text = text.replace(t[-500:], t[-300:])
            truncated.append('上章尾段 500→300')
    if len(text) > CAP:
        text = text[:CAP] + '\n\n（已达 8000 字符上限截断，细节按来源回原文）\n'
        truncated.append('整体截断至上限')
    out.write_text(text, encoding='utf-8')
    note = f'（截断：{"、".join(truncated)}）' if truncated else ''
    print(f'上下文包已生成：{out}（{len(text)} 字符）{note}')


if __name__ == '__main__':
    main()
