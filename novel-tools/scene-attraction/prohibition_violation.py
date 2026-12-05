# -*- coding: utf-8 -*-
"""Scene-local prohibition / forbidden-act evidence ledger (stdlib only).

A detected prohibition is a textual restriction, not proof of a binding promise.
Later matching actions are reported as candidates only. Missing evidence never
proves compliance, and actor identity / motive are not inferred.
"""
import re
from state_object_binding import binding_compatibility

ACTION_PATTERNS = {
    "delivery": re.compile(r"(?:交出|交给|交付|递交|转交|递给|送来|送到|归还|交还|提交)"),
    "disclosure": re.compile(r"(?:泄露|泄密|透露|公开|曝光|公布|外传|告知|告诉)"),
    "harm": re.compile(
        r"(?:伤害|袭击|攻击|殴打|打(?:了)?(?=(?:他|她|他们|她们|林岚|罗青|周师傅|王主任))|"
        r"杀害|杀死|杀(?:了)?(?=(?:他|她|他们|她们|林岚|罗青|周师傅|王主任))|"
        r"刺伤|开枪(?:射击|打)|下毒|推下|虐待|绑架)"
    ),
}
PROHIBITION_RE = re.compile(
    r"(?:绝对不能|绝不能|决不能|绝不|决不|绝不可|绝不会|不得(?!不)|不许|不准|"
    r"禁止|严禁|不可|不能(?!不)|不可以|不要|别|切勿|勿)"
)
REPORTED_RE = re.compile(r"(?:据说|据称|传闻|听说|声称|有人说|据.{0,4}透露)")
HYPOTHETICAL_RE = re.compile(
    r"(?:如果|假如|倘若|若是|可能|或许|计划|打算|准备|拟|提议|建议|希望|想要|"
    r"据说|据称|传闻|声称|一旦|除非|未必|不一定)"
)
NEGATED_ACT_RE = re.compile(r"(?:没有|并未|未曾|不曾|没|未能|尚未|从未).{0,6}$")
ATTEMPT_RE = re.compile(r"(?:尝试|试图|准备|打算|计划|拟|去把|去将)")
BLOCKED_RE = re.compile(
    r"(?:被.{0,8}(?:拦住|阻止|挡住|制止)|遭到制止|遭到阻止|未遂|"
    r"被及时制止|被当场拦下)"
)
COERCION_RE = re.compile(r"(?:被迫|遭胁迫|受.{0,4}威胁|在.{0,6}威胁下|迫于.{0,6}(?:威胁|压力))")
CLAUSE_SPLIT_RE = re.compile(r"[。！？；\n]+|(?:但(?:是)?|然而|不过|可是|反而|另一方面)")
PRE_OBJECT_RE = re.compile(r"(?:把|将)([\u4e00-\u9fffA-Za-z0-9_-]{1,16})$")
POST_OBJECT_RE = re.compile(
    r"^(?:了|过|到|向|对|给|出|掉|开|起|下|走)?"
    r"([\u4e00-\u9fff]{1,8}|[A-Za-z0-9][A-Za-z0-9_-]{2,})"
)
OBJECT_STOP = {
    "事情", "东西", "这个", "那个", "一些", "大家", "别人", "任何人",
    "行为", "事情", "然后", "随后", "之后", "但是", "然而",
    "不能", "不可", "不准", "不得", "禁止", "严禁", "绝不", "决不",
    "绝不能", "决不能", "绝不会", "不要", "切勿", "勿",
    "泄露", "泄密", "透露", "公开", "曝光", "公布", "外传", "告知", "告诉",
    "交出", "交给", "交付", "递交", "转交", "递给", "送来", "送到", "归还", "交还", "提交",
    "伤害", "袭击", "攻击", "殴打", "杀害", "杀死", "刺伤", "开枪", "下毒", "推下", "虐待", "绑架",
    "我", "我们", "你", "你们", "他", "她", "他们", "她们", "自己",
    "明天", "后天", "今晚", "明早", "稍后", "以后", "将来", "未来",
}
NEGATED_LEAD_RE = re.compile(r"(?:不是说|并不是说|并非要求|并非禁止|所谓)")
COERCION_NOTE = "coercion_is_context_not_automatic_exemption"


