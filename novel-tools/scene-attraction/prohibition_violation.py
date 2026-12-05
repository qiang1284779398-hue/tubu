# -*- coding: utf-8 -*-
"""Scene-local prohibition / forbidden-act evidence ledger (stdlib only).

A detected prohibition is a textual restriction, not proof of a binding promise.
Later matching actions are reported as candidates only. Missing evidence never
proves compliance, and actor identity / motive are not inferred.
"""
import re
from datetime import date, timedelta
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
    "自己",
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


EXCEPTION_PREFIX_RE = re.compile(
    r"除非(?P<condition>[^，,；。！？]{2,96}?)(?:，|,|；|否则|不然|要不然)"
)
EXCEPTION_SUFFIX_RE = re.compile(
    r"(?:，|,|；)\s*除非(?P<condition>[^，,；。！？]{2,96})$"
)
CONDITION_ADV_SUFFIX_RE = re.compile(
    r"(?:此前|事先|已经|早已|曾经|先前|先|主动|再次|确实|真的|仍然|继续|提前|那么|就)+$"
)
CONDITION_NEGATION_RE = re.compile(r"(?:并未|没有|没|未曾|不曾|从未|未能|尚未).{0,10}$")
CONDITION_ACTOR_STOP = {"如果", "假如", "倘若", "除非", "只有", "否则", "那么", "而且", "因为", "所以"}
CONDITION_CONNECTOR_RE = re.compile(r"并且|而且|或者|且|或")
TEMPORAL_SCOPE_RE = re.compile(
    r"(?:大后天|后天|明天|今天|今日|昨天|前天)(?:之前|前|当天|以内)?|"
    r"(?:\d{1,3}|[零〇一二两三四五六七八九十百]{1,4})天(?:后|内)(?:之前|前|当天|以内)?|"
    r"今晚|明早|本周|这周|下周|本月|月底|"
    r"周[一二三四五六日天](?:前|之前|当天|以内)?|"
    r"\d{4}[-年]\d{1,2}[-月]\d{1,2}日?(?:前|之前|当天|以内)?|"
    r"\d{1,2}月\d{1,2}[日号](?:前|之前|当天|以内)?|"
    r"\d{1,2}号(?:前|之前|当天|以内)?"
)


ABSOLUTE_DATE_RE = re.compile(
    r"(?P<year>\d{4})[-年](?P<month>\d{1,2})[-月](?P<day>\d{1,2})日?"
)
RELATIVE_SCOPE_RE = re.compile(
    r"(?P<base>大后天|后天|明天|今天|今日|昨天|前天|(?:\d{1,3}|[零〇一二两三四五六七八九十百]{1,4})天后|(?:\d{1,3}|[零〇一二两三四五六七八九十百]{1,4})天内)"
    r"(?P<modifier>之前|前|当天|以内)?"
)
RELATIVE_EVENT_DATE_RE = re.compile(
    r"(?P<base>大后天|后天|明天|今天|今日|昨天|前天|(?:\d{1,3}|[零〇一二两三四五六七八九十百]{1,4})天后)(?!前|之|当|以)"
)
CALENDAR_ANCHOR_PREFIX_RE = re.compile(
    r"(?:今天|今日|当前日期|日期|当前时间|时间|现在)\s*(?:是|为|[:：])?\s*$"
)
CALENDAR_ANCHOR_SUFFIX_RE = re.compile(r"^\s*(?:是|为)?\s*(?:今天|今日)")


def _absolute_date_mentions(text):
    found = []
    for match in ABSOLUTE_DATE_RE.finditer(str(text or "")):
        try:
            value = date(int(match.group("year")), int(match.group("month")), int(match.group("day")))
        except ValueError:
            continue
        found.append((value, match.start(), match.end()))
    return found


CALENDAR_CORRECTION_RE = re.compile(
    r"(?:更正|纠正|修正|改为|改成|应为|实际(?:是|为|应为)|不对|准确地说|"
    r"更准确地说|说错了|记错了|日期错了|时间错了)"
)


def _is_calendar_correction(text, date_start):
    """Only an explicit, nearby correction marker may supersede prior anchors."""
    prefix = str(text or "")[max(0, date_start - 48):date_start]
    matches = list(CALENDAR_CORRECTION_RE.finditer(prefix))
    if not matches:
        return False
    tail = prefix[matches[-1].end():]
    return len(tail) <= 24 and not re.search(r"[。！？；]", tail)


