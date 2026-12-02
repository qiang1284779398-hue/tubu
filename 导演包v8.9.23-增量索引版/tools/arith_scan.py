#!/usr/bin/env python3
"""v8.9.1 校算账：正文内嵌算式重算扫描器（只读，不落盘）。

只验带显式算式记号的句子——乘法（A乘B是C）、连加（A加B是C）、网格计数
（横A竖B共C块）、单价×数量=总价、长宽面积、铺砖覆盖面积。纯叙述数字
（「他数了数，一共四十八块」这类无算式的）不在管辖内，见 v8.9.1 补丁边界。
高置信不符 = FAIL（预检拦截）；方向性存疑 = HINT（只提示）。
"""
import argparse
import re
import sys
from pathlib import Path

_CN_DIGITS = {'零': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4,
              '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
_CN_UNITS = {'十': 10, '百': 100, '千': 1000}


def parse_cn_number(text: str) -> float:
    """解析中文数字（整数部支持十/百/千/万/亿，小数部用「点」逐位）。"""
    if '点' in text:
        int_part, frac_part = text.split('点', 1)
        frac = ''.join(str(_CN_DIGITS[ch]) for ch in frac_part if ch in _CN_DIGITS)
        return parse_cn_number(int_part) + (int(frac) / (10 ** len(frac)) if frac else 0.0)
    total = 0.0
    section = 0.0
    number = 0.0
    for ch in text:
        if ch in _CN_DIGITS:
            number = float(_CN_DIGITS[ch])
        elif ch in _CN_UNITS:
            unit = _CN_UNITS[ch]
            if number == 0 and unit == 10:
                number = 1.0
            section += number * unit
            number = 0.0
        elif ch == '万':
            section = (section + number) * 10000
            number = 0.0
        elif ch == '亿':
            total += (section + number) * 100000000
            section = 0.0
            number = 0.0
        else:
            raise ValueError(f'无法解析的中文数字字符：{ch!r}')
    return total + section + number


NUM = r'(?:\d+(?:\.\d+)?\s*(?:万|亿)?|[零一二三四五六七八九两十百千万亿]+(?:点[零一二三四五六七八九]+)?)'
# 带右边界的数字：后一字不得是数字字符，防止「六十乘六十」被切成「六十乘六 是十」。
NUMB = NUM + r'(?![零一二三四五六七八九十百千万点\d])'


def parse_num(token: str) -> float:
    token = token.strip()
    if re.fullmatch(r'\d+(?:\.\d+)?\s*(?:万|亿)?', token):
        mult = 1.0
        if token.endswith('万'):
            mult, token = 10000.0, token[:-1]
        elif token.endswith('亿'):
            mult, token = 100000000.0, token[:-1]
        return float(token) * mult
    return parse_cn_number(token)


def _close(calc: float, stated: float, rel: float = 0.02, abs_floor: float = 0.05) -> bool:
    return abs(calc - stated) <= max(rel * abs(stated), abs_floor)


def _finding(kind, level, line_no, detail, calc, stated):
    return {'kind': kind, 'level': level, 'line': line_no,
            'detail': detail, 'calc': calc, 'stated': stated}


def _loose_counts(line: str) -> list[tuple[float, str]]:
    """本行内非网格语境的块/片/张计数（排除「横着六块」这类网格边计数）。"""
    out = []
    for cm in re.finditer(rf'({NUM})\s*(块|片|张)', line):
        prefix = line[max(0, cm.start() - 2):cm.start()]
        if '横' in prefix or '竖' in prefix:
            continue
        try:
            out.append((parse_num(cm.group(1)), cm.group(2)))
        except ValueError:
            continue
    return out


def _scan_line(line: str, line_no: int, fails: list, hints: list, verified: list) -> None:
    # 一、网格计数：横A竖B（含「横着A块，竖着B块」）→ 独立计数应等于 A*B
    for m in re.finditer(rf'横(?:着)?\s*({NUM})\s*(?:块|片|张)?\s*[，,]?\s*竖(?:着)?\s*({NUM})', line):
        try:
            a, b = parse_num(m.group(1)), parse_num(m.group(2))
        except ValueError:
            continue
        product = a * b
        loose = _loose_counts(line)
        if loose:
            count, unit = max(loose, key=lambda pair: pair[0])
            if count == product:
                verified.append(('网格计数', line_no))
            else:
                fails.append(_finding('网格计数', 'fail', line_no,
                                      f'横{a:g}竖{b:g}应为{product:g}{unit}，正文写{count:g}{unit}',
                                      product, count))
        break

    # 二、显式乘法/连加带结果：A乘B是C / A加B是C（结果不得是横竖网格的边）
    for m in re.finditer(rf'({NUMB})\s*(乘以?|×|\*|加|＋|\+)\s*({NUMB})\s*(?:是|得|等于|为|=|＝)?\s*({NUMB})', line):
        start = m.start(3)
        if start > 0 and line[start - 1] in '横竖行列':
            continue
        try:
            a, b, stated = parse_num(m.group(1)), parse_num(m.group(3)), parse_num(m.group(4))
        except ValueError:
            continue
        calc = a * b if m.group(2) in ('乘', '乘以', '×', '*') else a + b
        kind = '显式乘法' if m.group(2) in ('乘', '乘以', '×', '*') else '显式连加'
        if _close(calc, stated):
            verified.append((kind, line_no))
        else:
            fails.append(_finding(kind, 'fail', line_no,
                                  f'{a:g}{m.group(2)}{b:g}应为{calc:g}，正文写{stated:g}', calc, stated))

    # 三、长宽面积：长A宽B … C平米（两种语序）
    for m in re.finditer(rf'(?:长|長)\s*({NUM})\s*(?:米|m)?[^。！？]{{0,10}}?(?:宽|寬)\s*({NUM})\s*(?:米|m)?[^。！？]{{0,16}}?({NUM})\s*(?:平米|平方米|㎡)', line):
        try:
            a, b, stated = parse_num(m.group(1)), parse_num(m.group(2)), parse_num(m.group(3))
        except ValueError:
            continue
        calc = a * b
        if _close(calc, stated, rel=0.05, abs_floor=0.1):
            verified.append(('长宽面积', line_no))
        else:
            fails.append(_finding('长宽面积', 'fail', line_no,
                                  f'长{a:g}×宽{b:g}面积应为{calc:g}平米，正文写{stated:g}平米', calc, stated))

    # 四、单价×数量=总价：A元一{unit} … B{unit} … 一共/总共 C元
    # 金额支持「三块五」式角位：整数金额后可跟一位角数（五=0.5元），可再跟毛/角。
    for m in re.finditer(rf'({NUM})\s*(?:元|块钱|块)\s*([零一二三四五六七八九两])?\s*(?:毛|角)?\s*(?:一|每)\s*(斤|公斤|千克|个|件|块|瓶|盒|袋|本|支|条|箱|份)', line):
        try:
            price = parse_num(m.group(1)) + (_CN_DIGITS[m.group(2)] / 10 if m.group(2) else 0.0)
        except ValueError:
            continue
        unit = m.group(3)
        rest = line[m.end():]
        qm = re.search(rf'({NUM})\s*{unit}', rest)
        tm = re.search(rf'(?:一共|总共|合计|共)\s*({NUM})\s*(?:元|块钱|块)\s*([零一二三四五六七八九两])?\s*(?:毛|角)?', rest)
        if not qm or not tm:
            continue
        try:
            qty = parse_num(qm.group(1))
            total = parse_num(tm.group(1)) + (_CN_DIGITS[tm.group(2)] / 10 if tm.group(2) else 0.0)
        except ValueError:
            continue
        calc = price * qty
        if _close(calc, total):
            verified.append(('单价数量总价', line_no))
        else:
            fails.append(_finding('单价数量总价', 'fail', line_no,
                                  f'单价{price:g}元×{qty:g}{unit}应为{calc:g}元，正文总价写{total:g}元',
                                  calc, total))

    # 五、铺砖覆盖：砖面 A乘B（默认公分）× N块 应覆盖 S平米；S 超出覆盖 = 铺不满
    if any(word in line for word in ('砖', '瓷砖', '地砖')):
        size = re.search(rf'({NUM})\s*(?:乘|×)\s*({NUM})\s*(公分|厘米|cm|米|m)?', line)
        area_m = re.search(rf'({NUM})\s*(?:平米|平方米|㎡)', line)
        loose = _loose_counts(line)
        # 总数取本行最大计数：子集计数（如「有四块是破的」）不是总量。
        count = max((value for value, _unit in loose), default=None)
        if count is None:
            grid = re.search(rf'横(?:着)?\s*({NUM})\s*(?:块|片|张)?\s*[，,]?\s*竖(?:着)?\s*({NUM})', line)
            if grid:
                try:
                    count = parse_num(grid.group(1)) * parse_num(grid.group(2))
                except ValueError:
                    count = None
        if size and count is not None and area_m:
            try:
                a, b = parse_num(size.group(1)), parse_num(size.group(2))
                stated = parse_num(area_m.group(1))
            except ValueError:
                a = None
            if a is not None and 1 <= a <= 500 and 1 <= b <= 500:
                unit = size.group(3)
                per = (a * b) if unit in ('米', 'm') else (a * b / 10000.0)
                coverage = per * count
                if stated > coverage * 1.02:
                    fails.append(_finding('铺砖覆盖', 'fail', line_no,
                                          f'{count:g}块{a:g}×{b:g}的砖最多铺{coverage:g}平米，正文写{stated:g}平米，铺不满',
                                          coverage, stated))
                elif stated < coverage * 0.85:
                    hints.append(_finding('铺砖覆盖', 'hint', line_no,
                                          f'{count:g}块砖可铺{coverage:g}平米，正文面积只有{stated:g}平米，砖量富余异常',
                                          coverage, stated))
                else:
                    verified.append(('铺砖覆盖', line_no))


def scan_text(text: str) -> dict:
    fails: list = []
    hints: list = []
    verified: list = []
    for line_no, line in enumerate(text.splitlines(), 1):
        if line.strip():
            _scan_line(line, line_no, fails, hints, verified)
    return {'fails': fails, 'hints': hints, 'verified': len(verified)}


def main() -> int:
    parser = argparse.ArgumentParser(description='校算账：正文内嵌算式重算')
    sub = parser.add_subparsers(dest='cmd', required=True)
    scan = sub.add_parser('scan')
    scan.add_argument('--draft', required=True)
    args = parser.parse_args()
    text = Path(args.draft).read_text(encoding='utf-8')
    result = scan_text(text)
    for item in result['fails']:
        print(f'ARITH_FAIL｜第{item["line"]}行｜{item["kind"]}｜{item["detail"]}')
    for item in result['hints']:
        print(f'ARITH_HINT｜第{item["line"]}行｜{item["kind"]}｜{item["detail"]}')
    if result['fails']:
        print(f'ARITH_RESULT｜FAIL｜已验算式={result["verified"]}条｜不符={len(result["fails"])}条')
        return 1
    print(f'ARITH_PASS｜已验算式={result["verified"]}条｜提示={len(result["hints"])}条')
    return 0


if __name__ == '__main__':
    sys.exit(main())
