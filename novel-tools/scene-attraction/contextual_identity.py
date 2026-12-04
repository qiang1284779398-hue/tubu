# -*- coding: utf-8 -*-
"""Conservative entity/event relation candidates for SAE v1.21 (stdlib only)."""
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
    elif pronoun_only:
        relation, reason = "unresolved", "pronoun_without_unique_explicit_antecedent"
    else:
        relation, reason = "unresolved", "no_sufficient_shared_identity_evidence"

    return {
        "relation": relation, "decision_reason": reason,
        "shared_entity_tokens": shared_entities, "shared_identifiers": shared_ids,
        "shared_person_candidates": shared_people, "shared_event_types": shared_events,
        "shared_event_actions": shared_actions,
        "earlier_signature": ls, "later_signature": rs,
        "limitations": [
            "lexical_candidate_not_truth_or_causality_proof",
            "shared_place_or_topic_never_establishes_identity",
            "ambiguous_pronouns_remain_unresolved",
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
