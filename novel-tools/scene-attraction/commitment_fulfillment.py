# -*- coding: utf-8 -*-
"""Conservative, scene-local promise/commitment fulfillment evidence ledger.

This module detects explicit commitments with a small supported action lexicon.
Later evidence is linked only inside the paragraph list supplied by the caller
(one scene). It never infers a broken promise from missing text.
"""
import re
from state_object_binding import binding_compatibility

COMMITMENT_RE = re.compile(r"(?:承诺|答应|保证|发誓|许诺|允诺|立誓|一言为定)")
ACTION_PATTERNS = {
    "delivery": re.compile(r"(?:交给|交付|递交|转交|递给|送来|送到|归还|交还|提交)"),
    "payment": re.compile(r"(?:付款|支付|转账|打款|还款|还钱|付清|偿还)"),
    "repair": re.compile(r"(?:修好|修复|修理|修补)"),
    "rescue": re.compile(r"(?:救出|救回|营救|带出)"),
    "contact": re.compile(r"(?:联系|打电话|发消息|回信|回复)"),
    "signing": re.compile(r"(?:签署|签字|盖章)"),
    "completion": re.compile(r"(?:办妥|处理完|完成)"),
}
BREACH_RE = re.compile(r"(?:食言|爽约|违约|违背承诺|不守承诺|没有兑现承诺|未兑现承诺|拒不履行承诺)")
ATTEMPT_RE = re.compile(r"(?:尝试|试图|准备|打算|计划|前往|赶去|拟|去把|去将)")
BLOCKED_RE = re.compile(r"(?:被.{0,8}(?:拦住|拒收|拒绝|阻止|挡住)|遭到拒绝|不让.{0,8}(?:交付|进入|付款)|无权.{0,8}(?:操作|交付|支付)|操作失败|交付失败|付款失败)")
NONCOMPLETION_RE = re.compile(r"(?:没有|并未|未能|始终没有|一直没有|从未|一直未).{0,14}(?:交给|交付|递交|转交|递给|送来|送到|归还|交还|提交|付款|支付|转账|打款|还款|还钱|付清|偿还|修好|修复|修理|修补|救出|救回|营救|带出|联系|打电话|发消息|回信|回复|签署|签字|盖章|办妥|处理完|完成)")
UNASSERTED_OPERATION_RE = re.compile(r"(?:如果|假如|倘若|若是|一旦|可能|或许|准备|打算|计划|拟|提议|建议|希望|想要|应该|应当|必须|需要|据说|据称|传闻|声称|未必|不一定|明天|后天|今晚|明早|稍后|以后|将来|未来|会把|会将|会在|将会|将要)")
NOT_COMMITMENT_RE = re.compile(r"(?:没有|并未|没|拒绝|否认).{0,10}$")
REPORTED_RE = re.compile(r"(?:据说|据称|传闻|听说|声称|有人说)")
CLAUSE_SPLIT_RE = re.compile(r"[。！？；\n]+")
ANCHOR_SPLITTERS = [
    "一言为定", "违背承诺", "不守承诺", "没有兑现承诺", "未兑现承诺",
    "承诺", "答应", "保证", "发誓", "许诺", "允诺", "立誓",
    "交给", "交付", "递交", "转交", "递给", "送来", "送到", "归还", "交还", "提交",
    "付款", "支付", "转账", "打款", "还款", "还钱", "付清", "偿还",
    "修好", "修复", "修理", "修补", "救出", "救回", "营救", "带出",
    "联系", "打电话", "发消息", "回信", "回复", "签署", "签字", "盖章",
    "办妥", "处理完", "完成", "食言", "爽约", "违约",
    "我", "我们", "你", "你们", "他", "她", "他们", "她们", "自己", "对方",
    "罗青", "林岚", "周师傅", "王主任",
    "明天", "后天", "今天", "今晚", "明早", "明晚", "随后", "之后", "次日",
    "必须", "应该", "应当", "需要", "一定", "马上", "尽快", "会", "将", "要",
    "把", "被", "给", "向", "对", "替", "为", "从", "到", "在",
]
ANCHOR_SPLIT_RE = re.compile("|".join(re.escape(x) for x in sorted(ANCHOR_SPLITTERS, key=len, reverse=True)))
ANCHOR_STOP = {
    "事情", "东西", "东西", "事情", "这个", "那个", "一些", "所有", "任何",
    "目标", "任务", "工作", "问题", "责任", "承诺", "答应", "保证", "发誓",
    "随后", "之后", "次日", "今天", "明天", "今晚", "尽快", "已经", "终于",
    "如果", "可能", "应该", "需要", "必须", "对方", "自己", "别人",
}


def _clauses(text):
    return [part.strip() for part in CLAUSE_SPLIT_RE.split(str(text or "")) if part.strip()]


def _anchors(text):
    """Extract conservative object-like lexical anchors; not entity resolution."""
    anchors = set()
    for fragment in ANCHOR_SPLIT_RE.split(str(text or "")):
        for token in re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}|[0-9]{2,}|[\u4e00-\u9fff]{2,}", fragment):
            token = token.lower()
            if token not in ANCHOR_STOP and len(token) >= 2:
                anchors.add(token)
    return anchors


def _action_matches(text):
    found = []
    for action_class, pattern in ACTION_PATTERNS.items():
        for match in pattern.finditer(text):
            found.append((match.start(), action_class, match.group(0)))
    found.sort(key=lambda item: (item[0], item[1]))
    return found


