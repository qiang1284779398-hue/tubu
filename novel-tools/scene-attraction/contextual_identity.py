# -*- coding: utf-8 -*-
"""Conservative entity/event relation candidates for SAE v1.24 (stdlib only)."""
import re

RELATIONS = ("same_entity", "same_event", "different_event", "unresolved")
_ID_PATTERNS = (
    re.compile(r"\b[A-Z]{1,5}-\d{1,8}\b"),
    re.compile(r"(?:编号|档案号|设备号|账号|记录号)\s*(?:为|是|[:：])\s*([A-Za-z0-9_-]{2,24})"),
)
_ALIAS_PATTERNS = (
    re.compile(r"([\u4e00-\u9fff]{2,4})[（(](?:又称|也叫|即|别名)[:：]?([\u4e00-\u9fff]{2,4})[）)]"),
    re.compile(r"([\u4e00-\u9fff]{2,4})(?:就是|也就是)([\u4e00-\u9fff]{2,4})"),
)
_PERSON_TITLES = ("师傅", "主任", "队长", "警官", "医生", "老师", "经理", "先生", "女士")
_PRONOUNS = ("他", "她", "它", "其", "对方", "那人", "此人")
_EVENT_PATTERNS = {
    "access": r"刷卡|进入|进门|开门|门禁|登录|闯入",
    "tampering": r"篡改|伪造|删改|删除|替换|涂改",
    "theft": r"偷走|盗走|失窃|被盗|拿走|窃取",
    "transfer": r"交接|转交|移交|交付|送达|签收",
    "meeting": r"会面|见面|碰面|约见|谈话",
    "communication": r"来电|通话|发信|邮件|短信|联系",
    "discovery": r"发现|查明|查到|揭露|证实|确认",
    "damage": r"损坏|烧毁|破坏|爆炸|断裂",
}
_EVENT_RE = {k: re.compile(v) for k, v in _EVENT_PATTERNS.items()}
_EVENT_ACTIONS = {
    "access": ("刷卡", "进入", "进门", "开门", "打开", "登录", "闯入"),
    "tampering": ("篡改", "伪造", "删改", "删除", "替换", "涂改"),
    "theft": ("偷走", "盗走", "失窃", "被盗", "拿走", "窃取"),
    "transfer": ("交接", "转交", "移交", "交付", "送达", "签收"),
    "meeting": ("会面", "见面", "碰面", "约见", "谈话"),
    "communication": ("来电", "通话", "发信", "邮件", "短信", "联系"),
    "discovery": ("发现", "查明", "查到", "揭露", "证实", "确认"),
    "damage": ("损坏", "烧毁", "破坏", "爆炸", "断裂"),
}
_LOCATION_WORDS = ("仓库", "医院", "车站", "办公室", "北岸", "南门", "大厅", "港区")


def _explicit_ids(text):
    found = set()
    for pattern in _ID_PATTERNS:
        for m in pattern.finditer(str(text or "")):
            found.add(m.group(1) if m.lastindex else m.group(0))
    return found


def _alias_groups(text):
    groups = []
    for pattern in _ALIAS_PATTERNS:
        for m in pattern.finditer(str(text or "")):
            groups.append(set(m.groups()))
    return groups


def _person_candidates(text):
    text = str(text or "")
    found = set()
    for title in _PERSON_TITLES:
        for m in re.finditer(r"([\u4e00-\u9fff]{1,3})" + re.escape(title), text):
            found.add(m.group(1))
    for group in _alias_groups(text):
        found.update(group)
    for m in re.finditer(r"[「『“]([\u4e00-\u9fff]{2,5})[」』”]", text):
        if m.group(1) not in {"记录", "档案", "设备", "系统", "现场", "来源"}:
            found.add(m.group(1))
    return found



_POV_SWITCH_PATTERNS = (
    re.compile(r"(?:视角转到|切换到|改用)[^，。；]{0,12}视角"),
    re.compile(r"镜头切到[^，。；]{0,12}"),
)