def _calendar_anchor_claims(text):
    """Find valid and invalid explicit calendar-date anchor claims."""
    value = str(text or "")
    found = []
    for match in ABSOLUTE_DATE_RE.finditer(value):
        prefix = value[max(0, match.start() - 20):match.start()]
        suffix = value[match.end():match.end() + 12]
        correction = _is_calendar_correction(value, match.start())
        if not (
            CALENDAR_ANCHOR_PREFIX_RE.search(prefix)
            or CALENDAR_ANCHOR_SUFFIX_RE.match(suffix)
            or correction
        ):
            continue
        try:
            calendar_date = date(
                int(match.group("year")),
                int(match.group("month")),
                int(match.group("day")),
            )
            invalid_reason = None
        except ValueError:
            calendar_date = None
            invalid_reason = "invalid_calendar_date"
        found.append({
            "date": calendar_date,
            "invalid_reason": invalid_reason,
            "position": match.start(),
            "end": match.end(),
            "correction": correction,
            "quote": value[:160],
        })
    return found


def _without_calendar_anchor_dates(text):
    """Blank explicit anchor dates without shifting action character offsets."""
    value = str(text or "")
    chars = list(value)
    for claim in _calendar_anchor_claims(value):
        for index in range(claim["position"], claim["end"]):
            chars[index] = " "
    return "".join(chars)

def _calendar_anchor_mentions(text):
    """Compatibility helper returning only valid explicitly labelled dates."""
    return [
        (item["date"], item["position"], item["end"])
        for item in _calendar_anchor_claims(text)
        if item["date"] is not None
    ]


def _calendar_anchor_before(ordered, before_index):
    """Resolve prior same-scene date anchors, honoring explicit corrections only."""
    active = []
    history = []
    corrections = []
    for paragraph, clause_index, clause in ordered[:before_index]:
        for claim in _calendar_anchor_claims(clause):
            item = {
                "date": claim["date"],
                "date_iso": claim["date"].isoformat() if claim["date"] else None,
                "invalid_reason": claim["invalid_reason"],
                "paragraph": paragraph,
                "clause": clause_index,
                "position": claim["position"],
                "quote": claim["quote"],
                "correction": claim["correction"],
            }
            history.append(item)
            if claim["correction"]:
                corrections.append({
                    "paragraph": paragraph,
                    "clause": clause_index,
                    "superseded": [
                        {
                            "date_iso": old["date_iso"],
                            "paragraph": old["paragraph"],
                            "clause": old["clause"],
                            "quote": old["quote"],
                        }
                        for old in active
                    ],
                    "replacement_date": item["date_iso"],
                    "replacement_invalid": item["date_iso"] is None,
                    "quote": item["quote"],
                })
                active = [item]
            else:
                active.append(item)

    if not active:
        return {
            "status": "MISSING",
            "reason": "no_prior_explicit_scene_calendar_anchor",
            "anchor_history": history,
        }

    invalid = [item for item in active if item["date"] is None]
    if invalid:
        return {
            "status": "INVALID",
            "reason": "invalid_prior_explicit_calendar_anchor",
            "invalid_anchor_claims": [
                {
                    "paragraph": item["paragraph"],
                    "clause": item["clause"],
                    "quote": item["quote"],
                }
                for item in invalid
            ],
            "anchor_history": history,
            "correction_history": corrections,
        }

    distinct_dates = {item["date"] for item in active}
    if len(distinct_dates) != 1:
        return {
            "status": "CONFLICT",
            "reason": "multiple_distinct_prior_calendar_anchors_without_explicit_correction",
            "dates": sorted(value.isoformat() for value in distinct_dates),
            "anchor_history": history,
            "correction_history": corrections,
        }

    latest = active[-1]
    return {
        "status": "RESOLVED",
        "date": latest["date"],
        "date_iso": latest["date_iso"],
        "source_paragraph": latest["paragraph"],
        "source_clause": latest["clause"],
        "source_position": latest["position"],
        "source_quote": latest["quote"],
        "correction_applied": bool(corrections),
        "anchor_history": history,
        "correction_history": corrections,
    }
def _calendar_anchor_at_event(ordered, event_order_index, event_position):
    """Resolve anchors before an event, including earlier text in its own clause."""
    prefix = list(ordered[:event_order_index])
    if 0 <= event_order_index < len(ordered):
        paragraph, clause_index, clause = ordered[event_order_index]
        prefix.append((paragraph, clause_index, clause[:max(0, int(event_position))]))
    return _calendar_anchor_before(prefix, len(prefix))


def _parse_day_count(value):
    if value.isdigit():
        return int(value)
    digits = {
        "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3,
        "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
    }
    total = 0
    current = 0
    for char in value:
        if char == "十":
            total += (current or 1) * 10
            current = 0
        elif char == "百":
            total += (current or 1) * 100
            current = 0
        elif char in digits:
            current = digits[char]
        else:
            return None
    return total + current


def _relative_offset(base):
    offsets = {
        "今天": 0, "今日": 0,
        "明天": 1, "后天": 2, "大后天": 3,
        "昨天": -1, "前天": -2,
    }
    if base in offsets:
        return offsets[base]
    if base.endswith("天后") or base.endswith("天内"):
        return _parse_day_count(base[:-2])
    return None


