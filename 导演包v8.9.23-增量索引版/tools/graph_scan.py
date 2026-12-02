#!/usr/bin/env python3
"""v8.9.21 图分析（操作者侧工具，只读；依赖 networkx，可选层）。

读 ULF 最新快照（ledger/ulf/snapshots/chNNNN.json），把三张图摊开：
- 人物关系图：谁是孤点（无任何关系边）、谁只有一条边（关系稀薄）、
  关系网分成几块（互不连通的群落——长篇里群落断裂常是支线死掉的信号）。
- 地点图：从最热地点出发到不了的地点（图上孤岛，正文里却可能在走）、
  只有一条通路的瓶颈地点。
- 线索账龄：plot_threads 里 open 的线开了多少章还没关（悬空线）。
全部只报结构事实，不判好坏；处置归周期通读。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _extras  # noqa: E402

THREAD_AGE_FLAG = 15


def load_snapshot(root: Path, snapshot: str | None) -> tuple[dict, int]:
    if snapshot:
        path = Path(snapshot)
        chapter = int(re.search(r'(\d+)', path.stem).group(1)) if re.search(r'(\d+)', path.stem) else 0
        return json.loads(path.read_text(encoding='utf-8')), chapter
    snaps = sorted((root / 'ledger' / 'ulf' / 'snapshots').glob('ch*.json'))
    if not snaps:
        raise SystemExit('GRAPH_NOINPUT｜找不到 ULF 快照（ledger/ulf/snapshots/）')
    path = snaps[-1]
    chapter = int(re.search(r'(\d+)', path.stem).group(1))
    return json.loads(path.read_text(encoding='utf-8')), chapter


def main() -> int:
    argv = [a for a in sys.argv[1:] if a != '--worker']
    ap = argparse.ArgumentParser(description='图分析（networkx）')
    ap.add_argument('--root', required=True)
    ap.add_argument('--snapshot')
    args = ap.parse_args(argv)

    import networkx as nx
    state, chapter = load_snapshot(Path(args.root), args.snapshot)
    chars = state.get('characters', {})
    names = {cid: (c.get('name') or cid) for cid, c in chars.items()}

    rel = nx.Graph()
    rel.add_nodes_from(chars.keys())
    for edge in state.get('relationships', {}).values():
        parts = edge.get('participants') or []
        if len(parts) == 2:
            rel.add_edge(parts[0], parts[1])
    isolates = [names[n] for n in nx.isolates(rel)]
    thin = [names[n] for n, d in rel.degree() if d == 1]
    comps = nx.number_connected_components(rel) if rel.number_of_nodes() else 0
    print(f"GRAPH_REL｜人物{rel.number_of_nodes()}｜关系边{rel.number_of_edges()}｜连通块{comps}"
          f"｜孤点{len(isolates)}｜单边{len(thin)}（快照第{chapter}章）")
    if isolates:
        print('GRAPH_REL_ISOLATE｜无任何关系边：' + '、'.join(isolates) + '（只提示）')
    if thin:
        print('GRAPH_REL_THIN｜仅一条关系边：' + '、'.join(thin) + '（只提示）')

    loc = nx.Graph()
    locations = state.get('locations', {})
    loc.add_nodes_from(locations.keys())
    for lid, data in locations.items():
        for other in (data.get('connections') or {}):
            if other in locations:
                loc.add_edge(lid, other)
    if loc.number_of_nodes():
        hub = max(loc.degree, key=lambda x: x[1])[0]
        reach = nx.node_connected_component(loc, hub)
        lost = [locations[n].get('name', n) for n in loc.nodes if n not in reach]
        leaves = [locations[n].get('name', n) for n, d in loc.degree() if d == 1]
        print(f"GRAPH_LOC｜地点{loc.number_of_nodes()}｜通路{loc.number_of_edges()}"
              f"｜枢纽={locations[hub].get('name', hub)}｜不可达{len(lost)}｜单通路{len(leaves)}")
        if lost:
            print('GRAPH_LOC_LOST｜从枢纽不可达：' + '、'.join(lost) + '（只提示）')
    else:
        print('GRAPH_LOC｜无地点图数据')

    threads = state.get('plot_threads', {})
    aged = []
    for tid, t in threads.items():
        if t.get('status') == 'open':
            age = chapter - int(t.get('opened_chapter', chapter))
            if age >= THREAD_AGE_FLAG:
                aged.append((age, tid, t.get('label', '')))
    for age, tid, label in sorted(aged, reverse=True):
        print(f'GRAPH_THREAD｜{tid}｜已悬空{age}章｜{label}（只提示）')
    print(f"GRAPH_THREADS｜open 线索{sum(1 for t in threads.values() if t.get('status') == 'open')}"
          f"｜悬空≥{THREAD_AGE_FLAG}章 {len(aged)}条（只读）")
    return 0


DEPS = ['networkx']


if __name__ == '__main__':
    rc = _extras.delegate_if_needed(__file__, DEPS)
    if '--worker' in sys.argv and not all(_extras.probe(d) for d in DEPS):
        print('EXTRAS_MISSING｜extras 环境在但库不全：请重跑 tools/install_extras.py（只提示，跳过）')
        sys.exit(0)
    if rc is not None:
        if rc == -1:
            print('EXTRAS_MISSING｜未找到 networkx 环境：先运行 tools/install_extras.py（只提示，跳过）')
            sys.exit(0)
        sys.exit(rc)
    sys.exit(main())
