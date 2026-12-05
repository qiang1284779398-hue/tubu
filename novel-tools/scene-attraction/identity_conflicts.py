# -*- coding: utf-8 -*-
"""Conservative stable-identity-attribute conflict candidates for SAE (stdlib only).

Only compares explicitly named, identical surface forms across adjacent paragraphs.
It deliberately ignores job titles, event roles, motives, and inferred aliases.
"""
import re

_TITLES = ("师傅", "主任", "队长", "警官", "医生", "老师", "经理", "先生", "女士")
_TITLE = "(?:" + "|".join(map(re.escape, _TITLES)) + ")"
_NAME = r"(?P<person>[\u4e00-\u9fff]{1,3}" + _TITLE + r")"
_FIELDS = {
    "government_id": r"(?:身份证号码|身份证号|证件号码)",
    "birth_date": r"(?:出生日期|出生年月日|生日)",
    "birthplace": r"(?:籍贯|出生地)",
    "blood_type": r"(?:血型)",
    "personnel_id": r"(?:员工编号|工号|档案编号)",
}
_VALUE = r"\s*(?:是|为|记作|登记为|[:：])\s*(?P<value>[^，。；\s]{1,32})"
_FIELD_PATTERNS = {
    key: re.compile(_NAME + r"(?:的)?" + pattern + _VALUE)
    for key, pattern in _FIELDS.items()
}


def _paragraph_facts(paragraph):
    facts = {}
    for field, pattern in _FIELD_PATTERNS.items():
        for match in pattern.finditer(str(paragraph or "")):
            person = match.group("person")
            value = match.group("value").strip("，。；：:、")
            if value:
                facts.setdefault(person, {}).setdefault(field, []).append({
                    "value": value, "quote": match.group(0)
                })
    return facts


def audit_identity_attribute_conflicts(text):
    """Compare fixed identity attributes for the same explicit name in adjacent paragraphs.

    No alias resolution or identity merging is attempted. A conflict is a review
    candidate, not proof of deception or a different person.
    """
    paragraphs = [part.strip() for part in re.split(r"\n+", str(text or "")) if part.strip()]
    rows = []
    for index in range(1, len(paragraphs)):
        left = _paragraph_facts(paragraphs[index - 1])
        right = _paragraph_facts(paragraphs[index])
        for person in sorted(set(left) & set(right)):
            comparisons = []
            for field in sorted(set(left[person]) & set(right[person])):
                left_values = sorted({x["value"] for x in left[person][field]})
                right_values = sorted({x["value"] for x in right[person][field]})
                if left_values == right_values:
                    status = "CONSISTENT_STABLE_ATTRIBUTE"
                else:
                    status = "IDENTITY_ATTRIBUTE_CONFLICT_CANDIDATE"
                comparisons.append({
                    "field": field, "left_values": left_values,
                    "right_values": right_values, "status": status,
                    "left_evidence": left[person][field],
                    "right_evidence": right[person][field],
                })
            if comparisons:
                rows.append({
                    "paragraph_pair": [index, index + 1],
                    "person_surface": person,
                    "comparisons": comparisons,
                    "conflict_fields": [x["field"] for x in comparisons
                                        if x["status"] == "IDENTITY_ATTRIBUTE_CONFLICT_CANDIDATE"],
                    "status": ("IDENTITY_ATTRIBUTE_CONFLICT_CANDIDATE"
                               if any(x["status"] == "IDENTITY_ATTRIBUTE_CONFLICT_CANDIDATE"
                                      for x in comparisons)
                               else "CONSISTENT_STABLE_ATTRIBUTE"),
                    "auto_identity_decision": False,
                    "auto_merge": False,
                })
    return {
        "paragraph_count": len(paragraphs),
        "comparison_count": len(rows),
        "conflict_count": sum(bool(x["conflict_fields"]) for x in rows),
        "comparisons": rows,
        "policy": "same_explicit_surface_and_adjacent_paragraphs_only_no_role_or_title_inference",
        "limitations": [
            "same_name_does_not_prove_same_real_person",
            "stable_attribute_conflict_is_a_review_candidate_not_identity_verdict",
            "job_titles_and_event_roles_are_not_identity_attributes",
            "aliases_and_long_distance_identity_links_are_not_inferred",
        ],
    }