def _relative_event_dates(text, calendar_anchor):
    value = str(text or "")
    anchor_claims = _calendar_anchor_claims(value)
    matches = []
    for match in RELATIVE_EVENT_DATE_RE.finditer(value):
        base = match.group("base")
        if base in {"今天", "今日"}:
            for claim in anchor_claims:
                between = value[match.end():claim["position"]]
                if (
                    claim["position"] > match.end()
                    and claim["position"] - match.end() <= 8
                    and re.fullmatch(r"\s*(?:是|为|[:：])\s*", between)
                ):
                    break
            else:
                matches.append(match)
            continue
        matches.append(match)
    if not matches:
        return [], None
    if not calendar_anchor or calendar_anchor.get("status") != "RESOLVED":
        reason = (
            calendar_anchor.get("reason")
            if calendar_anchor else "no_prior_explicit_scene_calendar_anchor"
        )
        return [], reason or "relative_event_date_requires_resolved_calendar_anchor"
    dates = []
    for match in matches:
        offset = _relative_offset(match.group("base"))
        if offset is None:
            return [], "unsupported_relative_event_date"
        dates.append(calendar_anchor["date"] + timedelta(days=offset))
    if len(set(dates)) != 1:
        return [], "multiple_relative_event_dates_in_evidence"
    return dates, None


def _relative_scope_deadline(scope_text, calendar_anchor):
    match = RELATIVE_SCOPE_RE.fullmatch(scope_text or "")
    if not match:
        return None, None, "unsupported_relative_scope"
    base = match.group("base")
    modifier = match.group("modifier") or ""
    offset = _relative_offset(base)
    if offset is None:
        return None, None, "unsupported_relative_scope"
    deadline = calendar_anchor["date"] + timedelta(days=offset)
    if base.endswith("天内"):
        if modifier:
            return None, None, "ambiguous_relative_range_modifier"
        return deadline, "BETWEEN_ANCHOR_AND_DEADLINE", None
    if modifier in {"前", "之前"}:
        operator = "BEFORE"
    elif modifier == "以内":
        operator = "ON_OR_BEFORE"
    else:
        operator = "ON"
    return deadline, operator, None


def _event_dates_for_scope(evidence_clause, calendar_anchor):
    anchor_spans = {
        (claim["position"], claim["end"])
        for claim in _calendar_anchor_claims(evidence_clause)
    }
    absolute = [
        item for item in _absolute_date_mentions(evidence_clause)
        if (item[1], item[2]) not in anchor_spans
    ]
    relative, relative_error = _relative_event_dates(evidence_clause, calendar_anchor)
    if relative_error:
        if not absolute:
            return [], relative_error
        return [], "mixed_or_unanchored_event_date_references"
    dates = [item[0] for item in absolute] + relative
    if not dates:
        return [], "evidence_has_no_resolvable_event_date"
    if len(set(dates)) != 1:
        return [], "multiple_distinct_event_dates_in_evidence"
    return [dates[0]], None


