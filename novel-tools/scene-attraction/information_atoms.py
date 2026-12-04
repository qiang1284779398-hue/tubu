# -*- coding: utf-8 -*-
"""Conservative lexical information-atom candidates for SAE.

This module records source text fragments around explicit relation cues.
It does not resolve entities or understand propositions.
"""
import re

RELATIONS = [
    ("source", re.compile(r"(?:来自|源于|出自)(?P<value>[^，。；！？]{2,28})")),
    ("actor", re.compile(r"由(?P<value>[^，。；！？]{2,16}?)(?:实施|操作|伪造|更换|修改|签发|刷卡)")),
    ("instrument", re.compile(r"(?:使用|持有|拿着)(?P<value>[^，。；！？]{2,24})")),
    ("identity", re.compile(r"(?:对应|属于|登记为|记作)(?P<value>[^，。；！？]{2,24})")),
    ("location", re.compile(r"(?:位于|发生在|存放在)(?P<value>[^，。；！？]{2,24})")),
    ("cause", re.compile(r"(?:因为|由于|导致|造成)(?P<value>[^，。；！？]{2,24})")),
    ("identifier", re.compile(r"(?:编号为|编号是|编号)(?P<value>[A-Za-z0-9一二三四五六七八九十-]{2,16})")),
]


def _anchors(text):
    words = re.findall(r"[A-Za-z0-9]{2,}|[\u4e00-\u9fff]{2,4}", text)
    stop = {"调查员", "调查组", "调查人员", "警方", "审计组", "记录", "已经", "发现", "证实", "查明"}
    return {w for w in words if w not in stop}


def _shared_spans(left, right):
    # Independent exact spans, longest first; deliberately lexical only.
    candidates = []
    for n in range(min(len(left), len(right)), 1, -1):
        for i in range(len(left) - n + 1):
            part = left[i:i+n]
            j = right.find(part)
            if j >= 0 and not re.fullmatch(r"[\u4e00-\u9fff]{1,2}", part):
                candidates.append((n, i, j, part))
    selected = []
    for item in candidates:
        n, i, j, part = item
        if any(not (i+n <= x[1] or i >= x[1]+x[0]) or
               not (j+n <= x[2] or j >= x[2]+x[0]) for x in selected):
            continue
        selected.append(item)
    return [x[3] for x in selected]


def information_fact_atoms(quote):
    atoms = []
    for clause in re.split(r"[。！？；\n]+", quote):
        clause = clause.strip(" ，,：:")
        if len(clause) < 6:
            continue
        for relation, pattern in RELATIONS:
            for match in pattern.finditer(clause):
                value = match.group("value").strip(" ，,：:")
                subject = clause[:match.start()].strip(" ，,：:")
                subject = re.sub(
                    r"^(?:调查员|警方|审计组|调查组|调查人员|记者)?"
                    r"(?:查明|发现|得知|获悉|证实|确认|查到|指出)?", "", subject
                )[-18:].strip()
                if len(subject) < 2 or len(value) < 2:
                    continue
                atoms.append({
                    "subject_span": subject,
                    "relation": relation,
                    "value_span": value[:32],
                    "subject_anchors": sorted(_anchors(subject)),
                    "value_anchors": sorted(_anchors(value)),
                    "quote": clause[:180],
                })
    unique, seen = [], set()
    for atom in atoms:
        key = (atom["subject_span"], atom["relation"], atom["value_span"])
        if key not in seen:
            seen.add(key)
            unique.append(atom)
    return unique[:12]