def _clauses(text):
    return [part.strip() for part in CLAUSE_SPLIT_RE.split(str(text or "")) if part.strip()]


def _action_matches(text):
    found = []
    for action_class, pattern in ACTION_PATTERNS.items():
        for match in pattern.finditer(text):
            found.append((match.start(), action_class, match.group(0), match.end()))
    found.sort(key=lambda item: (item[0], item[1]))
    return found


def _target_signature(clause, action_match, action_class):
    """Extract a small target signature around the action; not entity resolution."""
    start, _, _, end = action_match
    tokens = set()
    prefix = clause[max(0, start - 22):start]
    before = PRE_OBJECT_RE.search(prefix)
    if before:
        token = before.group(1)
        if token not in OBJECT_STOP:
            tokens.add(token.lower())
    suffix = clause[end:end + 18]
    after = POST_OBJECT_RE.match(suffix)
    if after:
        token = after.group(1)
        if token not in OBJECT_STOP:
            tokens.add(token.lower())
    # A prohibition may explicitly target a quoted object or a strong identifier.
    binding = binding_compatibility(clause, clause)
    strong_keys = binding.get("left_binding_keys", [])
    return tokens, strong_keys


def _is_prohibition_clause(clause, action_match):
    start, _, _, _ = action_match
    for marker in PROHIBITION_RE.finditer(clause):
        # The marker must be close to the prohibited verb. This also supports
        # object-first forms such as "名单不得交出".
        if abs(start - marker.end()) > 24 and not (marker.start() <= start and start - marker.end() <= 24):
            continue
        prefix = clause[max(0, marker.start() - 18):marker.start()]
        if REPORTED_RE.search(prefix) or HYPOTHETICAL_RE.search(prefix):
            continue
        if NEGATED_LEAD_RE.search(prefix):
            continue
        # "不得不泄露" means compulsion, not a prohibition.
        if clause[marker.end():].startswith("不"):
            continue
        return marker
    return None


def _later_event_status(clause, action_match):
    start, action_class, trigger, end = action_match
    prefix = clause[max(0, start - 10):start]
    if REPORTED_RE.search(clause) or HYPOTHETICAL_RE.search(clause):
        return None
    if NEGATED_ACT_RE.search(prefix):
        return None
    if re.search(r"(?:不会|不能|不可|不准|不得|没有|并未|未曾|不曾).{0,6}$", prefix):
        return None
    if BLOCKED_RE.search(clause):
        return "PROHIBITION_ACT_BLOCKED_CANDIDATE"
    if ATTEMPT_RE.search(clause):
        return "PROHIBITION_ACT_ATTEMPT_CANDIDATE"
    if COERCION_RE.search(clause):
        return "PROHIBITION_ACT_COERCED_CANDIDATE"
    return "PROHIBITION_VIOLATION_EVENT_CANDIDATE"


def _same_target(origin_clause, origin_match, later_clause, later_match):
    original_binding = binding_compatibility(origin_clause, later_clause)
    if not original_binding.get("compatible", False):
        return False, [], original_binding, "incompatible"
    left_tokens, _ = _target_signature(origin_clause, origin_match, origin_match[1])
    right_tokens, _ = _target_signature(later_clause, later_match, later_match[1])
    shared = sorted(left_tokens & right_tokens)
    strong = bool(original_binding.get("shared_binding_keys"))
    if strong:
        return True, shared[:8], original_binding, "exact_key"
    if shared:
        return True, shared[:8], original_binding, "lexical_target"
    return False, [], original_binding, "target_unresolved"