def _validate_temporal_scope(condition_text, evidence_clause, calendar_anchor=None):
    scope_match = TEMPORAL_SCOPE_RE.search(condition_text or "")
    if not scope_match:
        return "NO_TEMPORAL_SCOPE", None
    scope_text = scope_match.group(0)
    date_match = ABSOLUTE_DATE_RE.search(scope_text)

    if date_match:
        try:
            deadline = date(
                int(date_match.group("year")),
                int(date_match.group("month")),
                int(date_match.group("day")),
            )
        except ValueError:
            return "TEMPORAL_SCOPE_UNRESOLVED", {
                "scope_text": scope_text,
                "reason": "invalid_calendar_date",
            }
        event_dates, event_error = _event_dates_for_scope(evidence_clause, calendar_anchor)
        if event_error:
            return "TEMPORAL_SCOPE_UNRESOLVED", {
                "scope_text": scope_text,
                "deadline": deadline.isoformat(),
                "reason": event_error,
            }
        if "当天" in scope_text:
            operator = "ON"
        elif "以内" in scope_text:
            operator = "ON_OR_BEFORE"
        else:
            operator = "BEFORE"
    else:
        if not calendar_anchor or calendar_anchor.get("status") != "RESOLVED":
            reason = (
                calendar_anchor.get("reason")
                if calendar_anchor else "no_prior_explicit_scene_calendar_anchor"
            )
            if calendar_anchor and calendar_anchor.get("status") == "CONFLICT":
                reason = "multiple_distinct_prior_calendar_anchors"
            return "TEMPORAL_SCOPE_UNRESOLVED", {
                "scope_text": scope_text,
                "reason": reason or "relative_time_requires_scene_calendar_anchor",
                "calendar_anchor_status": calendar_anchor.get("status") if calendar_anchor else "MISSING",
                "calendar_anchor_dates": calendar_anchor.get("dates", []) if calendar_anchor else [],
            }
        deadline, operator, scope_error = _relative_scope_deadline(scope_text, calendar_anchor)
        if scope_error:
            return "TEMPORAL_SCOPE_UNRESOLVED", {
                "scope_text": scope_text,
                "calendar_anchor": calendar_anchor.get("date_iso"),
                "reason": scope_error,
            }
        event_dates, event_error = _event_dates_for_scope(evidence_clause, calendar_anchor)
        if event_error:
            return "TEMPORAL_SCOPE_UNRESOLVED", {
                "scope_text": scope_text,
                "deadline": deadline.isoformat(),
                "calendar_anchor": calendar_anchor.get("date_iso"),
                "reason": event_error,
            }

    event_date = event_dates[0]
    if operator == "ON":
        valid = event_date == deadline
    elif operator == "ON_OR_BEFORE":
        valid = event_date <= deadline
    elif operator == "BETWEEN_ANCHOR_AND_DEADLINE":
        valid = calendar_anchor["date"] <= event_date <= deadline
    else:
        valid = event_date < deadline
    detail = {
        "scope_text": scope_text,
        "deadline": deadline.isoformat(),
        "operator": operator,
        "evidence_dates": [event_date.isoformat()],
        "validation": "calendar_date_comparison",
    }
    if calendar_anchor and calendar_anchor.get("status") == "RESOLVED":
        detail["calendar_anchor"] = calendar_anchor.get("date_iso")
        detail["calendar_anchor_source"] = {
            "paragraph": calendar_anchor.get("source_paragraph"),
            "clause": calendar_anchor.get("source_clause"),
            "position": calendar_anchor.get("source_position"),
            "quote": calendar_anchor.get("source_quote"),
        }
        detail["calendar_anchor_correction_applied"] = bool(
            calendar_anchor.get("correction_applied")
        )
        detail["calendar_anchor_correction_history"] = calendar_anchor.get(
            "correction_history", []
        )
    return (
        "TEMPORAL_SCOPE_VALID" if valid else "TEMPORAL_SCOPE_OUTSIDE",
        detail,
    )


def _extract_condition_atom(condition_text, condition_index):
    """Parse one flat condition atom; unsupported syntax remains unresolved."""
    matches = _action_matches(condition_text)
    temporal_anchors = sorted(set(TEMPORAL_SCOPE_RE.findall(condition_text)))
    if len(matches) != 1:
        return {
            "condition_index": condition_index,
            "text": condition_text,
            "action_class": None,
            "action_trigger": None,
            "actor_anchor": None,
            "target_tokens": [],
            "binding_keys": {},
            "temporal_scope_anchors": temporal_anchors,
            "parse_status": "CONDITION_UNRESOLVED",
        }

    condition_action = matches[0]
    prefix = condition_text[:condition_action[0]]
    prefix = re.sub(r"^(?:如果|假如|倘若|若是|除非|只有|即使|一旦)", "", prefix)
    prefix = TEMPORAL_SCOPE_RE.sub("", prefix)
    prefix = re.sub(r"(?:在|于|于此)$", "", prefix).strip()
    prefix = CONDITION_ADV_SUFFIX_RE.sub("", prefix).strip()
    prefix = re.sub(r"(?:在|于|于此)$", "", prefix).strip()

    actor = None
    explicit = re.findall(
        r"(?:对方|双方|甲方|乙方|他|她|他们|她们|我方|你方|本人|"
        r"[A-Za-z][A-Za-z0-9_-]{2,}|[\u4e00-\u9fff]{2,6})",
        prefix,
    )
    for candidate in reversed(explicit):
        if candidate not in CONDITION_ACTOR_STOP and candidate not in OBJECT_STOP:
            actor = candidate
            break
    if not actor and prefix in {"我", "你", "他", "她"}:
        actor = prefix

    binding_text = TEMPORAL_SCOPE_RE.sub("", condition_text)
    target_tokens, _ = _target_signature(
        binding_text, condition_action, condition_action[1]
    )
    binding_keys = binding_compatibility(binding_text, binding_text).get(
        "left_binding_keys", {}
    )
    return {
        "condition_index": condition_index,
        "text": condition_text,
        "binding_text": binding_text,
        "action_class": condition_action[1],
        "action_trigger": condition_action[2],
        "actor_anchor": actor,
        "target_tokens": sorted(target_tokens)[:8],
        "binding_keys": binding_keys,
        "temporal_scope_anchors": temporal_anchors,
        "parse_status": "PARSED" if actor else "CONDITION_UNRESOLVED",
    }