def _commitment_is_asserted(clause, match):
    prefix = clause[max(0, match.start() - 18):match.start()]
    if REPORTED_RE.search(prefix):
        return False
    if re.search(r"(?:没有|并未|没|拒绝|否认).{0,8}$", prefix):
        return False
    if re.search(r"(?:违背(?:了)?|不守|没有兑现|未兑现|拒不履行)$", prefix):
        return False
    if re.search(r"(?:如果|假如|倘若|可能|或许|打算|准备|计划|提议|建议|希望|想要|据说|据称|传闻|声称).{0,16}$", prefix):
        return False
    if re.search(r"(?:违背|不守|没有兑现|未兑现|拒不履行)$", prefix):
        return False
    return True


def _match_object(commitment_clause, later_clause):
    binding = binding_compatibility(commitment_clause, later_clause)
    if not binding.get("compatible", False):
        return False, [], binding, "incompatible"
    shared = sorted(_anchors(commitment_clause) & _anchors(later_clause))
    strong = bool(binding.get("shared_binding_keys"))
    if not strong and not shared:
        return False, shared, binding, "unbound"
    return True, shared[:10], binding, "exact_key" if strong else "lexical_only"


def _classify_later_clause(clause, action_class):
    """Return one evidence status; plans and hypotheticals are not performance."""
    breach = BREACH_RE.search(clause)
    action_hits = _action_matches(clause)
    matching_action = next((item for item in action_hits if item[1] == action_class), None)

    if breach:
        return "EXPLICIT_BREACH_CANDIDATE", breach.group(0), matching_action
    if matching_action is None:
        return None, None, None
    if UNASSERTED_OPERATION_RE.search(clause):
        return None, None, None
    if BLOCKED_RE.search(clause):
        return "FULFILLMENT_BLOCKED_CANDIDATE", matching_action[2], matching_action
    if NONCOMPLETION_RE.search(clause):
        return "EXPLICIT_NONFULFILLMENT_CANDIDATE", matching_action[2], matching_action
    if ATTEMPT_RE.search(clause):
        return "FULFILLMENT_ATTEMPT_ONLY_CANDIDATE", matching_action[2], matching_action
    return "FULFILLMENT_EVENT_CANDIDATE", matching_action[2], matching_action


def audit_scene_commitments(paragraphs):
    """Audit explicit, action-bearing commitments and later same-scene evidence."""
    paragraphs = [str(value) for value in paragraphs]
    rows = []
    for index, paragraph in enumerate(paragraphs):
        for clause in _clauses(paragraph):
            for match in COMMITMENT_RE.finditer(clause):
                if not _commitment_is_asserted(clause, match):
                    continue
                actions = _action_matches(clause)
                if not actions:
                    rows.append({
                        "commitment_paragraph": index + 1,
                        "commitment_trigger": match.group(0),
                        "commitment_action_class": None,
                        "commitment_action_trigger": None,
                        "commitment_quote": clause[:220],
                        "status": "COMMITMENT_ACTION_NOT_CLASSIFIED",
                        "later_evidence": [],
                        "latest_evidence": None,
                        "scope": "same_scene_only",
                        "actor_identity_resolved": False,
                        "auto_accept_fulfillment": False,
                        "auto_reject_fulfillment": False,
                        "auto_scene_status_change": False,
                    })
                    continue
                seen_classes = set()
                for _, action_class, action_trigger in actions:
                    if action_class in seen_classes:
                        continue
                    seen_classes.add(action_class)
                    events = []
                    for later_index in range(index + 1, len(paragraphs)):
                        later_paragraph = paragraphs[later_index]
                        for later_clause in _clauses(later_paragraph):
                            status, event_trigger, matching_action = _classify_later_clause(
                                later_clause, action_class
                            )
                            if status is None:
                                continue
                            compatible, shared, binding, binding_strength = _match_object(
                                clause, later_clause
                            )
                            if not compatible:
                                continue
                            events.append({
                                "paragraph": later_index + 1,
                                "status": status,
                                "trigger": event_trigger,
                                "action_trigger": matching_action[2] if matching_action else None,
                                "quote": later_clause[:220],
                                "shared_anchors": shared,
                                "object_binding": binding,
                                "binding_strength": binding_strength,
                            })
                    latest = events[-1] if events else None
                    rows.append({
                        "commitment_paragraph": index + 1,
                        "commitment_trigger": match.group(0),
                        "commitment_action_class": action_class,
                        "commitment_action_trigger": action_trigger,
                        "commitment_quote": clause[:220],
                        "status": latest["status"] if latest else "COMMITMENT_WITHOUT_LATER_EVIDENCE",
                        "later_evidence": events,
                        "latest_evidence": latest,
                        "scope": "same_scene_only",
                        "actor_identity_resolved": False,
                        "auto_accept_fulfillment": False,
                        "auto_reject_fulfillment": False,
                        "auto_scene_status_change": False,
                    })
    counts = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    return {
        "scope": "single_scene_only",
        "candidate_count": len(rows),
        "status_counts": counts,
        "commitments": rows,
        "policy": "explicit_commitment_plus_supported_action_plus_later_same_scene_object_bound_evidence",
        "limitations": [
            "only_explicit_commitment_markers_and_seven_supported_action_classes_are_checked",
            "commitment_speaker_and_executor_identity_are_not_resolved",
            "lexical_object_anchors_without_exact_ids_are_weak_review_links",
            "missing_later_evidence_is_unverified_not_breach_or_nonfulfillment",
            "attempts_blockage_nonfulfillment_and_explicit_breach_are_separate_statuses",
            "same_scene_only_no_cross_scene_or_long_term_promise_tracking",
            "never_accepts_or_rejects_a_promise_or_changes_scene_status_automatically",
        ],
    }
