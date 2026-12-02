#!/usr/bin/env python3
"""v8.9.1 校算账测试：何旺地砖案型 + 各算式族的对/错样本 + 干净文本零误报。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arith_scan

RESULTS = []


def check(name, fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        RESULTS.append((name, False, f'{type(exc).__name__}: {exc}'))
    else:
        RESULTS.append((name, True, ''))


def fails_of(text):
    return arith_scan.scan_text(text)['fails']


def t_tiles_huowang_case():
    # 何旺原案型：38平米、地砖60×60、横六竖八48块 → 网格对（48），覆盖错（17.28㎡冒充38㎡）
    text = '这间铺子三十八平米，地砖六十乘六十，横六竖八，四十八块，他蹲下去一块一块数了一遍。'
    fails = fails_of(text)
    kinds = {f['kind'] for f in fails}
    assert '铺砖覆盖' in kinds, f'地砖案未被抓：{fails}'
    assert '网格计数' not in kinds, f'网格48本是对的，不应误报：{fails}'
    ok_text = '这间铺子十七平米，地砖六十乘六十，横六竖八，四十八块，正好铺满。'
    assert not fails_of(ok_text), f'正确样本被误报：{fails_of(ok_text)}'


def t_explicit_mult_and_sum():
    assert not fails_of('他算了算，八乘以九是七十二，没错。')
    fails = fails_of('八乘以九是六十四，他写完才发现不对。')
    assert fails and fails[0]['kind'] == '显式乘法'
    assert not fails_of('三百加五百是八百，账面对上了。')
    fails = fails_of('三百加五百是七百，账面对不上。')
    assert fails and fails[0]['kind'] == '显式连加'


def t_price_qty_total():
    assert not fails_of('青菜三块五一斤，他称了二斤，一共七块钱。')
    fails = fails_of('青菜三块五一斤，他称了二斤，一共八块钱。')
    assert fails and fails[0]['kind'] == '单价数量总价', f'{fails}'
    assert not fails_of('这本书二十四块一本，他买了三本，总共七十二块。')


def t_sides_area():
    assert not fails_of('屋子长四米宽五米，二十平米，够住了。')
    fails = fails_of('屋子长四米宽五米，二十五平米，够住了。')
    assert fails and fails[0]['kind'] == '长宽面积'


def t_grid_mismatch():
    fails = fails_of('苗圃横五竖六，一共三十五块地，他数了两遍。')
    assert any(f['kind'] == '网格计数' for f in fails), f'{fails}'
    assert not fails_of('苗圃横五竖六，一共三十块地。')


def t_clean_prose_no_false_positives():
    text = ('周叙走了十二步，回到工位前。他把便签翻到第三页，上面记着三号、十号、十五号。'
            '会议室坐进来七八个人，客户那边来了三个人。他喝了口水，等了十几秒。')
    result = arith_scan.scan_text(text)
    assert not result['fails'], f'干净文本被误报：{result["fails"]}'


def main():
    check('地砖案型：覆盖拦截、网格不误报、正确样本放行', t_tiles_huowang_case)
    check('显式乘法/连加：对放行、错拦截', t_explicit_mult_and_sum)
    check('单价×数量=总价（含中文数字与小数）', t_price_qty_total)
    check('长宽面积验算', t_sides_area)
    check('网格计数不符拦截', t_grid_mismatch)
    check('无算式正文零误报', t_clean_prose_no_false_positives)
    failed = 0
    for name, ok, detail in RESULTS:
        print(('PASS｜' if ok else 'FAIL｜') + name + (('｜' + detail) if detail else ''))
        failed += 0 if ok else 1
    print(f'校算账测试：{len(RESULTS) - failed}/{len(RESULTS)}通过；失败{failed}')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
