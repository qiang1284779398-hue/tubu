# -*- coding: utf-8 -*-
"""Conservative within-scene counterevidence audit for SAE (stdlib only).

Finds explicit later statements that may retract, reverse, or contradict a
previously detected state change. Candidates never erase the original evidence
and never alter scene status automatically.
"""
import re
from state_object_binding import binding_compatibility

COUNTER_PATTERNS = {
    "goal": re.compile(r"(?:又改回|重新改回|恢复原(?:定)?目标|仍然坚持原目标|(?:并未|没有)放弃(?:原|原定|原来的|原先的)?目标|目标并未改变|仍按原计划)"),
    "resource": re.compile(r"(?:被收回|收回了|退回|退还|追回|没收|冻结|撤销|作废|未到账|没有到账|并未到账|没有拿到|并未拿到|未能获得|没有获得|并未获得|付款失败|转账失败|款项未到|合同作废|资源仍未增加)"),
    "information": re.compile(r"(?:此前(?:的)?判断(?:是)?错误(?:的)?|判断错误|认错了|认错|误认|误判|被证伪|证实(?:为)?假|证明(?:是)?假的|并非事实|不是真的|是假消息|传闻不实|并不属实|所谓.{0,8}并不存在)"),
    "relationship": re.compile(r"(?:重新决裂|再次决裂|再次背叛|信任再次破裂|不再信任|仍不信任|仍然不相信|盟约解除|解除同盟|和解失败|关系再次恶化|再次反目)"),
    "risk": re.compile(r"(?:危机仍未解除|警报仍未解除|警报未解除|仍在被追捕|仍遭追捕|依旧危险|仍然危险|并未脱险|没有脱险|未能脱险|危险并未解除|风险仍然(?:很高|存在|升高)|再次暴露|行踪再次暴露|身份再次暴露)"),
}

RESOLUTION_PATTERNS = {
    "goal": re.compile(r"(?:重新确定目标|重新改回目标|恢复原目标|再次以.{0,12}为目标|继续执行原计划)"),
    "resource": re.compile(r"(?:重新到账|款项已到账|再次拿到|重新拿到|重新生效|恢复使用|重新发放|撤销决定被撤销|解冻|重新获得)"),
    "information": re.compile(r"(?:复核确认|再次证实|最终证实为真|事实确实如此|证据证实|确认并非误判|证明判断正确)"),
    "relationship": re.compile(r"(?:重新和好|恢复信任|重新结盟|再次结盟|重归于好|重新达成和解)"),
    "risk": re.compile(r"(?:危机解除|警报解除|成功脱险|停止追捕|不再被追捕|危险已经解除|安全撤离)"),
}

ANCHOR_STOP = {
    "罗青", "林岚", "周师傅", "王主任", "后来", "随后", "第二天", "次日",
    "之前", "此前", "已经", "仍然", "依旧", "目标", "资源", "信息", "关系",
    "风险", "合同", "档案", "编号", "身份", "警报", "两人", "他们", "这个",
}
UNASSERTED = re.compile(r"(?:如果|假如|可能|打算|准备|计划|考虑|提议|建议|传闻|据称|声称|尚未|并未发生|没有发生)")
DENIAL = re.compile(r"(?:传闻不实|传言不实|被证伪|并非事实|不是真的|是假消息|并不属实)")


def _anchors(text):
    terms = set()
    for term in re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z]{3,}|\d{3,}", str(text or "")):
        if term not in ANCHOR_STOP and len(term) >= 2:
            terms.add(term.lower())
    return terms


