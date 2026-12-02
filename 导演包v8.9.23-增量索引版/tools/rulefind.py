#!/usr/bin/env python3
"""v8.9.9 规则检索工具（只读导航，不产生制度）。

在 规则清单.json（由包内真实文件生成的机器清单）上检索：
- 关键词/同义词/口语说法 → 概念条目（文件、锚点、行号、读取方式）
- --related <id>：该条目的关联规则（必须同读/条件同读/参考）
- --show <id>：直接打印该条目对应的原文切片（源文件原行，不改写）
- --check：校验清单内源文件 SHA-256，源文件变了即报告索引过期
- 清单无命中时自动全文 grep 兜底（rules/ 与 先给Agent.md），仍无
  命中明确报告 RULE_NOT_FOUND，不许猜测替代。

语义检索说明：本工具不引入外部 API；自然语言问题靠口语映射表
＋关键词二元组模糊匹配实现，命中质量以倒排表覆盖为准，未命中
走全文兜底——这是当前平台下的实现边界，写明不冒充向量语义检索。
v8.9.20 起多一层可选兜底：装了 rapidfuzz 的环境里，全文兜底仍无
命中时按编辑距离给最接近的条目候选（仅供参考，不构成命中）；
没装则自动跳过，行为与旧版一致。

用法：
  python3 tools/rulefind.py 隔着十米能看清纸条吗
  python3 tools/rulefind.py 感知
  python3 tools/rulefind.py --show perception
  python3 tools/rulefind.py --related perception
  python3 tools/rulefind.py --check
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent))

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / '规则清单.json'


def load():
    if not MANIFEST.is_file():
        raise SystemExit('规则清单.json 不存在：索引未生成，先运行包内索引生成流程')
    return json.loads(MANIFEST.read_text(encoding='utf-8'))


def check_fresh(manifest) -> list[str]:
    stale = []
    for f, want in manifest.get('sources_sha256', {}).items():
        p = ROOT / f
        if not p.is_file():
            stale.append(f'{f}（文件缺失）')
        elif hashlib.sha256(p.read_bytes()).hexdigest() != want:
            stale.append(f)
    return stale


def bigrams(s: str) -> set[str]:
    s = re.sub(r'\s+', '', s)
    return {s[i:i + 2] for i in range(len(s) - 1)}


def score_entry(q: str, e: dict) -> int:
    score = 0
    for w in e['keywords']:
        if w in q:
            score += 3
        elif bigrams(w) & bigrams(q) and len(w) >= 3:
            score += 1
    for w in e['synonyms']:
        if w in q:
            score += 2
    for w in e['oral']:
        if w in q or q in w:
            score += 4
    if e['name'] in q or q in e['name']:
        score += 3
    if e['id'] == q:
        score += 99
    return score


def fmt_entry(e: dict) -> str:
    rel = '；'.join(f"{r['rel']}→{r['id']}" for r in e['related']) or '无'
    return (f"[{e['id']}] {e['name']}｜阶段：{e['stage']}\n"
            f"  原文：{e['file']}｜{e['anchor']}｜第{e['lines'][0]}-{e['lines'][1]}行\n"
            f"  读法：{e['via']}\n"
            f"  关联：{rel}")


def fuzzy_candidates(q: str) -> bool:
    """rapidfuzz 可选层：按编辑距离给最接近的条目候选。返回是否给出候选。"""
    import _extras
    if _extras.import_light('rapidfuzz') is None:
        return False
    from rapidfuzz import fuzz
    entries = load()['entries']
    scored = []
    for e in entries:
        best = 0.0
        for w in [e['name'], *e['keywords'], *e['synonyms'], *e['oral']]:
            best = max(best, fuzz.ratio(q, w))
        scored.append((best, e))
    scored.sort(key=lambda x: -x[0])
    top = [(sc, e) for sc, e in scored[:3] if sc >= 60]
    if not top:
        return False
    print('清单与全文均无命中；以下为 rapidfuzz 模糊候选（仅供参考，不构成命中，须读原文确认）：')
    for sc, e in top:
        print(f"  候选[{e['id']}] {e['name']}｜相似度{sc:.0f}｜原文：{e['file']}｜{e['anchor']}")
    return True


def grep_fallback(q: str):
    targets = [str(ROOT / 'rules'), str(ROOT / '先给Agent.md')]
    r = subprocess.run(['grep', '-rn', '--', q] + targets,
                       capture_output=True, text=True)
    hits = [ln for ln in r.stdout.split('\n') if ln.strip()][:20]
    if hits:
        print('清单无命中，全文检索兜底结果（仍须读原文确认适用性）：')
        for h in hits:
            print('  ' + h.replace(str(ROOT) + '/', ''))
    elif not fuzzy_candidates(q):
        print('RULE_NOT_FOUND：清单与全文检索均无命中。明确报告找不到，不许猜测、不许用摘要代替原文。')


def main():
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    manifest = load()
    entries = manifest['entries']
    by_id = {e['id']: e for e in entries}
    if args[0] == '--check':
        stale = check_fresh(manifest)
        if stale:
            print('索引已过期，下列源文件与清单不一致（须重新生成索引后再检索）：')
            for f in stale:
                print('  ' + f)
            sys.exit(2)
        print(f"索引新鲜：{len(manifest['sources_sha256'])} 个源文件哈希一致，{len(entries)} 条条目可用")
        return
    if args[0] == '--show':
        e = by_id.get(args[1])
        if not e:
            raise SystemExit(f'条目不存在：{args[1]}')
        lines = (ROOT / e['file']).read_text(encoding='utf-8').split('\n')
        print(f"# {e['file']}｜{e['anchor']}｜第{e['lines'][0]}-{e['lines'][1]}行（原文切片，未改写）")
        print('\n'.join(lines[e['lines'][0] - 1:e['lines'][1]]))
        return
    if args[0] == '--related':
        e = by_id.get(args[1])
        if not e:
            raise SystemExit(f'条目不存在：{args[1]}')
        print(f"[{e['id']}] {e['name']} 的关联规则：")
        for r in e['related']:
            print('  ' + r['rel'] + '：' + fmt_entry(by_id[r['id']]).replace('\n', '\n  '))
        if not e['related']:
            print('  无登记关联')
        return
    q = ''.join(args)
    stale = check_fresh(manifest)
    if stale:
        print(f'警告：索引可能过期（{len(stale)} 个源文件已变化），命中仅供定位，执行前必须核对原文')
    scored = sorted(((score_entry(q, e), e) for e in entries), key=lambda x: -x[0])
    hits = [(s, e) for s, e in scored if s > 0][:5]
    if not hits:
        grep_fallback(q)
        return
    print(f'命中 {len(hits)} 条（按相关度）：')
    for s, e in hits:
        print(fmt_entry(e))


if __name__ == '__main__':
    main()