def _extract_exception_condition(clause):
    """Extract one unless-condition; flat homogeneous AND/OR only."""
    match = EXCEPTION_PREFIX_RE.search(clause)
    placement = "prefix"
    if not match:
        match = EXCEPTION_SUFFIX_RE.search(clause)
        placement = "suffix"
    if not match:
        return None

    condition_text = match.group("condition").strip()
    if not condition_text or len(condition_text) > 96:
        return {
            "kind": "exception",
            "text": condition_text[:120],
            "placement": placement,
            "operator": "UNRESOLVED",
            "condition_count": 0,
            "conditions": [],
            "action_class": None,
            "action_trigger": None,
            "actor_anchor": None,
            "parse_status": "CONDITION_UNRESOLVED",
        }

    connectors = CONDITION_CONNECTOR_RE.findall(condition_text)
    operator_kinds = {
        "OR" if connector in {"或者", "或"} else "AND"
        for connector in connectors
    }
    parts = CONDITION_CONNECTOR_RE.split(condition_text)
    segments = [
        part.strip() for part in parts
        if part.strip() and part not in {"并且", "而且", "或者", "且", "或"}
    ]
    if len(operator_kinds) > 1:
        operator = "MIXED_UNSUPPORTED"
    else:
        operator = next(iter(operator_kinds)) if operator_kinds else "SINGLE"

    conditions = [
        _extract_condition_atom(segment, index)
        for index, segment in enumerate(segments)
    ]
    parsed = bool(conditions) and all(
        item["parse_status"] == "PARSED" for item in conditions
    )
    if operator == "MIXED_UNSUPPORTED":
        parsed = False

    first = conditions[0] if len(conditions) == 1 else {}
    return {
        "kind": "exception",
        "text": condition_text,
        "placement": placement,
        "operator": operator,
        "condition_count": len(conditions),
        "conditions": conditions,
        "action_class": first.get("action_class"),
        "action_trigger": first.get("action_trigger"),
        "actor_anchor": first.get("actor_anchor"),
        "parse_status": "PARSED" if parsed else "CONDITION_UNRESOLVED",
    }


def _is_prohibition_clause(clause, action_match):
    start = action_match[0]
    for marker in PROHIBITION_RE.finditer(clause):
        # A rule marker must precede the prohibited action. This prevents the
        # action inside "除非对方先泄密" from being mistaken for the forbidden act.
        if marker.end() > start or start - marker.end() > 24:
            continue
        prefix = clause[max(0, marker.start() - 48):marker.start()]
        guard_prefix = prefix
        exception_marker = re.search(r"(?:否则|不然|要不然)", prefix)
        if exception_marker:
            # The condition before "otherwise" is not a hypothetical framing
            # of the prohibition itself; it defines when the exception applies.
            guard_prefix = prefix[exception_marker.end():]
        if REPORTED_RE.search(guard_prefix) or HYPOTHETICAL_RE.search(guard_prefix):
            continue
        if NEGATED_LEAD_RE.search(prefix):
            continue
        if clause[marker.end():].startswith("不"):
            continue
        return marker
    return None


def _condition_temporal_audit(condition, clause, calendar_anchor=None, ordered=None, event_order_index=None):
    """Expose date checks, including unresolved/outside results, without changing logic."""
    if not condition or condition.get("parse_status") != "PARSED":
        return None
    if not TEMPORAL_SCOPE_RE.search(condition.get("text", "")):
        return None
    actor = condition.get("actor_anchor")
    if not actor or REPORTED_RE.search(clause) or HYPOTHETICAL_RE.search(clause):
        return None
    actor_positions = [
        match.start() for match in re.finditer(re.escape(actor), clause)
    ]
    if not actor_positions:
        return None
    source_keys = condition.get("binding_keys") or {}
    required_tokens = set(condition.get("target_tokens") or [])
    for match in _action_matches(clause):
        if match[1] != condition.get("action_class"):
            continue
        preceding_actors = [position for position in actor_positions if position < match[0]]
        if not preceding_actors:
            continue
        actor_position = preceding_actors[-1]
        if match[0] - (actor_position + len(actor)) > 28:
            continue
        binding_clause = _without_calendar_anchor_dates(clause)
        if source_keys:
            binding = binding_compatibility(
                condition.get("binding_text", condition.get("text", "")), binding_clause
            )
            if not binding.get("compatible", False):
                continue
            observed_keys = binding.get("right_binding_keys", {})
            if any(
                set(values) != set(observed_keys.get(kind, []))
                for kind, values in source_keys.items()
            ):
                continue
        elif required_tokens:
            observed_tokens, _ = _target_signature(binding_clause, match, match[1])
            if not (required_tokens & set(observed_tokens)):
                continue
        event_calendar_anchor = (
            _calendar_anchor_at_event(ordered, event_order_index, match[0])
            if ordered is not None and event_order_index is not None
            else calendar_anchor
        )
        temporal_status, temporal_detail = _validate_temporal_scope(
            condition.get("text", ""), clause, event_calendar_anchor
        )
        if temporal_status == "NO_TEMPORAL_SCOPE":
            return None
        return {
            "temporal_status": temporal_status,
            "scope_text": (temporal_detail or {}).get("scope_text"),
            "reason": (temporal_detail or {}).get("reason"),
            "actor_anchor": actor,
            "action_class": match[1],
            "trigger": match[2],
            "position": match[0],
            "temporal_scope_detail": temporal_detail,
            "calendar_anchor_status": (
                event_calendar_anchor.get("status") if event_calendar_anchor else "MISSING"
            ),
            "calendar_anchor_date": (
                event_calendar_anchor.get("date_iso")
                if event_calendar_anchor and event_calendar_anchor.get("status") == "RESOLVED"
                else None
            ),
            "calendar_anchor_dates": (
                event_calendar_anchor.get("dates", []) if event_calendar_anchor else []
            ),
            "calendar_anchor_reason": (
                event_calendar_anchor.get("reason") if event_calendar_anchor else
                "no_prior_explicit_scene_calendar_anchor"
            ),
            "quote": clause[:220],
        }
    return None