def audit_state_change_counterevidence(paragraphs, state_changes):
    """Return later same-scene counterevidence candidates, retaining original claims."""
    paragraphs = [str(x) for x in paragraphs]
    rows = []
    for dimension, hits in (state_changes or {}).items():
        pattern = COUNTER_PATTERNS.get(dimension)
        if pattern is None:
            continue
        for hit in hits:
            original_index = int(hit.get("paragraph", 0))
            if original_index < 1 or original_index > len(paragraphs):
                continue
            original_quote = hit.get("quote", paragraphs[original_index - 1])
            original_anchors = _anchors(original_quote)
            for index in range(original_index, len(paragraphs)):
                paragraph = paragraphs[index]
                for match in pattern.finditer(paragraph):
                    prefix = paragraph[max(0, match.start() - 12):match.start()]
                    clause_end = re.search(r"[。！？；\n]", paragraph[match.end():])
                    end = match.end() + (clause_end.start() if clause_end else len(paragraph[match.end():]))
                    clause = paragraph[max(0, paragraph.rfind("。", 0, match.start()) + 1):end]
                    if UNASSERTED.search(prefix + clause) or DENIAL.search(clause):
                        continue
                    binding = binding_compatibility(original_quote, paragraph)
                    if not binding["compatible"]:
                        continue
                    shared = sorted(original_anchors & _anchors(paragraph))
                    if len(shared) < 2 and not any(len(term) >= 4 for term in shared):
                        continue
                    resolution_pattern = RESOLUTION_PATTERNS.get(dimension)
                    later_resolution = None
                    if resolution_pattern is not None:
                        for later_index in range(index + 1, len(paragraphs)):
                            later_paragraph = paragraphs[later_index]
                            for resolution_match in resolution_pattern.finditer(later_paragraph):
                                resolution_prefix = later_paragraph[max(0, resolution_match.start() - 12):resolution_match.start()]
                                resolution_end_match = re.search(r"[。！？；\\n]", later_paragraph[resolution_match.end():])
                                resolution_end = resolution_match.end() + (resolution_end_match.start() if resolution_end_match else len(later_paragraph[resolution_match.end():]))
                                resolution_clause = later_paragraph[max(0, later_paragraph.rfind("。", 0, resolution_match.start()) + 1):resolution_end]
                                if UNASSERTED.search(resolution_prefix + resolution_clause) or DENIAL.search(resolution_clause):
                                    continue
                                resolution_binding = binding_compatibility(paragraph, later_paragraph)
                                if not resolution_binding["compatible"]:
                                    continue
                                resolution_shared = sorted(_anchors(paragraph) & _anchors(later_paragraph))
                                if len(resolution_shared) < 2 and not any(len(term) >= 4 for term in resolution_shared):
                                    continue
                                later_resolution = {
                                    "paragraph": later_index + 1,
                                    "trigger": resolution_match.group(0),
                                    "quote": later_paragraph[:220],
                                    "shared_anchors": resolution_shared[:10],
                                    "object_binding": resolution_binding,
                                    "status": "LATER_REVERSAL_CANDIDATE",
                                }
                                break
                            if later_resolution:
                                break
                    rows.append({
                        "dimension": dimension,
                        "original_paragraph": original_index,
                        "counterevidence_paragraph": index + 1,
                        "original_trigger": hit.get("trigger", ""),
                        "counterevidence_trigger": match.group(0),
                        "shared_anchors": shared[:10],
                        "object_binding": binding,
                        "original_quote": original_quote[:220],
                        "counterevidence_quote": paragraph[:220],
                        "status": "COUNTEREVIDENCE_CANDIDATE",
                        "later_reversal_candidate": later_resolution,
                        "original_change_retained": True,
                        "auto_invalidate": False,
                        "auto_scene_status_change": False,
                    })
                    break
                else:
                    continue
                break
    return {
        "scope": "later_paragraphs_within_same_scene_only",
        "candidate_count": len(rows),
        "later_reversal_candidate_count": sum(bool(x.get("later_reversal_candidate")) for x in rows),
        "candidates": rows,
        "policy": "explicit_dimension_specific_countercue_plus_shared_lexical_anchors",
        "limitations": [
            "counterevidence_is_a_review_candidate_not_proof_the_original_change_was_false",
            "does_not_infer_causality_or_resolve_semantic_contradictions",
            "only_later_paragraphs_and_a_small_fixed_cue_lexicon_are_checked",
            "original_state_change_evidence_is_never_deleted",
            "later_reversal_is_only_a_candidate_and_never_cancels_the_counterevidence_automatically",
        ],
    }