def audit_scene_prohibitions(paragraphs):
    """Return same-scene prohibition and later-violation candidates."""
    paragraphs = [str(value) for value in paragraphs]
    ordered = []
    for paragraph_index, paragraph in enumerate(paragraphs):
        for clause_index, clause in enumerate(_clauses(paragraph)):
            ordered.append((paragraph_index + 1, clause_index + 1, clause))

    rows = []
    for origin_pos, (origin_paragraph, origin_clause_index, origin_clause) in enumerate(ordered):
        for origin_match in _action_matches(origin_clause):
            marker = _is_prohibition_clause(origin_clause, origin_match)
            if not marker:
                continue
            origin_targets, _ = _target_signature(origin_clause, origin_match, origin_match[1])
            if not origin_targets:
                # Exact IDs / amounts may still bind an object.
                binding_self = binding_compatibility(origin_clause, origin_clause)
                if not binding_self.get("left_binding_keys"):
                    status = "PROHIBITION_TARGET_UNRESOLVED"
                else:
                    status = "PROHIBITION_WITH_STRONG_OBJECT_KEY"
            else:
                status = "PROHIBITION_REGISTERED"

            events = []
            for later_paragraph, later_clause_index, later_clause in ordered[origin_pos + 1:]:
                for later_match in _action_matches(later_clause):
                    if later_match[1] != origin_match[1]:
                        continue
                    event_status = _later_event_status(later_clause, later_match)
                    if not event_status:
                        continue
                    compatible, shared, binding, binding_strength = _same_target(
                        origin_clause, origin_match, later_clause, later_match
                    )
                    if not compatible:
                        continue
                    events.append({
                        "paragraph": later_paragraph,
                        "clause": later_clause_index,
                        "status": event_status,
                        "action_class": later_match[1],
                        "trigger": later_match[2],
                        "quote": later_clause[:220],
                        "shared_target_tokens": shared,
                        "object_binding": binding,
                        "binding_strength": binding_strength,
                        "coercion_note": COERCION_NOTE if event_status == "PROHIBITION_ACT_COERCED_CANDIDATE" else None,
                    })

            latest = events[-1] if events else None
            if latest:
                row_status = latest["status"]
            elif status == "PROHIBITION_TARGET_UNRESOLVED":
                row_status = status
            elif status == "PROHIBITION_WITH_STRONG_OBJECT_KEY":
                row_status = "PROHIBITION_WITHOUT_LATER_EVIDENCE"
            else:
                row_status = "PROHIBITION_WITHOUT_LATER_EVIDENCE"
            rows.append({
                "prohibition_paragraph": origin_paragraph,
                "prohibition_clause": origin_clause_index,
                "prohibition_trigger": marker.group(0),
                "action_class": origin_match[1],
                "action_trigger": origin_match[2],
                "prohibition_quote": origin_clause[:220],
                "target_tokens": sorted(origin_targets)[:8],
                "status": row_status,
                "later_evidence": events,
                "latest_evidence": latest,
                "scope": "same_scene_only",
                "actor_identity_resolved": False,
                "auto_confirm_violation": False,
                "auto_confirm_compliance": False,
                "auto_scene_status_change": False,
            })

    counts = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    return {
        "scope": "single_scene_only",
        "candidate_count": len(rows),
        "status_counts": counts,
        "prohibitions": rows,
        "policy": "explicit_prohibition_plus_later_same_action_and_same_target_candidate",
        "limitations": [
            "only_explicit_prohibition_markers_and_three_supported_action_classes_are_checked",
            "target_matching_uses_exact_keys_or_local_lexical_object_tokens_not_entity_resolution",
            "actor_identity_and_intent_are_not_resolved",
            "coercion_is_recorded_as_context_not_automatically_treated_as_compliance_or_exemption",
            "no_later_evidence_is_unverified_not_proof_of_compliance",
            "attempted_or_blocked_acts_are_separate_from_completed_violation_candidates",
            "same_scene_only_no_cross_scene_persistence",
            "never_changes_scene_status_automatically",
        ],
    }