def _condition_evidence(condition, clause, calendar_anchor=None, ordered=None, event_order_index=None):
    """Return same-actor, same-action, same-explicit-scope truth evidence."""
    if not condition or condition.get("parse_status") != "PARSED":
        return None
    actor = condition.get("actor_anchor")
    if not actor:
        return None
    if REPORTED_RE.search(clause) or HYPOTHETICAL_RE.search(clause):
        return None

    actor_positions = [
        match.start() for match in re.finditer(re.escape(actor), clause)
    ]
    if not actor_positions:
        return None

    source_keys = condition.get("binding_keys") or {}
    required_tokens = set(condition.get("target_tokens") or [])
    required_times = condition.get("temporal_scope_anchors") or []

    for match in _action_matches(clause):
        if match[1] != condition.get("action_class"):
            continue
        preceding_actors = [position for position in actor_positions if position < match[0]]
        if not preceding_actors:
            continue
        actor_position = preceding_actors[-1]
        if match[0] - (actor_position + len(actor)) > 28:
            continue
        event_calendar_anchor = (
            _calendar_anchor_at_event(ordered, event_order_index, match[0])
            if ordered is not None and event_order_index is not None
            else calendar_anchor
        )
        temporal_status, temporal_detail = _validate_temporal_scope(
            condition.get("text", ""), clause, event_calendar_anchor
        )
        if temporal_status in {"TEMPORAL_SCOPE_UNRESOLVED", "TEMPORAL_SCOPE_OUTSIDE"}:
            continue

        binding_clause = _without_calendar_anchor_dates(clause)
        if source_keys:
            binding = binding_compatibility(condition.get("binding_text", condition.get("text", "")), binding_clause)
            if not binding.get("compatible", False):
                continue
            observed_keys = binding.get("right_binding_keys", {})
            if any(
                set(values) != set(observed_keys.get(kind, []))
                for kind, values in source_keys.items()
            ):
                continue
        elif required_tokens:
            observed_tokens, _ = _target_signature(binding_clause, match, match[1])
            if not (required_tokens & set(observed_tokens)):
                continue

        prefix = clause[max(0, match[0] - 14):match[0]]
        if CONDITION_NEGATION_RE.search(prefix):
            status = "EXCEPTION_CONDITION_NOT_MET_CANDIDATE"
        else:
            status = "EXCEPTION_CONDITION_MET_CANDIDATE"
        return {
            "status": status,
            "condition_index": condition.get("condition_index"),
            "condition_text": condition.get("text"),
            "actor_anchor": actor,
            "action_class": condition.get("action_class"),
            "trigger": match[2],
            "target_tokens": sorted(required_tokens),
            "binding_keys": source_keys,
            "temporal_scope_anchors": required_times,
            "temporal_scope_validation": temporal_status,
            "temporal_scope_detail": temporal_detail,
            "calendar_anchor": (
                event_calendar_anchor.get("date_iso")
                if event_calendar_anchor and event_calendar_anchor.get("status") == "RESOLVED"
                else None
            ),
            "quote": clause[:220],
            "position": match[0],
        }
    return None


