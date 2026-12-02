#!/usr/bin/env python3
"""v8.9.19 高潮四态探测（只读，不拦截）。

口径（2026-12-02 定）：平常的事件一笔带过没问题，转述、汇报、事后
交代都是正当写法，本工具一概不管。唯一例外：计划块里明确标了「高潮」
的到期行——计划承诺了高潮，就不许带过。这类行在发布预检时被逐条
列出（CLIMAX_STATE），签字人必须在门禁记录里逐条做四态判定并引原文：
真发生／仅被提及／被解释但没发生／发生了但缺必要后果；只有「真发生」
算兑现，其余三态按重排或补拍处置。

机器只做三件事：认标记（到期行原文含「高潮」二字，标记随计划块抄入
单章卡，不新增字段）、量笔墨足迹作旁证（锚句段与窗口字数；足迹单薄
另发 PAYOFF_THIN_HINT）、查四态记录在不在门禁记录里（缺记录发
CLIMAX_RECORD_MISSING 提示）。四态本身是人判（B 轨），机器不判。
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path

PARA_MAX = 80
WINDOW_MAX = 260
CLIMAX_TOKEN = '高潮'
FOUR_STATES = '真发生/仅被提及/被解释未发生/发生缺后果'


def _load_cardcheck():
    path = Path(__file__).resolve().parent / 'cardcheck.py'
    spec = importlib.util.spec_from_file_location('climax_cardcheck', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def paragraphs(text: str) -> list[str]:
    paras = []
    for block in re.split(r'\n\s*\n', text):
        block = block.strip()
        if block and not block.startswith('#'):
            paras.append(block)
    return paras


def climax_rows(card_text: str) -> list[dict]:
    cardcheck = _load_cardcheck()
    rows = cardcheck.split_rows(card_text, '到期P行')
    out = []
    for row in rows:
        if CLIMAX_TOKEN not in row:
            continue
        parts = [x.strip() for x in re.split(r'[｜|]', row)]
        if len(parts) >= 3 and parts[2]:
            out.append({'pid': parts[0], 'pointer': parts[1], 'anchor': parts[2]})
    return out


def scan_text(text: str, rows: list[dict]) -> dict:
    paras = paragraphs(text)
    items = []
    for row in rows:
        item = dict(row)
        item['found'] = False
        item['thin'] = False
        for i, para in enumerate(paras):
            if row['anchor'] in para:
                item['found'] = True
                window = paras[max(0, i - 1): i + 2]
                item['para_chars'] = len(para)
                item['window_chars'] = sum(len(p) for p in window)
                item['thin'] = len(para) <= PARA_MAX and item['window_chars'] <= WINDOW_MAX
                item['sample'] = para[:40]
                break
        items.append(item)
    return {'items': items, 'total': len(rows)}


def gate_record_states(root, chapter: int) -> set[str]:
    """门禁记录里已做四态判定的 P 编号集合（记录格式：四态｜P编号｜态｜引文）。"""
    done = set()
    if root is None:
        return done
    path = Path(root) / 'log' / f'门禁_ch{chapter:04d}.md'
    if not path.is_file():
        return done
    for line in path.read_text(encoding='utf-8').splitlines():
        if '四态' in line:
            parts = [x.strip() for x in re.split(r'[｜|]', line)]
            for part in parts:
                if re.fullmatch(r'[A-Za-z]+[0-9]+', part or ''):
                    done.add(part.upper())
    return done


def scan_chapter(root, chapter, text, card_text, state_before=None) -> dict:
    result = scan_text(text, climax_rows(card_text))
    done = gate_record_states(root, chapter)
    for item in result['items']:
        item['recorded'] = item['pid'].upper() in done
    result['recorded_count'] = sum(1 for i in result['items'] if i.get('recorded'))
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description='高潮四态探测（只读）')
    ap.add_argument('--draft', required=True)
    ap.add_argument('--card', required=True)
    ap.add_argument('--root')
    ap.add_argument('--chapter', type=int, default=0)
    args = ap.parse_args(argv)
    text = Path(args.draft).read_text(encoding='utf-8')
    card_text = Path(args.card).read_text(encoding='utf-8')
    result = scan_chapter(args.root, args.chapter, text, card_text)
    for item in result['items']:
        if item['found']:
            print(f"CLIMAX_STATE｜{item['pid']}｜{item['pointer']}｜锚句段{item['para_chars']}字"
                  f"｜窗口{item['window_chars']}字｜四态判定（{FOUR_STATES}）须记门禁记录并引原文")
            if item['thin']:
                print(f"PAYOFF_THIN_HINT｜{item['pid']}｜笔墨单薄旁证｜{item['sample']}（只提示）")
        if not item.get('recorded'):
            print(f"CLIMAX_RECORD_MISSING｜{item['pid']}｜门禁记录未见四态判定（只提示）")
    found = sum(1 for i in result['items'] if i['found'])
    print(f"CLIMAX_COVERAGE｜计划高潮行{result['total']}｜锚句命中{found}"
          f"｜四态已记录{result['recorded_count']}（只读，不拦截）")
    return 0


if __name__ == '__main__':
    sys.exit(main())