def information_atom_delta_candidates(chapter_scenes, min_gap=2, max_gap=5, min_chars=260):
    found = []
    for i, left in enumerate(chapter_scenes):
        if left.get("characters", 0) < min_chars:
            continue
        left_entries = [e for e in left.get("state_delta_fingerprint", {}).get("entries", [])
                        if e.get("dimension") == "information"]
        left_atoms = [a for e in left_entries for a in information_fact_atoms(e.get("quote", ""))]
        for j in range(i + min_gap, min(len(chapter_scenes), i + max_gap + 1)):
            right = chapter_scenes[j]
            if right.get("characters", 0) < min_chars:
                continue
            right_entries = [e for e in right.get("state_delta_fingerprint", {}).get("entries", [])
                             if e.get("dimension") == "information"]
            right_atoms = [a for e in right_entries for a in information_fact_atoms(e.get("quote", ""))]
            best = None
            for a in left_atoms:
                for b in right_atoms:
                    if a["relation"] != b["relation"]:
                        continue
                    shared = _shared_spans(a["subject_span"], b["subject_span"])
                    if not shared or _shared_spans(a["value_span"], b["value_span"]):
                        continue
                    added = sorted(set(b["value_anchors"]) - set(a["value_anchors"]))
                    if not added:
                        continue
                    score = (len(shared), len(added), len(a["subject_span"]))
                    if best is None or score > best[0]:
                        best = (score, a, b, shared, added)
            if best:
                _, a, b, shared, added = best
                found.append({
                    "left": left["scene_id"], "right": right["scene_id"],
                    "intervening_scenes": j-i-1,
                    "subject_overlap": shared[:6], "relation": a["relation"],
                    "earlier_value": a["value_span"], "later_value": b["value_span"],
                    "new_value_anchors": added[:8], "status": "REVIEW",
                    "flag": "POSSIBLE_INFORMATION_ATOM_DELTA",
                    "interpretation": "lexical_subject_relation_value_delta_candidate_not_semantic_fact",
                    "evidence": {"left_atom": a["quote"], "right_atom": b["quote"]},
                })
    return found



def _coverage_units(value):
    """Return conservative comparison units: English words or Chinese bigrams."""
    units = set()
    for token in re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]+", value.lower()):
        if re.fullmatch(r"[A-Za-z0-9]+", token):
            if len(token) >= 2:
                units.add(token)
        else:
            units.update(token[i:i+2] for i in range(len(token)-1))
    return units


def _value_coverage(prior_value, later_value):
    prior = _coverage_units(prior_value)
    later = _coverage_units(later_value)
    if not later:
        return 0.0
    return len(prior & later) / len(later)


def information_atom_coverage(chapter_scenes, min_chars=260,
                              covered_threshold=0.72, new_threshold=0.25):
    """Estimate how much of each later explicit information atom is lexically covered.

    Only earlier scenes in this chapter are considered. The ratio is overlap
    of simple text units in the later value, not a semantic novelty score.
    """
    history = []
    results = []
    for scene in chapter_scenes:
        if scene.get("characters", 0) < min_chars:
            continue
        entries = [e for e in scene.get("state_delta_fingerprint", {}).get("entries", [])
                   if e.get("dimension") == "information"]
        current_atoms = [a for e in entries
                         for a in information_fact_atoms(e.get("quote", ""))]
        for atom in current_atoms:
            matches = []
            for prior_scene_id, prior_atom in history:
                if atom["relation"] != prior_atom["relation"]:
                    continue
                shared_subject = _shared_spans(atom["subject_span"], prior_atom["subject_span"])
                if not shared_subject:
                    continue
                ratio = _value_coverage(prior_atom["value_span"], atom["value_span"])
                matches.append((ratio, prior_scene_id, prior_atom, shared_subject))
            if not matches:
                status, best_ratio, prior_ids, prior_values, shared = "NEW", 0.0, [], [], []
                new_units = sorted(_anchors(atom["value_span"]))
            else:
                matches.sort(key=lambda x: (x[0], len(x[3])), reverse=True)
                best_ratio, _, best_atom, shared = matches[0]
                prior_ids = list(dict.fromkeys(x[1] for x in matches))
                prior_values = list(dict.fromkeys(x[2]["value_span"] for x in matches))
                if best_ratio >= covered_threshold:
                    status = "COVERED"
                elif best_ratio <= new_threshold:
                    status = "NEW"
                else:
                    status = "PARTIAL"
                new_units = sorted(_anchors(atom["value_span"]) - _anchors(best_atom["value_span"]))
            value_type, value_type_basis = information_value_type(
                atom, [prior_atom for _, prior_atom in history]
            )
            results.append({
                "scene_id": scene["scene_id"],
                "information_value_type": value_type,
                "value_type_basis": value_type_basis,
                "subject": atom["subject_span"],
                "relation": atom["relation"],
                "value": atom["value_span"],
                "coverage_ratio": round(best_ratio, 3),
                "coverage_status": status,
                "prior_scene_ids": prior_ids[:8],
                "prior_values": prior_values[:5],
                "shared_subject": shared[:5],
                "new_value_anchors": new_units[:8],
                "evidence": atom["quote"],
                "interpretation": "lexical_overlap_estimate_not_semantic_novelty",
            })
        history.extend((scene["scene_id"], atom) for atom in current_atoms)
    return results


