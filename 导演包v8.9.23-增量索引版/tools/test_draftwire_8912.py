#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_draftwire_8912 —— v8.9.12 起草动线回归锁。

锁三件事：novelctl draft 能转调 draft_events 起草出事件文件；骨架的结构
字段（checked_dimensions/before_auto/因果）由脚本生成；锚句按 anchor_hint
回正文自动定位整句。写手侧输入只有瘦计划（kind/path/after/reason/
anchor_hint），证明默认动线成立。
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
CTL = TOOLS / "novelctl.py"


def load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ledger = load("ledger")
fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"｜{extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


with tempfile.TemporaryDirectory() as td:
    root = Path(td) / "novel"
    root.mkdir()
    (root / "draft").mkdir()
    ledger.init_project(root, baseline_state={
        "world_model": {"schema": "ulf-world-v1",
                        "tracked_dimensions": ["spatial", "knowledge", "memory", "relationships", "causality"],
                        "tracked_characters": ["hero"], "strict_spatial": True},
        "characters": {"hero": {"location": {"place_id": "home", "certainty": "known"},
                                "knowledge": {}, "memory": {}}},
        "locations": {"home": {"name": "家", "zones": [], "connections": {"street": True}},
                      "street": {"name": "街口", "zones": [], "connections": {"home": True}}},
        "items": {}, "relationships": {}, "timeline": {"world_clock": {"tick": 0}},
        "world_facts": {}, "test": {"baseline": "draftwire-8912"}})
    draft = root / "draft" / "ch0001.md"
    draft.write_text("# 第0001章 出门\n他走出家门，往街口去。\n", encoding="utf-8")
    plan = {"schema": "ulf-chapter-plan-v1", "chapter": 1, "view_change_reason": "",
            "events": [{"kind": "movement", "path": "/characters/hero/location",
                        "after": {"place_id": "street", "certainty": "known"},
                        "reason": "主角出门去街口", "anchor_hint": "走出家门",
                        "caused_by_index": None,
                        "explanation": "开场建立位置：主角按约出门，独立起因。"}]}
    plan_file = Path(td) / "plan1.json"
    plan_file.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run([sys.executable, str(CTL), "draft", "draft", "--root", str(root),
                        "--chapter", "1", "--plan", str(plan_file), "--draft", str(draft)],
                       capture_output=True, text=True)
    check("novelctl draft 转调成功", r.returncode == 0, (r.stdout + r.stderr)[-200:])
    change = root / "ledger" / "ulf" / "changes" / "ch0001.json"
    check("事件文件已起草", change.is_file())
    if change.is_file():
        doc = json.loads(change.read_text(encoding="utf-8"))
        evs = doc.get("events") or []
        check("骨架含一条事件", len(evs) == 1)
        if evs:
            ev = evs[0]
            blob = json.dumps(ev, ensure_ascii=False)
            check("checked_dimensions 脚本生成",
                  doc.get("checked_dimensions") == ["spatial", "knowledge", "memory",
                                                    "relationships", "causality"]
                  or "checked_dimensions" in blob)
            check("锚句回正文定位整句", "他走出家门，往街口去" in blob)
            check("事件带脚本结构字段", any(k in ev for k in ("before_auto", "caused_by", "event_id", "id")))

print(f"\n{6 - len(fails)}/6 项通过" if not fails else f"\n失败：{fails}")
sys.exit(1 if fails else 0)
