#!/usr/bin/env python3
"""Desire Engine v1: structural pressure audit. Python standard library only."""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

VERSION = "1.9.0"
REQ_D = ("id", "character", "want", "stakes", "cost", "strategy", "active_chapters")
REQ_A = ("id", "desire_id", "chapter", "action", "choice_made", "cost_paid", "cost_evidence", "strategy_before", "strategy_after", "immediate_result", "evidence_quote", "state_before", "state_after", "state_before_evidence", "state_after_evidence", "dramatic_consequence", "consequence_evidence", "goal_progress_before", "goal_progress_after", "pressure_before", "pressure_after")
TOP_ARRAYS = ("characters", "desires", "actions", "conflicts")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def norm(value):
    return re.sub(r"\s+", "", str(value or "")).casefold()


def validate(data):
    errors = []
    if not isinstance(data, dict):
        return ["根节点必须是对象"]

    if not isinstance(data.get("manuscript"), str) or not data["manuscript"].strip():
        errors.append("manuscript 必须是非空正文文件路径字符串")

    for key in TOP_ARRAYS:
        if key not in data:
            errors.append("缺少顶层字段：" + key)
        elif not isinstance(data[key], list):
            errors.append(key + " 必须是数组")

    # Stop here when container types are unsafe to inspect.
    if any(key not in data or not isinstance(data.get(key), list) for key in TOP_ARRAYS):
        return errors

    if not data["characters"]:
        errors.append("characters 不能为空：至少登记一个主要人物")
    if not data["desires"]:
        errors.append("desires 不能为空：至少登记一条人物欲望")

    character_names = []
    for i, ch in enumerate(data["characters"]):
        if not isinstance(ch, dict) or not isinstance(ch.get("name"), str) or not ch["name"].strip():
            errors.append(f"characters[{i}] 必须是包含非空 name 的对象")
        else:
            character_names.append(ch["name"].strip())
    if len(character_names) != len(set(character_names)):
        errors.append("人物 name 重复")
    known_characters = set(character_names)

    desire_ids = []
    for i, d in enumerate(data["desires"]):
        if not isinstance(d, dict):
            errors.append(f"desires[{i}] 必须是对象")
            continue
        for k in REQ_D:
            if k not in d or d[k] is None or d[k] == "" or d[k] == []:
                errors.append(f"desires[{i}] 缺少 {k}")
        for k in ("id", "character", "want", "stakes", "cost", "strategy"):
            if k in d and (not isinstance(d[k], str) or not d[k].strip()):
                errors.append(f"desires[{i}].{k} 必须是非空字符串")
        if isinstance(d.get("id"), str) and d["id"].strip():
            desire_ids.append(d["id"])
        if isinstance(d.get("character"), str) and d["character"] not in known_characters:
            errors.append(f"desires[{i}].character 未登记在 characters 中")
        span = d.get("active_chapters")
        if (not isinstance(span, list) or len(span) != 2
                or any(type(x) is not int for x in span)
                or span[0] < 1 or span[1] < span[0]):
            errors.append(f"desires[{i}].active_chapters 必须是 [起章,止章] 两个正整数")

    if len(desire_ids) != len(set(desire_ids)):
        errors.append("欲望 id 重复")

    known_desires = set(desire_ids)
    action_ids = []
    for i, a in enumerate(data["actions"]):
        if not isinstance(a, dict):
            errors.append(f"actions[{i}] 必须是对象")
            continue
        for k in REQ_A:
            if k not in a or a[k] is None or a[k] == "":
                errors.append(f"actions[{i}] 缺少 {k}")
        for k in ("id", "desire_id", "action", "choice_made", "cost_paid", "cost_evidence", "immediate_result", "evidence_quote", "dramatic_consequence", "consequence_evidence"):
            if k in a and (not isinstance(a[k], str) or not a[k].strip()):
                errors.append(f"actions[{i}].{k} 必须是非空字符串")
        if isinstance(a.get("id"), str) and a["id"].strip():
            action_ids.append(a["id"])
        if not isinstance(a.get("desire_id"), str) or a.get("desire_id") not in known_desires:
            errors.append(f"行动 {a.get('id')} 引用了不存在的 desire_id")
        chapter = a.get("chapter")
        if type(chapter) is not int or chapter < 1:
            errors.append(f"actions[{i}].chapter 必须是正整数（不接受布尔值）")
        quote = a.get("evidence_quote")
        if isinstance(quote, str) and len(norm(quote)) < 8:
            errors.append(f"actions[{i}].evidence_quote 去空白后至少需要 8 个字符，避免单词/短词碰瓷")
        for evidence_key in ("state_before_evidence", "state_after_evidence"):
            evidence = a.get(evidence_key)
            if not isinstance(evidence, str) or not evidence.strip():
                errors.append(f"actions[{i}].{evidence_key} 必须是非空正文引文")
            elif len(norm(evidence)) < 8:
                errors.append(f"actions[{i}].{evidence_key} 去空白后至少需要 8 个字符")
        strategy_before, strategy_after = a.get("strategy_before"), a.get("strategy_after")
        if not isinstance(strategy_before, str) or not strategy_before.strip():
            errors.append(f"actions[{i}].strategy_before 必须是非空字符串")
        if not isinstance(strategy_after, str) or not strategy_after.strip():
            errors.append(f"actions[{i}].strategy_after 必须是非空字符串")
        if isinstance(strategy_before, str) and isinstance(strategy_after, str) and strategy_before.strip() != strategy_after.strip():
            for field in ("strategy_change_reason", "strategy_change_evidence"):
                if not isinstance(a.get(field), str) or not a[field].strip():
                    errors.append(f"actions[{i}] 策略发生变化时必须填写 {field}")
            if isinstance(a.get("strategy_change_evidence"), str) and len(norm(a["strategy_change_evidence"])) < 8:
                errors.append(f"actions[{i}].strategy_change_evidence 去空白后至少需要 8 个字符")
        for metric in ("goal_progress_before", "goal_progress_after", "pressure_before", "pressure_after"):
            value = a.get(metric)
            if type(value) is not int or not 0 <= value <= 100:
                errors.append(f"actions[{i}].{metric} 必须是 0..100 的整数（不接受布尔值）")
        consequence = a.get("dramatic_consequence")
        if not isinstance(consequence, str) or not consequence.strip():
            errors.append(f"actions[{i}].dramatic_consequence 必须说明行动造成的持续剧情变化")
        consequence_quote = a.get("consequence_evidence")
        if not isinstance(consequence_quote, str) or not consequence_quote.strip():
            errors.append(f"actions[{i}].consequence_evidence 必须引用正文中的后果")
        elif len(norm(consequence_quote)) < 8:
            errors.append(f"actions[{i}].consequence_evidence 去空白后至少需要 8 个字符")
        before_ev, after_ev = a.get("state_before_evidence"), a.get("state_after_evidence")
        if isinstance(before_ev, str) and isinstance(after_ev, str) and norm(before_ev) and norm(before_ev) == norm(after_ev):
            errors.append(f"actions[{i}] 行动前后状态证据完全相同，不能证明状态发生变化")
        before, after = a.get("state_before"), a.get("state_after")
        if not isinstance(before, dict) or not before:
            errors.append(f"actions[{i}].state_before 必须是非空对象")
        if not isinstance(after, dict) or not after:
            errors.append(f"actions[{i}].state_after 必须是非空对象")
        if isinstance(before, dict) and isinstance(after, dict) and before and after:
            if set(before) != set(after):
                errors.append(f"actions[{i}] state_before/state_after 的状态维度必须一致")
            elif all(norm(before[k]) == norm(after[k]) for k in before):
                errors.append(f"actions[{i}] 行动前后状态完全不变，不能登记为有效推进")

    if len(action_ids) != len(set(action_ids)):
        errors.append("行动 id 重复")

    for i, c in enumerate(data["conflicts"]):
        if not isinstance(c, dict):
            errors.append(f"conflicts[{i}] 必须是对象")
            continue
        for key in ("desire_a", "desire_b"):
            if not isinstance(c.get(key), str) or c.get(key) not in known_desires:
                errors.append(f"conflicts[{i}].{key} 引用了不存在的欲望")
        for key in ("collision", "consequence"):
            if not isinstance(c.get(key), str) or not c[key].strip():
                errors.append(f"conflicts[{i}].{key} 必须是非空字符串")

    return errors


