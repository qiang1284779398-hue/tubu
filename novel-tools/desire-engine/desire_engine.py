#!/usr/bin/env python3
"""Desire Engine v1: structural pressure audit. Python standard library only."""
import argparse, json, re, sys
from collections import defaultdict
from pathlib import Path

VERSION = "1.0.0"
REQ_D = ("id", "character", "want", "stakes", "cost", "strategy", "active_chapters")
REQ_A = ("id", "desire_id", "chapter", "action", "immediate_result", "evidence_quote")

def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def norm(s):
    return re.sub(r"\\s+", "", str(s or "")).casefold()

def validate(data):
    errors = []
    if not isinstance(data, dict):
        return ["根节点必须是对象"]
    for key in ("manuscript", "characters", "desires", "actions", "conflicts"):
        if key not in data: errors.append("缺少顶层字段：" + key)
    for i, d in enumerate(data.get("desires", [])):
        if not isinstance(d, dict):
            errors.append(f"desires[{i}] 必须是对象"); continue
        for k in REQ_D:
            if not d.get(k): errors.append(f"desires[{i}] 缺少 {k}")
        span = d.get("active_chapters", [])
        if span and (not isinstance(span, list) or len(span) != 2 or not all(isinstance(x, int) for x in span) or span[0] < 1 or span[1] < span[0]):
            errors.append(f"desires[{i}].active_chapters 必须是 [起章,止章]")
    for i, a in enumerate(data.get("actions", [])):
        if not isinstance(a, dict):
            errors.append(f"actions[{i}] 必须是对象"); continue
        for k in REQ_A:
            if not a.get(k): errors.append(f"actions[{i}] 缺少 {k}")
        if a.get("chapter") and (not isinstance(a["chapter"], int) or a["chapter"] < 1):
            errors.append(f"actions[{i}].chapter 必须是正整数")
    ids = [d.get("id") for d in data.get("desires", []) if isinstance(d, dict)]
    if len(ids) != len(set(ids)): errors.append("欲望 id 重复")
    known = set(ids)
    for a in data.get("actions", []):
        if isinstance(a, dict) and a.get("desire_id") not in known:
            errors.append(f"行动 {a.get('id')} 引用了不存在的 desire_id")
    return errors

def audit(data, manuscript_text):
    findings, desires = [], {d["id"]: d for d in data.get("desires", []) if isinstance(d, dict) and d.get("id")}
    by_desire = defaultdict(list)
    for a in data.get("actions", []):
        if isinstance(a, dict) and a.get("desire_id") in desires: by_desire[a["desire_id"]].append(a)
    used = set()
    for a in data.get("actions", []):
        if not isinstance(a, dict): continue
        q = norm(a.get("evidence_quote"))
        if not q or q not in norm(manuscript_text):
            findings.append({"level":"BLOCKER","code":"EVIDENCE_NOT_FOUND","ref":a.get("id"),"message":"行动证据引文在正文中找不到，不能计入欲望驱动"})
        elif q in used:
            findings.append({"level":"WARN","code":"DUPLICATE_EVIDENCE","ref":a.get("id"),"message":"多个行动复用同一段证据"})
        used.add(q)
    for did, d in desires.items():
        acts = by_desire.get(did, [])
        start, end = d.get("active_chapters", [1, 10**9])
        active = [a for a in acts if isinstance(a.get("chapter"), int) and start <= a["chapter"] <= end]
        if not active:
            findings.append({"level":"BLOCKER","code":"DESIRE_WITHOUT_AGENCY","ref":did,"message":f"{d.get('character')} 的欲望在第 {start}-{end} 章没有主动行动"})
        if len(active) == 1 and end-start >= 4:
            findings.append({"level":"WARN","code":"LOW_AGENCY_DENSITY","ref":did,"message":"欲望持续窗口较长，但只有一次行动登记"})
        desc = [norm(a.get("action")) for a in active]
        if len(desc) >= 3 and len(set(desc)) == 1:
            findings.append({"level":"WARN","code":"SAME_ACTION_LOOP","ref":did,"message":"行动描述重复，检查人物是否原地打转"})
        for a in active:
            if not a.get("immediate_result"):
                findings.append({"level":"WARN","code":"ACTION_WITHOUT_RESULT","ref":a.get("id"),"message":"行动没有登记即时结果"})
    for i, c in enumerate(data.get("conflicts", [])):
        if not isinstance(c, dict): continue
        left, right = desires.get(c.get("desire_a")), desires.get(c.get("desire_b"))
        if not left or not right:
            findings.append({"level":"BLOCKER","code":"CONFLICT_DANGLING","ref":str(i),"message":"冲突边引用了不存在的欲望"}); continue
        if left.get("character") == right.get("character"):
            findings.append({"level":"WARN","code":"SELF_CONFLICT_EDGE","ref":str(i),"message":"同一人物的内在两难需明确标注"})
        if norm(left.get("want")) == norm(right.get("want")) and norm(left.get("stakes")) == norm(right.get("stakes")):
            findings.append({"level":"WARN","code":"FAKE_CONFLICT","ref":str(i),"message":"冲突双方欲望与利害完全相同，可能只是表面争执"})
        if not c.get("collision") or not c.get("consequence"):
            findings.append({"level":"WARN","code":"CONFLICT_NO_COLLISION","ref":str(i),"message":"缺少具体碰撞动作或后果"})
    active_chars = {desires[a["desire_id"]]["character"] for a in data.get("actions", []) if isinstance(a, dict) and a.get("desire_id") in desires}
    for ch in data.get("characters", []):
        name = ch.get("name") if isinstance(ch, dict) else str(ch)
        if name and name not in active_chars:
            findings.append({"level":"WARN","code":"PASSENGER_CHARACTER","ref":name,"message":"人物没有已登记的主动欲望行动"})
    counts = defaultdict(int)
    for f in findings: counts[f["level"]] += 1
    return {"engine":"desire-engine","version":VERSION,"status":"STRUCTURAL_AUDIT_ONLY",
        "summary":{"blockers":counts["BLOCKER"],"warnings":counts["WARN"],"findings":len(findings)},
        "findings":findings,"limits":["不评价文笔、人物魅力、情绪强度或读者是否喜欢。",
        "引文命中只证明登记内容出现在正文，不证明行动有戏剧价值。",
        "不替代 ULF 的事实、因果、知识、感知与连续性审计。",
        "本报告不得单独作为发布通过或文学质量评分。"]}

def main():
    p=argparse.ArgumentParser(description="Desire Engine v1")
    s=p.add_subparsers(dest="cmd",required=True)
    v=s.add_parser("validate"); v.add_argument("input")
    a=s.add_parser("audit"); a.add_argument("input"); a.add_argument("--manuscript"); a.add_argument("--out")
    n=p.parse_args()
    try:
        d=load(n.input); errors=validate(d)
        if errors:
            print(json.dumps({"valid":False,"errors":errors},ensure_ascii=False,indent=2)); return 2
        if n.cmd=="validate": print("VALID"); return 0
        manuscript=Path(n.manuscript or d.get("manuscript","")).read_text(encoding="utf-8")
        report=audit(d,manuscript); out=json.dumps(report,ensure_ascii=False,indent=2)
        if n.out: Path(n.out).write_text(out,encoding="utf-8")
        print(out); return 0
    except Exception as e:
        print("ERROR: "+str(e),file=sys.stderr); return 2

if __name__=="__main__": raise SystemExit(main())
