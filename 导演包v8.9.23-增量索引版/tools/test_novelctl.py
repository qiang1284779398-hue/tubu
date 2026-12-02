#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_novelctl —— v8.9.10 嫁接层验收：统一入口转调、适用性预计算、
状态增量闭环。只测嫁接层本身，不重复既有工具的测试。"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
CTL = PKG / "tools" / "novelctl.py"
fails = []


def run(*args):
    r = subprocess.run([sys.executable, str(CTL), *args],
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"｜{extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


# 1) find 转调 rulefind
rc, out = run("find", "隔着十米能看清纸条吗")
check("find 转调命中感知账", rc == 0 and "perception" in out)
# 2) load = 原文 + 关联
rc, out = run("load", "perception")
check("load 返回原文与关联", rc == 0 and "感知账不是独立模块" in out and "关联" in out)
# 3) applicable 预计算：观察章必含感知账、交易章必含校算账
rc, out = run("applicable", "观察,获知")
check("applicable 观察含感知账", rc == 0 and "perception" in out and "knowledge" in out)
rc, out = run("applicable", "--tags", "交易,预检")
check("applicable 交易含校算账", rc == 0 and "arith" in out)
rc, out = run("applicable")
check("applicable 无标签报错不猜", rc == 2)
# 4) 触发标签表覆盖全部条目（除工具型 readrule 外不许漏标）
man = json.loads((PKG / "规则清单.json").read_text(encoding="utf-8"))
tags = json.loads((PKG / "触发标签.json").read_text(encoding="utf-8"))["tags"]
missing = [e["id"] for e in man["entries"] if e["id"] not in tags]
check("触发标签覆盖全部条目", not missing, f"漏标 {missing}")
# 5) update→next 闭环（临时项目）
with tempfile.TemporaryDirectory() as td:
    proj = Path(td) / "proj"
    (proj / "handoff").mkdir(parents=True)
    (proj / "STATE.md").write_text("状态A", encoding="utf-8")
    rc, out = run("update", "--project", str(proj), "--chapter", "3",
                  "--json", '{"characters":{"甲":{"位置":"乙地"}}}')
    ok = rc == 0 and (proj / "handoff" / "状态增量" / "ch0003.json").exists()
    check("update 落盘增量", ok)
    rc, out = run("update", "--project", str(proj), "--chapter", "3",
                  "--json", "{坏json")
    check("update 坏JSON拒绝写入", rc == 1)
    rc, out = run("next", "--project", str(proj))
    check("next 携带状态增量", "状态增量" in out and "乙地" in out)
# 6) start 自检
rc, out = run("start")
check("start 索引自检通过", rc == 0 and "哈希一致" in out)

print(f"\n{6 - len(fails)}/6 组通过" if not fails else f"\n失败：{fails}")
sys.exit(1 if fails else 0)