def audit_cross_paragraph_identity_stability(text):
    """Audit adjacent paragraph identity continuity without guessing coreference.

    Exact repeated names and explicit aliases are surfaced as lexical evidence.
    Pronouns across paragraph boundaries are never auto-resolved here.
    """
    raw = str(text or "")
    paragraphs = [part.strip() for part in re.split(r"\\n+", raw) if part.strip()]
    rows = []
    for index in range(1, len(paragraphs)):
        previous, current = paragraphs[index - 1], paragraphs[index]
        left = _person_mentions(previous)
        right = _person_mentions(current)
        left_names = {item["name"] for item in left}
        right_names = {item["name"] for item in right}
        combined = previous + "\\n" + current
        aliases = []
        for group in _alias_groups(combined):
            normalized = sorted({_normalize_person_name(value) for value in group})
            if len(normalized) == 2 and normalized[0] in left_names | right_names and normalized[1] in left_names | right_names:
                aliases.append(normalized)
        shared = sorted(left_names & right_names)
        current_pronouns = [p for p in _PRONOUNS if p in current]
        pov_switch = any(pattern.search(current) for pattern in _POV_SWITCH_PATTERNS)
        all_names = sorted(left_names | right_names)
        if pov_switch:
            status = "UNRESOLVED_POV_BOUNDARY"
        elif current_pronouns and len(all_names) > 1:
            status = "UNRESOLVED_COMPETING_CHARACTERS"
        elif current_pronouns and not all_names:
            status = "UNRESOLVED_NO_EXPLICIT_ANTECEDENT"
        elif current_pronouns:
            status = "UNRESOLVED_CROSS_PARAGRAPH_PRONOUN"
        elif aliases:
            status = "EXPLICIT_ALIAS_LINK_CANDIDATE"
        elif shared:
            status = "SAME_SURFACE_REAPPEARS"
        elif left_names and right_names:
            status = "UNRESOLVED_NAME_VARIANT"
        else:
            status = "NO_CROSS_PARAGRAPH_IDENTITY_EVIDENCE"
        rows.append({
            "paragraph_pair": [index, index + 1],
            "left_names": sorted(left_names),
            "right_names": sorted(right_names),
            "shared_names": shared,
            "explicit_alias_links": aliases,
            "pronouns": current_pronouns,
            "pov_switch": pov_switch,
            "status": status,
            "auto_merged": False,
        })
    return {
        "paragraph_count": len(paragraphs),
        "boundary_count": len(rows),
        "boundaries": rows,
        "policy": "cross_paragraph_pronouns_are_never_auto_resolved",
    }


def event_signature(text):
    text = str(text or "")
    return {
        "event_types": sorted(k for k, p in _EVENT_RE.items() if p.search(text)),
        "event_actions": sorted(a for actions in _EVENT_ACTIONS.values() for a in actions if a in text),
        "identifiers": sorted(_explicit_ids(text)),
        "person_candidates": sorted(_person_candidates(text)),
        "location_mentions": sorted(w for w in _LOCATION_WORDS if w in text),
        "pronouns": [p for p in _PRONOUNS if p in text],
    }



def _normalize_person_name(value):
    value = str(value or "")
    for prefix in ("转交给", "移交给", "交给", "递给", "又称", "也叫", "别名", "即", "由", "把", "将", "向", "对", "在", "与", "和"):
        if value.startswith(prefix):
            value = value[len(prefix):]
    for title in sorted(_PERSON_TITLES, key=len, reverse=True):
        if value.endswith(title) and len(value) > len(title):
            return value[:-len(title)]
    return value


def _person_mentions(text, offset=0):
    """Return conservative person-name spans; no statistical NER is assumed."""
    text = str(text or "")
    mentions = []
    for title in _PERSON_TITLES:
        for m in re.finditer(r"([\u4e00-\u9fff]{1,3})" + re.escape(title), text):
            mentions.append({"name": _normalize_person_name(m.group(1)), "start": offset + m.start(1),
                             "end": offset + m.end(1), "surface": m.group(0)})
    for pattern in _ALIAS_PATTERNS:
        for m in pattern.finditer(text):
            for group_index in (1, 2):
                start, end = m.span(group_index)
                mentions.append({"name": _normalize_person_name(m.group(group_index)), "start": offset + start,
                                 "end": offset + end, "surface": m.group(0)})
    # Keep only distinct spans, preserving the closest mention ordering.
    unique = {}
    for item in mentions:
        unique[(item["name"], item["start"], item["end"])] = item
    return sorted(unique.values(), key=lambda x: (x["end"], x["start"]))



def _explicit_transfer_roles(text):
    """Extract only overt transfer roles; never infer an actor from proximity."""
    text = str(text or "")
    title = "(?:" + "|".join(map(re.escape, _PERSON_TITLES)) + ")"
    name = r"[\u4e00-\u9fff]{1,3}" + title
    patterns = (
        re.compile(r"(?P<actor>" + name + r")把.{0,16}?(?:交给|递给|转交给|移交给)(?P<recipient>" + name + r")"),
        re.compile(r"(?P<actor>" + name + r")(?:将|把).{0,16}?(?:交给|递给|转交给|移交给)(?P<recipient>" + name + r")"),
    )
    roles = []
    for pattern in patterns:
        for match in pattern.finditer(text):
            actor = _normalize_person_name(match.group("actor"))
            recipient = _normalize_person_name(match.group("recipient"))
            if actor and recipient and actor != recipient:
                roles.append({
                    "event": match.group(0), "actor": actor,
                    "recipient": recipient, "start": match.start(),
                    "end": match.end(),
                })
    unique = {(r["actor"], r["recipient"], r["start"]): r for r in roles}
    return list(unique.values())


