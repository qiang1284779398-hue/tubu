#!/usr/bin/env python3
"""v8.9 表达账测试：底库登记、三档执行、按章幂等、骨架复读、注册表防篡改。"""
import tempfile
from pathlib import Path

import expression

RESULTS = []


def check(name, fn):
    try:
        ok = bool(fn()); detail = ''
    except Exception as exc:
        ok = False; detail = f'{type(exc).__name__}: {exc}'
    RESULTS.append((name, ok, detail))


def fresh_root():
    td = tempfile.TemporaryDirectory()
    root = Path(td.name) / 'novel'
    root.mkdir()
    return td, root


def metaphor_flow():
    td, root = fresh_root()
    with td:
        expression.init_registry(root)
        expression.register_item(root, 'metaphor:well', 'metaphor', '冷得像口井', '深井',
                                 warn_at=2, block_at=3)
        registry = expression.load_registry(root)
        # 本章用 2 次：达提醒线，不拦截
        item_uses, skel_uses, _ = expression.scan_text(registry, '冷得像一口深井。他望着深井。\n')
        verdict = expression.evaluate(registry, item_uses, skel_uses)
        if verdict['blocks'] or not verdict['warnings']:
            return False
        expression.stage_chapter(root, 1, '冷得像一口深井。他望着深井。\n')
        registry = expression.load_registry(root)
        if registry['items']['metaphor:well']['total'] != 2:
            return False
        # 同章重跑 stage（abort 后重检场景）：不得双计
        expression.stage_chapter(root, 1, '冷得像一口深井。他望着深井。\n')
        registry = expression.load_registry(root)
        if registry['items']['metaphor:well']['total'] != 2:
            return False
        # 下一章再用 1 次：累计 3 达上限，check_and_stage 必须拦截且不落盘
        draft = root / 'draft.md'
        draft.write_text('井口冷得像一口深井。\n', encoding='utf-8')
        try:
            expression.check_and_stage(root, 2, draft)
            return False
        except expression.ExprError:
            pass
        registry = expression.load_registry(root)
        return registry['items']['metaphor:well']['total'] == 2


def skeleton_flow():
    td, root = fresh_root()
    with td:
        expression.init_registry(root)
        sentence = '他把信放在桌子上，心里想着明天要去的地方。'
        text = (sentence + '\n') * 3
        registry = expression.load_registry(root)
        item_uses, skel_uses, _ = expression.scan_text(registry, text)
        verdict = expression.evaluate(registry, item_uses, skel_uses)
        if not any(w['key'].startswith('skeleton:') for w in verdict['warnings']):
            return False
        expression.stage_chapter(root, 1, text)
        draft = root / 'draft.md'
        draft.write_text((sentence + '\n') * 3, encoding='utf-8')
        try:
            expression.check_and_stage(root, 2, draft)
            return False
        except expression.ExprError:
            return True


def seed_and_rhythm():
    td, root = fresh_root()
    with td:
        registry = expression.init_registry(root)
        if not any(k.startswith('phrase:') for k in registry['items']):
            return False
        item_uses, _, rhythm = expression.scan_text(
            registry, '他不禁打了个寒战，仿佛听见了什么。他说：“走吧。”\n')
        if item_uses.get('phrase:不禁') != 1 or item_uses.get('phrase:仿佛') != 1:
            return False
        return rhythm['sentence_count'] >= 2 and 0 < rhythm['dialogue_ratio'] < 1


def tamper_detected():
    td, root = fresh_root()
    with td:
        expression.init_registry(root)
        path = expression.registry_path(root)
        text = path.read_text(encoding='utf-8')
        path.write_text(text.replace('"total": 0', '"total": 99', 1), encoding='utf-8')
        try:
            expression.load_registry(root)
            return False
        except expression.ExprError:
            return True


check('比喻三档：提醒、幂等重跑、上限拦截且不落盘', metaphor_flow)
check('句式骨架复读：三章内累计达上限拦截', skeleton_flow)
check('通病底库命中与节奏统计', seed_and_rhythm)
check('注册表篡改被哈希链发现', tamper_detected)

failed = 0
for name, ok, detail in RESULTS:
    print(('PASS' if ok else 'FAIL') + '｜' + name + (('｜' + detail) if detail else ''))
    failed += not ok
print(f'表达账测试：{len(RESULTS) - failed}/{len(RESULTS)}通过；失败{failed}')
raise SystemExit(1 if failed else 0)
