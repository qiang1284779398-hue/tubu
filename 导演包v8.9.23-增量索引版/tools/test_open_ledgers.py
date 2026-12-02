#!/usr/bin/env python3
"""v8.9.1 未结项账＋期限账测试：结构/流转/逾期门禁/展期规则/存量豁免/非严格回归。"""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger

DIMS = ['spatial', 'knowledge', 'memory', 'relationships', 'causality']
RESULTS = []


def check(name, fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        RESULTS.append((name, False, f'{type(exc).__name__}: {exc}'))
    else:
        RESULTS.append((name, True, ''))


def baseline(open_strict=True, deadline_strict=True, tasks=None):
    return {
        'world_model': {'schema': 'ulf-world-v1', 'tracked_dimensions': DIMS,
                        'tracked_characters': ['hero'], 'strict_spatial': False,
                        'open_items_strict': open_strict,
                        'deadlines_strict': deadline_strict},
        'characters': {'hero': {'location': {'place_id': 'home', 'certainty': 'known'},
                                'knowledge': {}, 'memory': {}}},
        'items': {}, 'relationships': {}, 'debts': {}, 'tasks': tasks or {},
        'plot_threads': {},
        'locations': {'home': {'name': '家', 'zones': [], 'connections': {}}},
        'timeline': {'world_clock': {'tick': 0}}, 'world_facts': {}, 'deadlines': {}}


def ev(chapter, idx, kind, path, after, anchor, op='set'):
    return {'id': f'ch{chapter:04d}-e{idx:03d}', 'op': op, 'kind': kind, 'path': path,
            'before_auto': True, 'after': after,
            'reason': '测试登记本章发生的账目变化',
            'causality': {'mode': 'autonomous', 'caused_by': [],
                          'explanation': '测试场景独立起因，无先行事件触发。'},
            'evidence': {'source': f'draft/ch{chapter:04d}.md', 'anchor': anchor}}


def doc(chapter, events, anchors):
    return {'schema': 'ulf-events-v2', 'chapter': chapter, 'no_change_reason': '',
            'view_change_reason': '', 'checked_dimensions': DIMS,
            'events': events}, '正文。' + '。'.join(anchors) + '。'


def empty_doc(chapter):
    return {'schema': 'ulf-events-v2', 'chapter': chapter,
            'no_change_reason': '本章经核查确无状态变化发生',
            'view_change_reason': '', 'checked_dimensions': DIMS, 'events': []}, '本章正文没有变化。'


def apply(state, chapter, events, anchors, known):
    events_doc, text = doc(chapter, events, anchors)
    return ledger.validate_and_apply_events(state, events_doc, chapter, text, known,
                                            derive_auto_before=True)


def apply_empty(state, chapter, known):
    events_doc, text = empty_doc(chapter)
    return ledger.validate_and_apply_events(state, events_doc, chapter, text, known,
                                            derive_auto_before=True)


def expect_error(fn, needle):
    try:
        fn()
    except ledger.LedgerError as exc:
        assert needle in str(exc), f'报错未含{needle!r}：{exc}'
        return
    raise AssertionError(f'应当拦截但放行了（期望报错含{needle!r}）')


OPEN_DEPOSIT = {'status': 'open', 'opened_chapter': 1, 'due_chapter': 2,
                'label': '客户押金三千元，验收后退还'}


def t_overdue_blocks_and_close_releases():
    state, known = baseline(), set()
    state, _ = apply(state, 1, [ev(1, 1, 'state', '/tasks/deposit1', OPEN_DEPOSIT, '他把押金收下，写了收据')], ['他把押金收下，写了收据'], known)
    state, _ = apply_empty(state, 2, known)  # due=2，本章仍可结，不拦
    expect_error(lambda: apply_empty(state, 3, known), '活账逾期未结')
    closed = dict(OPEN_DEPOSIT, status='closed', closed_chapter=3)
    state, _ = apply(state, 3, [ev(3, 1, 'state', '/tasks/deposit1', closed, '他把押金退清，两清了')], ['他把押金退清，两清了'], known)
    state, _ = apply_empty(state, 4, known)


def t_reopen_and_history_rewrite_blocked():
    state, known = baseline(), set()
    state, _ = apply(state, 1, [ev(1, 1, 'state', '/tasks/deposit1', OPEN_DEPOSIT, '他把押金收下，写了收据')], ['他把押金收下，写了收据'], known)
    closed = dict(OPEN_DEPOSIT, status='closed', closed_chapter=2)
    state, _ = apply(state, 2, [ev(2, 1, 'state', '/tasks/deposit1', closed, '他把押金退清，两清了')], ['他把押金退清，两清了'], known)
    reopened = dict(closed, status='open')
    del reopened['closed_chapter']
    expect_error(lambda: apply(state, 3, [ev(3, 1, 'state', '/tasks/deposit1', reopened, '他又把押金收了回来')], ['他又把押金收了回来'], known), '不得重开')
    expect_error(lambda: apply(state, 3, [ev(3, 1, 'state', '/tasks/deposit1/status', 'open', '他又把押金收了回来')], ['他又把押金收了回来'], known), '不得改回open')
    expect_error(lambda: apply(state, 3, [ev(3, 1, 'state', '/tasks/deposit1/opened_chapter', 2, '他把日期往前挪了挪')], ['他把日期往前挪了挪'], known), '不得改写')


def t_delete_blocked():
    state, known = baseline(), set()
    state, _ = apply(state, 1, [ev(1, 1, 'state', '/tasks/deposit1', OPEN_DEPOSIT, '他把押金收下，写了收据')], ['他把押金收下，写了收据'], known)
    event = ev(2, 1, 'state', '/tasks/deposit1', {'$ulf_missing': True}, '他把这笔账抹了', op='delete')
    expect_error(lambda: apply(state, 2, [event], ['他把这笔账抹了'], known), '只进不删')


def t_structure_closed_needs_closed_chapter():
    state, known = baseline(), set()
    bad = {'status': 'closed', 'opened_chapter': 1, 'label': '没写关项章的条目'}
    expect_error(lambda: apply(state, 1, [ev(1, 1, 'state', '/tasks/bad1', bad, '这条账写得不完整')], ['这条账写得不完整'], known), 'closed_chapter')


def t_legacy_entries_exempt():
    legacy = {'old_note': {'note': '三年前的旧账，没补登记'}, 'old_num': 500}
    state, known = baseline(tasks=legacy), set()
    state, _ = apply_empty(state, 1, known)
    state, _ = apply_empty(state, 2, known)


def t_deadline_lifecycle():
    state, known = baseline(), set()
    d1 = {'label': '客户宽限期到第三章末', 'set_chapter': 1, 'due_chapter': 2, 'status': 'open'}
    state, _ = apply(state, 1, [ev(1, 1, 'deadline', '/deadlines/dl1', d1, '他在合同上签了宽限期')], ['他在合同上签了宽限期'], known)
    extended = dict(d1, due_chapter=4)
    state, _ = apply(state, 2, [ev(2, 1, 'deadline', '/deadlines/dl1', extended, '客户同意再宽限两章')], ['客户同意再宽限两章'], known)
    shortened = dict(extended, due_chapter=3)
    expect_error(lambda: apply(state, 3, [ev(3, 1, 'deadline', '/deadlines/dl1', shortened, '他想把期限往前挪')], ['他想把期限往前挪'], known), '只许顺延')
    state, _ = apply_empty(state, 3, known)
    met = dict(extended, status='met', resolved_chapter=4)
    state, _ = apply(state, 4, [ev(4, 1, 'deadline', '/deadlines/dl1', met, '钱在到期前一天到账')], ['钱在到期前一天到账'], known)
    expect_error(lambda: apply(state, 5, [ev(5, 1, 'deadline', '/deadlines/dl1', dict(met, label='改个说法'), '他想把记录改一改')], ['他想把记录改一改'], known), '不得改写')
    expect_error(lambda: apply(state, 5, [ev(5, 1, 'state', '/deadlines/dl1', met, '他想绕开专用事件改')], ['他想绕开专用事件改'], known), 'deadline事件kind')


def t_deadline_overdue_and_missed():
    state, known = baseline(), set()
    d1 = {'label': '贷款下个tick到期', 'set_chapter': 1, 'due_tick': 5, 'status': 'open'}
    state, _ = apply(state, 1, [ev(1, 1, 'deadline', '/deadlines/dl1', d1, '贷款合同签了字')], ['贷款合同签了字'], known)
    state, _ = apply(state, 2, [ev(2, 1, 'time', '/timeline/world_clock/tick', 6, '日子一天天过去')], ['日子一天天过去'], known)
    expect_error(lambda: apply_empty(state, 3, known), '活账逾期未结')
    missed = dict(d1, status='missed', resolved_chapter=3)
    state, _ = apply(state, 3, [ev(3, 1, 'deadline', '/deadlines/dl1', missed, '他认了这笔逾期，写进账里')], ['他认了这笔逾期，写进账里'], known)
    state, _ = apply_empty(state, 4, known)


def t_non_strict_regression():
    state, known = baseline(open_strict=False, deadline_strict=False,
                            tasks={'free': 500}), set()
    state, _ = apply(state, 1, [ev(1, 1, 'state', '/debts/anything', {'x': 1}, '随便记一笔旧式账目')], ['随便记一笔旧式账目'], known)
    state, _ = apply_empty(state, 2, known)


def main():
    check('未结项逾期拦截、关项后放行', t_overdue_blocks_and_close_releases)
    check('已关项不得重开、opened_chapter不得改写', t_reopen_and_history_rewrite_blocked)
    check('未结项条目不得删除', t_delete_blocked)
    check('关项缺closed_chapter被结构校验拦下', t_structure_closed_needs_closed_chapter)
    check('无status存量条目不纳管（迁移口径）', t_legacy_entries_exempt)
    check('期限全周期：登记/展期/禁回缩/了结/终局锁定/禁绕过', t_deadline_lifecycle)
    check('期限tick逾期拦截、missed认账后放行', t_deadline_overdue_and_missed)
    check('未开启两账时旧式自由条目不受影响', t_non_strict_regression)
    failed = 0
    for name, ok, detail in RESULTS:
        print(('PASS｜' if ok else 'FAIL｜') + name + (('｜' + detail) if detail else ''))
        failed += 0 if ok else 1
    print(f'未结项账＋期限账测试：{len(RESULTS) - failed}/{len(RESULTS)}通过；失败{failed}')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