def audit_state_change_effectiveness(paragraphs, state_changes, followthrough=None,
                                     counterevidence=None):
    """Classify the observable scene-local status of each detected state change.

    This is an evidence ledger, not a semantic truth or literary-value score.
    A missing follow-through is reported as unverified, never as a failed change.
    """
    paragraphs = [str(x) for x in paragraphs]
    followthrough = followthrough or {}
    counterevidence = counterevidence or {}
    counter_rows = counterevidence.get("candidates", [])
    rows = []
    for dimension, hits in (state_changes or {}).items():
        support_rows = followthrough.get(dimension, [])
        for hit in hits:
            origin = int(hit.get("paragraph", 0))
            if origin < 1 or origin > len(paragraphs):
                continue
            related_counters = [
                row for row in counter_rows
                if row.get("dimension") == dimension
                and row.get("original_paragraph") == origin
            ]
            later_counters = [row for row in related_counters
                              if row.get("counterevidence_paragraph", 0) > origin]
            latest_counter = max(later_counters,
                                 key=lambda row: row.get("counterevidence_paragraph", 0),
                                 default=None)
            restoration = (latest_counter or {}).get("later_reversal_candidate")
            support = next((row for row in support_rows
                            if row.get("change_paragraph") == origin
                            and row.get("corroborated")), None)

            if latest_counter and restoration:
                status = "TEMPORARY_REVERSAL_THEN_RESTORATION_CANDIDATE"
                terminal = "RESTORATION_CANDIDATE"
                terminal_paragraph = restoration.get("paragraph")
            elif latest_counter:
                status = "REVERSED_BY_LATER_COUNTEREVIDENCE_CANDIDATE"
                terminal = "COUNTEREVIDENCE_CANDIDATE"
                terminal_paragraph = latest_counter.get("counterevidence_paragraph")
            elif support:
                status = "CHANGE_WITH_LATER_SCENE_LOCAL_SUPPORT"
                terminal = "NO_COUNTEREVIDENCE_DETECTED"
                terminal_paragraph = support.get("followthrough_evidence", [{}])[0].get("paragraph")
            else:
                status = "CHANGE_WITHOUT_LATER_TRACE_UNVERIFIED"
                terminal = "UNVERIFIED"
                terminal_paragraph = origin

            rows.append({
                "dimension": dimension,
                "change_paragraph": origin,
                "trigger": hit.get("trigger", ""),
                "change_quote": hit.get("quote", paragraphs[origin - 1])[:220],
                "status": status,
                "terminal_evidence_status": terminal,
                "terminal_evidence_paragraph": terminal_paragraph,
                "later_support_found": bool(support),
                "counterevidence_candidate_count": len(later_counters),
                "restoration_candidate": restoration,
                "scope": "same_scene_only",
                "auto_invalidate": False,
                "auto_scene_status_change": False,
            })
    return {
        "scope": "single_scene_only",
        "candidate_count": len(rows),
        "status_counts": {key: sum(row["status"] == key for row in rows)
                          for key in sorted({row["status"] for row in rows})},
        "changes": rows,
        "policy": "ordered_evidence_ledger_no_semantic_truth_or_quality_verdict",
        "limitations": [
            "absence_of_later_trace_is_unverified_not_proof_the_change_did_not_happen",
            "lexical_counterevidence_and_restoration_are_candidates_not_semantic_resolution",
            "scene_end_status_is_limited_to_detected_paragraphs_in_this_scene",
            "no_cross_scene_persistence_or_causal_inference",
            "never_changes_scene_status_or_deletes_original_change_evidence",
        ],
    }