def _exception_state_at(exception_condition, timeline, event_position=None, before_only=True):
    """Resolve flat AND/OR logic from the latest per-atom evidence at a boundary."""
    if not exception_condition or exception_condition.get("parse_status") != "PARSED":
        return "CONDITION_UNRESOLVED", []
    atoms = exception_condition.get("conditions") or []
    if not atoms:
        return "CONDITION_UNRESOLVED", []

    latest_by_index = {}
    for item in timeline:
        position = (item["paragraph"], item["clause"], item["position"])
        if before_only and event_position is not None and position >= event_position:
            continue
        latest_by_index[item["condition_index"]] = item

    details = [
        latest_by_index[index]
        for index in range(len(atoms))
        if index in latest_by_index
    ]
    statuses = [
        latest_by_index[index]["status"] if index in latest_by_index else None
        for index in range(len(atoms))
    ]
    operator = exception_condition.get("operator")
    met = "EXCEPTION_CONDITION_MET_CANDIDATE"
    not_met = "EXCEPTION_CONDITION_NOT_MET_CANDIDATE"

    if operator == "AND":
        if any(status == not_met for status in statuses):
            state = not_met
        elif all(status == met for status in statuses):
            state = met
        else:
            state = "CONDITION_UNRESOLVED"
    elif operator == "OR":
        if any(status == met for status in statuses):
            state = met
        elif all(status == not_met for status in statuses):
            state = not_met
        else:
            state = "CONDITION_UNRESOLVED"
    elif operator == "SINGLE" and len(statuses) == 1:
        state = statuses[0] or "CONDITION_UNRESOLVED"
    else:
        state = "CONDITION_UNRESOLVED"
    return state, details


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


def _calendar_anchor_timeline(ordered):
    """Return chronological date-anchor declarations and the state after each one."""
    timeline = []
    for order_index, (paragraph, clause_index, clause) in enumerate(ordered):
        for claim in _calendar_anchor_claims(clause):
            prefix = ordered[:order_index] + [
                (paragraph, clause_index, clause[:claim["end"]])
            ]
            snapshot = _calendar_anchor_before(prefix, len(prefix))
            correction_history = snapshot.get("correction_history", [])
            timeline.append({
                "event_order": len(timeline) + 1,
                "paragraph": paragraph,
                "clause": clause_index,
                "position": claim["position"],
                "declared_date": (
                    claim["date"].isoformat() if claim["date"] else None
                ),
                "declaration_validity": (
                    "VALID" if claim["date"] is not None else "INVALID"
                ),
                "is_correction": bool(claim["correction"]),
                "state_after_declaration": snapshot.get("status"),
                "effective_date": snapshot.get("date_iso"),
                "conflicting_dates": snapshot.get("dates", []),
                "reason": snapshot.get("reason"),
                "correction_record": (
                    correction_history[-1]
                    if claim["correction"] and correction_history
                    else None
                ),
                "quote": clause[:220],
            })
    return timeline