def _pronoun_role_cue(prefix):
    """Accept only a nearby, explicit role phrase in the pronoun's own clause.

    Earlier clauses may discuss the same event roles; they must not leak into
    the later pronoun decision. A bare mention of a role noun is insufficient.
    """
    clause = re.split(r"[。！？；\n]", str(prefix or ""))[-1]
    clause = clause[-48:]
    cues = (
        (r"(?:作为|以).{0,12}(?:接收者|收件人|受领方)(?:身份)?[，,、\s]*$", "recipient"),
        (r"(?:作为|以).{0,12}(?:交付者|递交者|发送方|转交者)(?:身份)?[，,、\s]*$", "actor"),
    )
    found = {role for pattern, role in cues if re.search(pattern, clause)}
    return next(iter(found)) if len(found) == 1 else None

def resolve_local_pronoun_antecedent(earlier_context, later_context,
                                     window_chars=160, max_distance=120):
    """Resolve a pronoun only when one explicit person identity is locally available.

    This is deliberately lexical: it does not infer gender, narrative viewpoint,
    or long-distance coreference. Multiple names remain unresolved.
    """
    earlier = str(earlier_context or "")
    later = str(later_context or "")
    pronoun_match = re.search("|".join(map(re.escape, sorted(_PRONOUNS, key=len, reverse=True))), later)
    if not pronoun_match:
        return {"status": "NO_PRONOUN", "pronoun": None, "candidates": [],
                "selected": None, "evidence_window": ""}
    pronoun = pronoun_match.group(0)
    prefix = later[:pronoun_match.start()]
    prior = earlier[-window_chars:]
    combined = prior + prefix
    prior_offset = max(0, len(earlier) - len(prior))
    mentions = _person_mentions(prior, prior_offset)
    mentions.extend(_person_mentions(prefix, len(earlier)))
    # Explicit alias declarations collapse their two names into one identity.
    parent = {}
    def root(value):
        parent.setdefault(value, value)
        while parent[value] != value:
            parent[value] = parent[parent[value]]
            value = parent[value]
        return value
    def union(a, b):
        ra, rb = root(a), root(b)
        if ra != rb:
            parent[rb] = ra
    for group in _alias_groups(combined):
        values = [_normalize_person_name(value) for value in group]
        if len(values) == 2:
            union(values[0], values[1])
    identities = {}
    for mention in mentions:
        key = root(mention["name"])
        identities.setdefault(key, []).append(mention)
    role_evidence = _explicit_transfer_roles(combined)
    role_cue = _pronoun_role_cue(prefix)
    last_mentions = sorted(mentions, key=lambda x: x["end"], reverse=True)
    all_prior_mentions = _person_mentions(earlier)
    nearest = last_mentions[0] if last_mentions else (all_prior_mentions[-1] if all_prior_mentions else None)
    distance = (len(earlier) + pronoun_match.start() - nearest["end"]) if nearest else None
    candidates = [{
        "identity": key,
        "names": sorted({m["name"] for m in values}),
        "last_mention": max(values, key=lambda x: x["end"])["surface"],
    } for key, values in identities.items()]
    candidates.sort(key=lambda x: x["identity"])
    # Role labels are usable only when the later clause explicitly names the
    # corresponding role. A transfer event alone cannot identify a pronoun.
    role_selected = None
    if role_evidence and role_cue:
        matching = {r[role_cue] for r in role_evidence}
        if len(matching) == 1:
            wanted = next(iter(matching))
            role_selected = next((c for c in candidates
                                  if wanted in c["names"] or wanted == c["identity"]), None)
    if distance is not None and distance > max_distance:
        status, selected = "UNRESOLVED_TOO_DISTANT", None
    elif role_selected is not None:
        status, selected = "RESOLVED_BY_EXPLICIT_EVENT_ROLE", role_selected
    elif role_evidence and len({r["actor"] for r in role_evidence} |
                               {r["recipient"] for r in role_evidence}) > 1:
        status, selected = "UNRESOLVED_ROLE_CONFLICT", None
    elif len(candidates) == 1 and role_evidence:
        status, selected = "UNRESOLVED_NO_ROLE_EVIDENCE", None
    elif len(candidates) == 1:
        status, selected = "RESOLVED_UNIQUE_LOCAL_ANTECEDENT", candidates[0]
    elif len(candidates) > 1:
        status, selected = "UNRESOLVED_MULTIPLE_ANTECEDENTS", None
    else:
        status, selected = "UNRESOLVED_NO_EXPLICIT_ANTECEDENT", None
    return {
        "status": status, "pronoun": pronoun, "candidates": candidates,
        "selected": selected, "nearest_mention": nearest,
        "distance_chars": distance,
        "evidence_window": combined[-window_chars:],
        "event_roles": role_evidence,
        "pronoun_role_cue": role_cue,
        "policy": "explicit_role_cue_required_when_transfer_roles_compete",
    }


