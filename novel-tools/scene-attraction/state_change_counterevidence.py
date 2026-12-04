# -*- coding: utf-8 -*-
"""Conservative within-scene counterevidence audit for SAE (stdlib only).

Finds explicit later statements that may retract, reverse, or contradict a
previously detected state change. Candidates never erase the original evidence
and never alter scene status automatically.
"""
import re

COUNTER_PATTERNS = {
    "goal": re.compile(r"(?:又改回|重新改回|恢复原(?:定)?目标|仍然坚持原目标|(?:并未|没有)放弃(?:原|原定|原来的|原先的)?目标|目标并未改变|仍按原计划)"),
    "resource": re.compile(r"(?:被收回|收回了|退回|退还|追回|没收|冻结|撤销|作废|未到账|没有到账|并未到账|没有拿到|并未拿到|未能获得|没有获得|并未获得|付款失败|转账失败|款项未到|合同作废|资源仍未增加)"),
    "information": re.compile(r"(?:此前(?:的)?判断(?:是)?错误(?:的)?|判断错误|认错了|认错|误认|误判|被证伪|证实(?:为)?假|证明(?:是)?假的|并非事实|不是真的|是假消息|传闻不实|并不属实|所谓.{0,8}并不存在)"),
    "relationship": re.compile(r"(?:重新决裂|再次决裂|再次背叛|信任再次破裂|不再信任|仍不信任|仍然不相信|盟约解除|解除同盟|和解失败|关系再次恶化|再次反目)"),
    "risk": re.compile(r"(?:危机仍未解除|警报仍未解除|警报未解除|仍在被追捕|仍遭追捕|依旧危险|仍然危险|并未脱险|没有脱险|未能脱险|危险并未解除|风险仍然(?:很高|存在|升高)|再次暴露|行踪再次暴露|身份再次暴露)"),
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
                    shared = sorted(original_anchors & _anchors(paragraph))
                    if len(shared) < 2 and not any(len(term) >= 4 for term in shared):
                        continue
                    rows.append({
                        "dimension": dimension,
                        "original_paragraph": original_index,
                        "counterevidence_paragraph": index + 1,
                        "original_trigger": hit.get("trigger", ""),
                        "counterevidence_trigger": match.group(0),
                        "shared_anchors": shared[:10],
                        "original_quote": original_quote[:220],
                        "counterevidence_quote": paragraph[:220],
                        "status": "COUNTEREVIDENCE_CANDIDATE",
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
        "candidates": rows,
        "policy": "explicit_dimension_specific_countercue_plus_shared_lexical_anchors",
        "limitations": [
            "counterevidence_is_a_review_candidate_not_proof_the_original_change_was_false",
            "does_not_infer_causality_or_resolve_semantic_contradictions",
            "only_later_paragraphs_and_a_small_fixed_cue_lexicon_are_checked",
            "original_state_change_evidence_is_never_deleted",
        ],
    }