def audit_scene_prohibitions(paragraphs):
    """Return same-scene prohibition, multi-condition exception, and act candidates."""
    paragraphs = [str(value) for value in paragraphs]
    ordered = []
    for paragraph_index, paragraph in enumerate(paragraphs):
        for clause_index, clause in enumerate(_clauses(paragraph)):
            ordered.append((paragraph_index + 1, clause_index + 1, clause))

    rows = []
    calendar_timeline = _calendar_anchor_timeline(ordered)
    for origin_pos, (origin_paragraph, origin_clause_index, origin_clause) in enumerate(ordered):
        origin_matches = _action_matches(origin_clause)
        for origin_match in origin_matches:
            marker = _is_prohibition_clause(origin_clause, origin_match)
            if not marker:
                continue
            exception_condition = _extract_exception_condition(origin_clause)
            origin_targets, _ = _target_signature(origin_clause, origin_match, origin_match[1])
            if not origin_targets:
                binding_self = binding_compatibility(origin_clause, origin_clause)
                if not binding_self.get("left_binding_keys"):
                    target_status = "PROHIBITION_TARGET_UNRESOLVED"
                else:
                    target_status = "PROHIBITION_WITH_STRONG_OBJECT_KEY"
            else:
                target_status = "PROHIBITION_REGISTERED"

            condition_timeline = []
            temporal_checks = []
            if exception_condition:
                conditions = exception_condition.get("conditions") or []
                for later_order_index, (later_paragraph, later_clause_index, later_clause) in enumerate(
                    ordered[origin_pos + 1:], start=origin_pos + 1
                ):
                    calendar_anchor = _calendar_anchor_before(ordered, later_order_index)
                    for condition_index, condition_atom in enumerate(conditions):
                        temporal_audit = _condition_temporal_audit(
                            condition_atom, later_clause, calendar_anchor,
                            ordered=ordered, event_order_index=later_order_index
                        )
                        if temporal_audit:
                            temporal_checks.append({
                                "paragraph": later_paragraph,
                                "clause": later_clause_index,
                                "condition_index": condition_index,
                                **temporal_audit,
                            })
                        condition_event = _condition_evidence(
                            condition_atom, later_clause, calendar_anchor,
                            ordered=ordered, event_order_index=later_order_index
                        )
                        if condition_event:
                            condition_timeline.append({
                                "paragraph": later_paragraph,
                                "clause": later_clause_index,
                                "condition_index": condition_index,
                                **condition_event,
                            })

            action_events = []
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

                    event_position = (later_paragraph, later_clause_index, later_match[0])
                    condition_state, before_details = _exception_state_at(
                        exception_condition, condition_timeline, event_position, before_only=True
                    )
                    after_state, after_details = _exception_state_at(
                        exception_condition, condition_timeline, before_only=False
                    )
                    if exception_condition:
                        if condition_state == "EXCEPTION_CONDITION_MET_CANDIDATE":
                            final_event_status = "EXCEPTION_APPLIES_CANDIDATE"
                        elif condition_state == "EXCEPTION_CONDITION_NOT_MET_CANDIDATE":
                            final_event_status = event_status
                        elif event_status == "PROHIBITION_VIOLATION_EVENT_CANDIDATE":
                            final_event_status = "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE"
                        else:
                            final_event_status = event_status
                    else:
                        final_event_status = event_status

                    before_evidence = before_details[0] if len(before_details) == 1 else before_details
                    action_events.append({
                        "paragraph": later_paragraph,
                        "clause": later_clause_index,
                        "status": final_event_status,
                        "underlying_action_status": event_status,
                        "action_class": later_match[1],
                        "trigger": later_match[2],
                        "quote": later_clause[:220],
                        "shared_target_tokens": shared,
                        "object_binding": binding,
                        "binding_strength": binding_strength,
                        "exception_condition_state_before_act": condition_state,
                        "exception_condition_state_after_scene_evidence": after_state,
                        "exception_condition_evidence_before_act": before_evidence,
                        "exception_condition_evidence_by_atom_before_act": before_details,
                        "exception_condition_met_only_after_act": (
                            condition_state != "EXCEPTION_CONDITION_MET_CANDIDATE"
                            and after_state == "EXCEPTION_CONDITION_MET_CANDIDATE"
                        ),
                        "exception_condition_evidence_after_act": [
                            item for item in after_details
                            if (item["paragraph"], item["clause"], item["position"]) > event_position
                        ],
                        "coercion_note": COERCION_NOTE if event_status == "PROHIBITION_ACT_COERCED_CANDIDATE" else None,
                    })

            latest = action_events[-1] if action_events else None
            if latest:
                row_status = latest["status"]
            elif target_status == "PROHIBITION_TARGET_UNRESOLVED":
                row_status = target_status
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
                "exception_condition": exception_condition,
                "exception_condition_timeline": condition_timeline,
                "temporal_checks": temporal_checks,
                "status": row_status,
                "later_evidence": action_events,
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
    anchor_status_counts = {}
    for item in calendar_timeline:
        status = item["state_after_declaration"]
        anchor_status_counts[status] = anchor_status_counts.get(status, 0) + 1
    temporal_status_counts = {}
    for row in rows:
        for item in row.get("temporal_checks", []):
            status = item["temporal_status"]
            temporal_status_counts[status] = temporal_status_counts.get(status, 0) + 1
    return {
        "scope": "single_scene_only",
        "candidate_count": len(rows),
        "status_counts": counts,
        "calendar_anchor_timeline": calendar_timeline,
        "calendar_anchor_status_counts": anchor_status_counts,
        "temporal_check_status_counts": temporal_status_counts,
        "prohibitions": rows,
        "policy": "explicit_prohibition_plus_same_scene_target_actor_and_ordered_flat_AND_OR_exception_evidence",
        "limitations": [
            "only_explicit_prohibition_markers_and_three_supported_action_classes_are_checked",
            "only_unless_otherwise_exception_patterns_are_parsed; other condition grammar remains unresolved",
            "flat homogeneous AND/OR conditions only; mixed operators, nested logic, and ambiguous grouping remain unresolved",
            "each condition atom requires a local same-surface actor/action link; no alias or pronoun resolution",
            "an explicitly named condition object must match the same exact identifier/amount/quoted-object keys in evidence",
            "explicit object anchors must match; absolute dates are compared on the calendar, while relative day scopes require one prior same-scene explicit calendar anchor",
            "weekday and month-end expressions remain unresolved; conflicting anchors stay unresolved unless a nearby explicit correction supersedes them, and invalid anchors block stale-date fallback",
            "a date anchor in the same clause is visible only to events after the full date expression; later character positions cannot resolve earlier events",
            "date-anchor declarations and failed temporal checks are exposed in the report; evidence positions are scene-local paragraph/clause/character offsets, and a same-clause anchor applies only when its complete date text precedes the event",
            "condition scope is not broadened to another actor, object, or time window; unparsed scope stays unresolved",
            "target matching uses exact keys or local lexical object tokens, not entity resolution",
            "actor identity and intent are not resolved",
            "condition met after act does not retroactively exempt the earlier act",
            "no later evidence is unverified, not proof of compliance",
            "attempted or blocked acts are separate from completed violation candidates",
            "same-scene only; no cross-scene persistence",
            "never changes scene status automatically",
        ],
    }