def classify_context_relation(earlier_context, later_context):
    left, right = str(earlier_context or ""), str(later_context or "")
    ls, rs = event_signature(left), event_signature(right)
    shared_ids = sorted(set(ls["identifiers"]) & set(rs["identifiers"]))
    shared_people = sorted(set(ls["person_candidates"]) & set(rs["person_candidates"]))
    shared_entities = sorted((set(ls["identifiers"]) | set(ls["person_candidates"])) &
                             (set(rs["identifiers"]) | set(rs["person_candidates"])))
    shared_events = sorted(set(ls["event_types"]) & set(rs["event_types"]))
    shared_actions = sorted(set(ls["event_actions"]) & set(rs["event_actions"]))
    pronoun_only = bool(ls["pronouns"] or rs["pronouns"]) and not shared_entities
    pronoun_resolution = resolve_local_pronoun_antecedent(left, right)

    if shared_ids and shared_events and shared_actions:
        relation, reason = "same_event", "shared_identifier_event_type_and_action"
    elif shared_ids and (ls["event_types"] or rs["event_types"]):
        relation, reason = "different_event", "shared_identifier_but_event_types_differ"
    elif shared_people and ls["event_types"] and rs["event_types"] and not shared_events:
        relation, reason = "different_event", "shared_person_but_event_types_differ"
    elif shared_people and shared_events:
        relation, reason = "same_entity", "shared_explicit_person_and_event_type"
    elif shared_people:
        relation, reason = "same_entity", "shared_explicit_person_name"
    elif pronoun_resolution["status"] in (
            "RESOLVED_UNIQUE_LOCAL_ANTECEDENT",
            "RESOLVED_BY_EXPLICIT_EVENT_ROLE"):
        relation, reason = "same_entity", "pronoun_has_supported_local_antecedent"
    elif pronoun_only:
        relation, reason = "unresolved", "pronoun_without_unique_explicit_antecedent"
    else:
        relation, reason = "unresolved", "no_sufficient_shared_identity_evidence"

    return {
        "relation": relation, "decision_reason": reason,
        "shared_entity_tokens": shared_entities, "shared_identifiers": shared_ids,
        "shared_person_candidates": shared_people, "shared_event_types": shared_events,
        "shared_event_actions": shared_actions,
        "pronoun_resolution": pronoun_resolution,
        "earlier_signature": ls, "later_signature": rs,
        "limitations": [
            "lexical_candidate_not_truth_or_causality_proof",
            "shared_place_or_topic_never_establishes_identity",
            "ambiguous_pronouns_remain_unresolved",
            "event_roles_do_not_resolve_pronouns_without_explicit_role_cue",
        ],
    }


def evaluate_case(case):
    result = classify_context_relation(case["earlier_text"], case["later_text"])
    return {**result, "case_id": case["case_id"],
            "gold_relation": case["gold_relation"],
            "correct": result["relation"] == case["gold_relation"]}


def relation_metrics(rows):
    labels = list(RELATIONS)
    matrix = {g: {p: 0 for p in labels} for g in labels}
    for row in rows:
        matrix[row["gold_relation"]][row["relation"]] += 1
    per_label = {}
    for label in labels:
        tp = matrix[label][label]
        fp = sum(matrix[g][label] for g in labels if g != label)
        fn = sum(matrix[label][p] for p in labels if p != label)
        per_label[label] = {
            "support": sum(matrix[label].values()),
            "precision": round(tp / (tp + fp), 4) if tp + fp else 0.0,
            "recall": round(tp / (tp + fn), 4) if tp + fn else 0.0,
        }
    total = len(rows)
    correct = sum(matrix[x][x] for x in labels)
    return {"count": total, "accuracy": round(correct / total, 4) if total else 0.0,
            "confusion_matrix": matrix, "per_relation": per_label}
