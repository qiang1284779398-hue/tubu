#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_bugfix_8911 —— v8.9.11 两处工具 bug 的回归锁。

bug1：releasecheck postpublish 顺序矛盾——旧顺序先跑 verify state（断言
draft/ 无已发章遗留）再调 ledger.finalize（要求草稿原位哈希不变），同命令
无法两全。本测试用替身精确复刻 verify state 第 138–139 行的遗留断言，
锁住新顺序（哈希核对→ULF 提交→清理草稿→体检）。
bug2：prepublish 的 staging 节拍文件给每行加 '- ' 前缀，verify.py gate
按行解析时步数链条断裂、感知对象名匹配失败，多跳/感知章必误挂。本测试
用真实风格的行跑原版 verify gate 双向验证（原样过、加前缀挂）。
"""
import hashlib
import importlib.util
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


release = load("releasecheck")
ledger = load("ledger")
fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"｜{extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


# ---------- bug2：节拍行原样 + gate 双向验证 ----------
lines = release.build_beat_lines(3, ["甲地→乙地｜10步", "乙地→丙地｜5步"],
                                 ["订单备注栏｜看｜1步｜读字"])
check("build_beat_lines 行原样无前缀",
      lines == ["ch0003", "步数账/场景路线", "甲地→乙地｜10步", "乙地→丙地｜5步",
                "感知登记", "订单备注栏｜看｜1步｜读字"])


def gate_rc(beat_lines):
    with tempfile.TemporaryDirectory() as td:
        stage = Path(td) / "stage"
        (stage / "pack").mkdir(parents=True)
        (stage / "chapters/vol01").mkdir(parents=True)
        (stage / "draft").mkdir()
        (stage / "log").mkdir()
        shutil.copy2(ROOT / "rules" / "v7.6s-完整规则.md", stage / "pack" / "导演包.md")
        (stage / "chapters/vol01/ch0003.md").write_text(
            "苏晴看清了订单备注栏上的字。\n", encoding="utf-8")
        (stage / "draft" / "ch0003.beat.md").write_text(
            "\n".join(beat_lines) + "\n", encoding="utf-8")
        r = subprocess.run([sys.executable, str(TOOLS / "verify.py"), "gate",
                            "--root", str(stage)], capture_output=True, text=True)
        gate = stage / "log" / "门禁_ch0003.md"
        ok = gate.is_file() and "未过0项" in gate.read_text(encoding="utf-8")
        return r.returncode, ok


rc, ok = gate_rc(lines)
check("多跳+感知 staging 过原版 gate", rc == 0 and ok)
prefixed = [lines[0], lines[1]] + ["- " + x for x in lines[2:4]] + [lines[4]] + ["- " + x for x in lines[5:]]
rc2, ok2 = gate_rc(prefixed)
check("加前缀的旧写法被 gate 挂（锁根因）", rc2 != 0 and not ok2)

# ---------- bug1：postpublish 新顺序 ----------
with tempfile.TemporaryDirectory() as td:
    root = Path(td) / "novel"
    root.mkdir()
    (root / "pack").mkdir()
    (root / "pack" / "导演包.md").write_bytes((ROOT / "rules" / "v7.6s-完整规则.md").read_bytes())
    (root / "draft").mkdir()
    card = root / "draft" / "ch0001.card.md"
    card.write_text("测试单章卡\n", encoding="utf-8")
    draft = root / "draft" / "ch0001.md"
    draft.write_text("# 第0001章 测试\n正文内容，验证发布流程。\n", encoding="utf-8")
    ledger.init_project(root, baseline_state={
        "world_model": {"schema": "ulf-world-v1",
                        "tracked_dimensions": ["spatial", "knowledge", "memory", "relationships", "causality"],
                        "tracked_characters": ["hero"], "strict_spatial": True},
        "characters": {"hero": {"location": {"place_id": "gate", "certainty": "known"},
                                "knowledge": {}, "memory": {}}},
        "locations": {"gate": {"name": "公司门口", "zones": [], "connections": {}}},
        "items": {}, "relationships": {}, "timeline": {"world_clock": {"tick": 0}},
        "world_facts": {}, "test": {"baseline": "bugfix-8911"}})
    change = root / "ledger" / "ulf" / "changes" / "ch0001.json"
    doc = ledger.read_json(change)
    doc["no_change_reason"] = "本测试章节没有额外状态变化，验证发布流程。"
    doc["checked_dimensions"] = ["spatial", "knowledge", "memory", "relationships", "causality"]
    ledger.write_json(change, doc)
    ledger.preflight(root, 1, draft, card, volume=1)
    final = root / "chapters" / "vol01" / "ch0001.md"
    final.parent.mkdir(parents=True)
    final.write_bytes(draft.read_bytes())
    (root / "log").mkdir()
    (root / "log" / "门禁_ch0001.md").write_text(
        "预检正文SHA256：" + hashlib.sha256(final.read_bytes()).hexdigest() + "\n",
        encoding="utf-8")

    def verify_stub(command, cwd=None):
        # 精确复刻 verify.py state 的「draft/ 无已发章遗留」断言（其第138–139行）
        leftover = [p.name for p in (root / "chapters").glob("vol*/ch*.md")
                    if (root / "draft" / p.name).is_file()]
        if leftover:
            return 1, f"✗ draft/ 无已发章遗留；遗留：{leftover}\n", ""
        return 0, "✓ 体检通过\n", ""

    old_run = release.run_cmd
    release.run_cmd = verify_stub
    try:
        release.postpublish(SimpleNamespace(root=str(root), floor=1))
        completed = True
    except SystemExit:
        completed = False
    finally:
        release.run_cmd = old_run
    check("postpublish 草稿在位时全程通过（新顺序）", completed)
    check("postpublish 后草稿被清理", not draft.is_file())
    replay = ledger.load_and_replay(root)
    check("postpublish 后 ULF 已提交第1章", replay["chapter"] == 1)

print(f"\n{6 - len(fails)}/6 项通过" if not fails else f"\n失败：{fails}")
sys.exit(1 if fails else 0)