def audit(data, manuscript_text):
    findings = []
    desires = {d["id"]: d for d in data.get("desires", []) if isinstance(d, dict) and d.get("id")}
    by_desire = defaultdict(list)
    for a in data.get("actions", []):
        if isinstance(a, dict) and a.get("desire_id") in desires:
            by_desire[a["desire_id"]].append(a)

    manuscript_norm = norm(manuscript_text)
    used = set()
    for a in data.get("actions", []):
        if not isinstance(a, dict):
            continue
        q = norm(a.get("evidence_quote"))
        if len(q) < 8:
            findings.append({"level": "BLOCKER", "code": "EVIDENCE_TOO_SHORT", "ref": a.get("id"),
                             "message": "证据引文过短，不能作为行动发生的有效定位证据"})
        elif q not in manuscript_norm:
            findings.append({"level": "BLOCKER", "code": "EVIDENCE_NOT_FOUND", "ref": a.get("id"),
                             "message": "行动证据引文在正文中找不到，不能计入欲望驱动"})
        elif q in used:
            findings.append({"level": "WARN", "code": "DUPLICATE_EVIDENCE", "ref": a.get("id"),
                             "message": "多个行动复用同一段证据"})
        used.add(q)

    # Per-action paid cost: this is an already-paid concrete loss, distinct
    # from the global desire.cost (what the character is willing to pay).
    used_cost_evidence = {}
    vague_cost_terms = ("很危险", "很辛苦", "付出代价", "承担风险", "损失惨重", "十分困难", "付出了很多", "代价很大")
    for a in data.get("actions", []):
        if not isinstance(a, dict):
            continue
        ref = a.get("id")
        paid = norm(a.get("cost_paid"))
        quote = norm(a.get("cost_evidence"))
        if any(norm(term) in paid for term in vague_cost_terms):
            findings.append({"level": "WARN", "code": "COST_TOO_VAGUE", "ref": ref,
                             "message": "本次代价描述过于空泛；尽量写成已发生的具体损失，如失去钥匙、暴露身份、欠下人情或耗掉两小时"})
        if len(quote) < 8:
            findings.append({"level": "BLOCKER", "code": "COST_EVIDENCE_TOO_SHORT", "ref": ref,
                             "message": "行动代价证据过短，不能定位正文"})
        elif quote not in manuscript_norm:
            findings.append({"level": "BLOCKER", "code": "COST_EVIDENCE_NOT_FOUND", "ref": ref,
                             "message": "行动代价证据在正文中找不到；不能确认这项代价已写进正文"})
        elif quote in used_cost_evidence:
            findings.append({"level": "WARN", "code": "COST_EVIDENCE_REUSED", "ref": ref,
                             "message": "多条行动复用了同一段代价证据：" + str(used_cost_evidence[quote])})
        else:
            used_cost_evidence[quote] = ref

    used_state_evidence = {}
    for a in data.get("actions", []):
        if not isinstance(a, dict):
            continue
        before_ev, after_ev = norm(a.get("state_before_evidence")), norm(a.get("state_after_evidence"))
        for key, quote in (("state_before_evidence", before_ev), ("state_after_evidence", after_ev)):
            ref = a.get("id")
            if len(quote) < 8:
                findings.append({"level": "BLOCKER", "code": "STATE_EVIDENCE_TOO_SHORT", "ref": ref,
                                 "message": key + " 过短，不能定位正文中的状态"})
            elif quote not in manuscript_norm:
                findings.append({"level": "BLOCKER", "code": "STATE_EVIDENCE_NOT_FOUND", "ref": ref,
                                 "message": key + " 在正文中找不到；该状态变化不能计为有正文锚定"})
            elif quote in used_state_evidence:
                findings.append({"level": "WARN", "code": "STATE_EVIDENCE_REUSED", "ref": ref,
                                 "message": key + " 复用了另一条状态证据：" + str(used_state_evidence[quote])})
            else:
                used_state_evidence[quote] = ref
        if before_ev and after_ev and before_ev == after_ev:
            findings.append({"level": "BLOCKER", "code": "STATE_EVIDENCE_IDENTICAL", "ref": a.get("id"),
                             "message": "行动前后使用同一段正文证据，无法锚定状态变化"})

    # Dramatic consequence: distinct from the immediate result, it records what
    # remains changed in the story after the action. This is a text-presence check,
    # not semantic causality verification.
    used_consequence_evidence = {}
    for a in data.get("actions", []):
        if not isinstance(a, dict):
            continue
        quote = norm(a.get("consequence_evidence"))
        ref = a.get("id")
        if len(quote) < 8:
            findings.append({"level": "BLOCKER", "code": "CONSEQUENCE_EVIDENCE_TOO_SHORT", "ref": ref,
                             "message": "持续剧情后果引文过短，不能定位正文"})
        elif quote not in manuscript_norm:
            findings.append({"level": "BLOCKER", "code": "CONSEQUENCE_EVIDENCE_NOT_FOUND", "ref": ref,
                             "message": "持续剧情后果引文在正文中找不到；不能确认正文写出了这项后果"})
        elif quote in used_consequence_evidence:
            findings.append({"level": "WARN", "code": "CONSEQUENCE_EVIDENCE_REUSED", "ref": ref,
                             "message": "多条行动复用了同一段持续后果证据：" + str(used_consequence_evidence[quote])})
        else:
            used_consequence_evidence[quote] = ref
        consequence = norm(a.get("dramatic_consequence"))
        immediate = norm(a.get("immediate_result"))
        if consequence and immediate and consequence == immediate:
            findings.append({"level": "WARN", "code": "CONSEQUENCE_EQUALS_RESULT", "ref": ref,
                             "message": "持续剧情后果与即时结果完全相同；检查是否只登记了动作结果，没有登记后续局势变化"})

    # Strategy continuity: a changed strategy needs an anchored trigger; consecutive actions must connect.
    used_strategy_quotes = {}
    for a in data.get("actions", []):
        if not isinstance(a, dict):
            continue
        before, after = a.get("strategy_before"), a.get("strategy_after")
        if isinstance(before, str) and isinstance(after, str) and before.strip() != after.strip():
            reason = a.get("strategy_change_reason", "")
            quote = norm(a.get("strategy_change_evidence"))
            ref = a.get("id")
            if len(quote) < 8:
                findings.append({"level": "BLOCKER", "code": "STRATEGY_CHANGE_EVIDENCE_TOO_SHORT", "ref": ref, "message": "策略变化缺少足够长的正文触发证据"})
            elif quote not in manuscript_norm:
                findings.append({"level": "BLOCKER", "code": "STRATEGY_CHANGE_EVIDENCE_NOT_FOUND", "ref": ref, "message": "策略变化触发证据在正文中找不到"})
            elif quote in used_strategy_quotes:
                findings.append({"level": "WARN", "code": "STRATEGY_CHANGE_EVIDENCE_REUSED", "ref": ref, "message": "多次策略变化复用了同一段证据"})
            else:
                used_strategy_quotes[quote] = ref
            if not isinstance(reason, str) or not reason.strip():
                findings.append({"level": "BLOCKER", "code": "STRATEGY_CHANGE_REASON_MISSING", "ref": ref, "message": "策略发生变化却没有说明触发原因"})

    # Goal progress and primary-pressure evidence must be independently anchored.
    metric_evidence_seen = {}
    for a in data.get("actions", []):
        if not isinstance(a, dict):
            continue
        ref = a.get("id")
        base_quotes = {
            norm(a.get(key)) for key in (
                "evidence_quote", "cost_evidence", "consequence_evidence",
                "state_before_evidence", "state_after_evidence",
                "strategy_change_evidence",
            ) if norm(a.get(key))
        }
        local_metric_quotes = set()
        for before_key, after_key, evidence_key, label, code_prefix in (
            ("goal_progress_before", "goal_progress_after", "progress_evidence", "目标进度", "PROGRESS"),
            ("pressure_before", "pressure_after", "pressure_evidence", "主要阻力", "PRESSURE"),
        ):
            before, after = a.get(before_key), a.get(after_key)
            if type(before) is not int or type(after) is not int or before == after:
                continue
            quote = norm(a.get(evidence_key))
            if len(quote) < 12:
                findings.append({"level": "BLOCKER", "code": code_prefix + "_EVIDENCE_TOO_SHORT", "ref": ref,
                                 "message": label + "发生变化，但独立正文证据不足 12 个字符"})
                continue
            if quote not in manuscript_norm:
                findings.append({"level": "BLOCKER", "code": code_prefix + "_EVIDENCE_NOT_FOUND", "ref": ref,
                                 "message": label + "变化证据在正文中找不到"})
                continue
            if quote in base_quotes or quote in local_metric_quotes:
                findings.append({"level": "BLOCKER", "code": code_prefix + "_EVIDENCE_NOT_INDEPENDENT", "ref": ref,
                                 "message": label + "变化证据复用了本行动的行动/代价/状态/后果证据，或与另一项指标共用同一段引文"})
            elif quote in metric_evidence_seen:
                findings.append({"level": "WARN", "code": "METRIC_EVIDENCE_REUSED", "ref": ref,
                                 "message": label + "变化复用了另一条指标证据：" + str(metric_evidence_seen[quote])})
            else:
                metric_evidence_seen[quote] = ref
            local_metric_quotes.add(quote)
    for did, acts_for_chain in by_desire.items():
        ordered = [a for _, a in sorted(
            [(i, a) for i, a in enumerate(acts_for_chain) if type(a.get("chapter")) is int],
            key=lambda item: (item[1]["chapter"], item[0]))]
        for previous, current in zip(ordered, ordered[1:]):
            for prev_key, curr_key, code_name, label in (
                ("goal_progress_after", "goal_progress_before", "PROGRESS_CHAIN_BREAK", "目标进度"),
                ("pressure_after", "pressure_before", "PRESSURE_CHAIN_BREAK", "主要阻力"),
            ):
                prev_value, curr_value = previous.get(prev_key), current.get(curr_key)
                if type(prev_value) is int and type(curr_value) is int and prev_value != curr_value:
                    findings.append({"level": "WARN", "code": code_name,
                                     "ref": f"{previous.get('id')}->{current.get('id')}",
                                     "message": f"连续行动的{label}前后数值接不上"})
        if len(ordered) >= 4:
            recent = ordered[-4:]
            deltas = [a.get("goal_progress_after") - a.get("goal_progress_before")
                      for a in recent if type(a.get("goal_progress_before")) is int
                      and type(a.get("goal_progress_after")) is int]
            if len(deltas) == 4 and all(delta == 0 for delta in deltas):
                findings.append({"level": "WARN", "code": "GOAL_STAGNATION", "ref": did,
                                 "message": "最近连续 4 次行动的目标进度均无变化；检查是否原地打转"})
            pressure_deltas = [a.get("pressure_after") - a.get("pressure_before")
                               for a in recent if type(a.get("pressure_before")) is int
                               and type(a.get("pressure_after")) is int]
            if len(pressure_deltas) == 4 and all(delta == 0 for delta in pressure_deltas):
                findings.append({"level": "WARN", "code": "PRESSURE_FLATLINE", "ref": did,
                                 "message": "最近连续 4 次行动的主要阻力均无变化；仅提示复核，不代表剧情必须升级"})

    # Track state transitions per desire. The same tracked dimension must carry
    # forward from one action's after-state into the next action's before-state.
    for did, acts_for_chain in by_desire.items():
        ordered = [
            a for _, a in sorted(
                [(index, a) for index, a in enumerate(acts_for_chain)
                 if type(a.get("chapter")) is int],
                key=lambda item: (item[1]["chapter"], item[0])
            )
        ]
        for previous, current in zip(ordered, ordered[1:]):
            prev_strategy = previous.get("strategy_after")
            curr_strategy = current.get("strategy_before")
            if isinstance(prev_strategy, str) and isinstance(curr_strategy, str) and prev_strategy.strip() != curr_strategy.strip():
                findings.append({"level": "WARN", "code": "STRATEGY_CHAIN_BREAK", "ref": f"{previous.get('id')}->{current.get('id')}", "message": "上一行动结束后的策略与下一行动开始时的策略不一致；检查中间是否有未登记的策略调整"})
            prev_after = previous.get("state_after")
            curr_before = current.get("state_before")
            if not isinstance(prev_after, dict) or not isinstance(curr_before, dict):
                continue
            shared = set(prev_after) & set(curr_before)
            if not shared:
                findings.append({
                    "level": "WARN", "code": "STATE_CHAIN_UNLINKED",
                    "ref": f"{previous.get('id')}->{current.get('id')}",
                    "message": "连续行动没有共同追踪的状态维度，无法验证前后衔接；请复用至少一个状态维度"
                })
                continue
            broken = [key for key in shared if norm(prev_after[key]) != norm(curr_before[key])]
            if broken:
                findings.append({
                    "level": "WARN", "code": "STATE_CHAIN_BREAK",
                    "ref": f"{previous.get('id')}->{current.get('id')}",
                    "message": "同一欲望的连续行动状态接不上，需核实中间是否发生了未登记变化：" + "、".join(sorted(broken))
                })

    # Anti-stagnation: compare outcomes inside each desire chain. This is a
    # conservative text-pattern warning, not semantic plot understanding.
    for did, acts_for_chain in by_desire.items():
        ordered_loop = [a for _, a in sorted(
            [(i, a) for i, a in enumerate(acts_for_chain) if type(a.get("chapter")) is int],
            key=lambda item: (item[1]["chapter"], item[0]))]
        for previous, current in zip(ordered_loop, ordered_loop[1:]):
            prev_action, curr_action = norm(previous.get("action")), norm(current.get("action"))
            prev_result, curr_result = norm(previous.get("immediate_result")), norm(current.get("immediate_result"))
            prev_consequence = norm(previous.get("dramatic_consequence"))
            curr_consequence = norm(current.get("dramatic_consequence"))
            prev_strategy = norm(previous.get("strategy_after"))
            curr_strategy = norm(current.get("strategy_before"))
            same_action = bool(prev_action and curr_action and prev_action == curr_action)
            same_outcome = bool(prev_result and curr_result and prev_result == curr_result)
            same_aftermath = bool(prev_consequence and curr_consequence and prev_consequence == curr_consequence)
            # A changed strategy is evidence that a repeated attempt may be a
            # deliberate retry with a new method; do not label that pair a loop.
            strategy_continues = not prev_strategy or not curr_strategy or prev_strategy == curr_strategy
            if same_action and same_outcome and same_aftermath and strategy_continues:
                findings.append({"level": "WARN", "code": "ACTION_LOOP",
                                 "ref": f"{previous.get('id')}->{current.get('id')}",
                                 "message": "相邻行动的做法、即时结果和持续后果完全重复，且策略没有改变；检查是否只是重复写同一轮剧情"})

        if len(ordered_loop) >= 3:
            recent = ordered_loop[-3:]
            results = [norm(a.get("immediate_result")) for a in recent]
            consequences = [norm(a.get("dramatic_consequence")) for a in recent]
            strategies = [norm(a.get("strategy_after")) for a in recent]
            if (all(results) and len(set(results)) == 1
                    and all(consequences) and len(set(consequences)) == 1
                    and len(set(strategies)) == 1):
                findings.append({"level": "WARN", "code": "REPEATED_RESULT", "ref": did,
                                 "message": "最近连续 3 次行动得到完全相同的即时结果与持续后果，且策略未变；检查是否反复获得同一种结果而没有打开新局面"})

    for did, d in desires.items():
        acts = by_desire.get(did, [])
        span = d.get("active_chapters", [1, 10**9])
        if not isinstance(span, list) or len(span) != 2:
            continue
        start, end = span
        active = [a for a in acts if type(a.get("chapter")) is int and start <= a["chapter"] <= end]
        if not active:
            findings.append({"level": "BLOCKER", "code": "DESIRE_WITHOUT_AGENCY", "ref": did,
                             "message": f"{d.get('character')} 的欲望在第 {start}-{end} 章没有主动行动"})
        if len(active) == 1 and end - start >= 4:
            findings.append({"level": "WARN", "code": "LOW_AGENCY_DENSITY", "ref": did,
                             "message": "欲望持续窗口较长，但只有一次行动登记"})
        # Long inactive stretches inside an explicitly active desire window.
        # Four missing chapters are a review threshold, not a requirement to act
        # in every chapter. A desire with no actions is already handled above.
        if active:
            active_chapters = sorted({a["chapter"] for a in active
                                      if type(a.get("chapter")) is int
                                      and start <= a["chapter"] <= end})
            boundaries = [start - 1] + active_chapters + [end + 1]
            for left, right in zip(boundaries, boundaries[1:]):
                gap_start, gap_end = left + 1, right - 1
                if gap_end - gap_start + 1 >= 4:
                    findings.append({"level": "WARN", "code": "DESIRE_GAP",
                                     "ref": f"{did}:{gap_start}-{gap_end}",
                                     "message": f"该欲望被标记为持续活动，但第 {gap_start}-{gap_end} 章连续没有登记行动；检查它是否从主线/场景中消失，或应调整活动窗口"})
        desc = [norm(a.get("action")) for a in active]
        if len(desc) >= 3 and len(set(desc)) == 1:
            findings.append({"level": "WARN", "code": "SAME_ACTION_LOOP", "ref": did,
                             "message": "行动描述重复，检查人物是否原地打转"})
        for a in active:
            if not a.get("immediate_result"):
                findings.append({"level": "WARN", "code": "ACTION_WITHOUT_RESULT", "ref": a.get("id"),
                                 "message": "行动没有登记即时结果"})

    for i, c in enumerate(data.get("conflicts", [])):
        if not isinstance(c, dict):
            continue
        left, right = desires.get(c.get("desire_a")), desires.get(c.get("desire_b"))
        if not left or not right:
            findings.append({"level": "BLOCKER", "code": "CONFLICT_DANGLING", "ref": str(i),
                             "message": "冲突边引用了不存在的欲望"})
            continue
        if left.get("character") == right.get("character"):
            findings.append({"level": "WARN", "code": "SELF_CONFLICT_EDGE", "ref": str(i),
                             "message": "同一人物的内在两难需明确标注"})
        if norm(left.get("want")) == norm(right.get("want")) and norm(left.get("stakes")) == norm(right.get("stakes")):
            findings.append({"level": "WARN", "code": "FAKE_CONFLICT", "ref": str(i),
                             "message": "冲突双方欲望与利害完全相同，可能只是表面争执"})

    active_chars = {desires[a["desire_id"]]["character"] for a in data.get("actions", [])
                    if isinstance(a, dict) and a.get("desire_id") in desires}
    for ch in data.get("characters", []):
        name = ch.get("name") if isinstance(ch, dict) else str(ch)
        if name and name not in active_chars:
            findings.append({"level": "WARN", "code": "PASSENGER_CHARACTER", "ref": name,
                             "message": "人物没有已登记的主动欲望行动"})

    counts = defaultdict(int)
    for f in findings:
        counts[f["level"]] += 1
    return {"engine": "desire-engine", "version": VERSION, "status": "STRUCTURAL_AUDIT_ONLY",
            "summary": {"blockers": counts["BLOCKER"], "warnings": counts["WARN"], "findings": len(findings)},
            "findings": findings,
            "limits": ["不评价文笔、人物魅力、情绪强度或读者是否喜欢。",
                       "引文命中只证明登记内容出现在正文，不证明行动有戏剧价值。",
                       "8 字门槛只是过滤过短引文，不证明引文能代表完整行动。",
                       "状态引文命中只证明文字出现在正文，不证明语义支持登记状态或行动因果。",
                       "持续后果引文只证明相关文字出现，不证明该后果确由行动造成。",
                       "本工具不复制 ULF 事实/因果账本；语义因果仍由 ULF 既有审计及人工盲读处理。",
                       "不替代 ULF 的事实、因果、知识、感知与连续性审计。",
                       "本报告不得单独作为发布通过或文学质量评分。"]}


def main():
    p = argparse.ArgumentParser(description="Desire Engine v1.9.0")
    s = p.add_subparsers(dest="cmd", required=True)
    v = s.add_parser("validate")
    v.add_argument("input")
    a = s.add_parser("audit")
    a.add_argument("input")
    a.add_argument("--manuscript")
    a.add_argument("--out")
    n = p.parse_args()
    try:
        d = load(n.input)
        errors = validate(d)
        if errors:
            print(json.dumps({"valid": False, "errors": errors}, ensure_ascii=False, indent=2))
            return 2
        if n.cmd == "validate":
            print("VALID")
            return 0
        manuscript_path = n.manuscript or d["manuscript"]
        manuscript = Path(manuscript_path).read_text(encoding="utf-8")
        report = audit(d, manuscript)
        out = json.dumps(report, ensure_ascii=False, indent=2)
        if n.out:
            Path(n.out).write_text(out, encoding="utf-8")
        print(out)
        return 0
    except Exception as e:
        print("ERROR: " + str(e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