SCOPE_EXPANSION_CUES = (
    "全区", "全市", "全省", "全国", "全公司", "全集团", "整个集团",
    "整个部门", "跨区域", "跨省", "多个城市", "所有分部", "整个行业",
    "全行业", "全国范围", "全球范围", "整个组织"
)


def information_value_type(atom, prior_atoms):
    """Classify an explicit information atom; this is a lexical candidate, not a value score."""
    text = atom.get("quote", "") + " " + atom.get("value_span", "")
    if any(cue in text for cue in SCOPE_EXPANSION_CUES):
        return "scope_expansion_candidate", "explicit_scope_expansion_cue"
    relation = atom.get("relation")
    if relation == "cause":
        return "new_cause_candidate", "explicit_cause_relation"
    if relation in ("actor", "identity"):
        return "new_identity_candidate", "explicit_actor_or_identity_relation"
    subject_seen = any(
        _shared_spans(atom.get("subject_span", ""), prior.get("subject_span", ""))
        for prior in prior_atoms
    )
    if not subject_seen:
        return "new_object_candidate", "no_lexical_subject_match_in_prior_atoms"
    if relation in ("source", "instrument", "location", "identifier"):
        return "new_attribute_candidate", "explicit_attribute_relation"
    return "new_relation_candidate", "explicit_relation_on_lexically_seen_subject"


REINTERPRETATION_CUES = re.compile(
    r"(?:原来|其实|实际上|真正(?:的|是)|并非.{0,18}而是|不是.{0,18}而是|"
    r"此前.{0,12}(?:误以为|以为)|一直以为|直到.{0,16}才知道|所谓.{0,12}其实)"
)


def information_reinterpretation_candidates(chapter_scenes, min_gap=1, max_gap=8,
                                             min_chars=260):
    """Find explicit later reframing cues tied lexically to an earlier information atom."""
    found = []
    prior_atoms = []
    for index, scene in enumerate(chapter_scenes):
        entries = [e for e in scene.get("state_delta_fingerprint", {}).get("entries", [])
                   if e.get("dimension") == "information"]
        current_atoms = ([a for e in entries for a in information_fact_atoms(e.get("quote", ""))]
                         if scene.get("characters", 0) >= min_chars else [])
        for atom in current_atoms:
            cue = REINTERPRETATION_CUES.search(atom["quote"])
            if not cue:
                continue
            matches = []
            for prior_index, prior_scene_id, prior_atom in prior_atoms:
                gap = index - prior_index
                if gap < min_gap or gap > max_gap or atom["relation"] != prior_atom["relation"]:
                    continue
                shared = _shared_spans(atom["subject_span"], prior_atom["subject_span"])
                if shared:
                    matches.append((len(shared), prior_scene_id, prior_atom, shared, gap))
            if matches:
                matches.sort(key=lambda x: (x[0], len(x[3])), reverse=True)
                _, prior_id, prior_atom, shared, gap = matches[0]
                found.append({
                    "left": prior_id, "right": scene["scene_id"],
                    "intervening_scenes": max(0, gap - 1),
                    "relation": atom["relation"], "subject_overlap": shared[:6],
                    "status": "REVIEW", "flag": "POSSIBLE_INFORMATION_REINTERPRETATION",
                    "interpretation": "explicit_reframing_cue_and_lexical_subject_match_not_reader_model",
                    "reframing_cue": cue.group(0),
                    "earlier_value": prior_atom["value_span"], "later_value": atom["value_span"],
                    "evidence": {"earlier_scene_quote": prior_atom["quote"],
                                 "later_scene_quote": atom["quote"]}
                })
        prior_atoms.extend((index, scene["scene_id"], atom) for atom in current_atoms)
    return found
