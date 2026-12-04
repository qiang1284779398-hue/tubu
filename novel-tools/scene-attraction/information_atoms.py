# -*- coding: utf-8 -*-
"""Conservative lexical information-atom candidates for SAE.

This module records source text fragments around explicit relation cues.
It does not resolve entities or understand propositions.
"""
import re

# Optional POS hints; exact source spans remain the authority.
try:
    import os
    if os.environ.get("SAE_DISABLE_OPTIONAL") == "1":
        raise ImportError("optional NLP disabled")
    import jieba.posseg as _jieba_posseg
except ImportError:
    _jieba_posseg = None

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


_REINTERPRETATION_SUPPORT_STOP = {
    "其实", "原来", "实际上", "真正", "并非", "不是", "而是", "此前", "一直",
    "档案", "记录", "资料", "信息", "事情", "问题", "原因", "结果", "调查",
    "警方", "调查员", "调查组", "审计组", "记者", "人员", "本人", "对方",
    "这里", "那里", "现场", "地点", "地方", "房间", "大厅", "仓库", "办公室",
    "街道", "道路", "门口", "楼上", "楼下", "公司", "集团", "部门",
}
_REINTERPRETATION_GENERIC_VALUE_TERMS = (
    "档案", "记录", "资料", "信息", "文件", "报告", "证据", "材料",
    "人员", "地点", "现场", "问题", "事情", "系统", "部门", "公司",
)
_REINTERPRETATION_ENGLISH_STOP = {
    "record", "records", "file", "files", "document", "documents",
    "information", "evidence", "report", "reports", "person", "people",
    "place", "location", "company", "department", "system", "thing",
    "something", "someone", "anyone", "unknown",
}


def _reinterpretation_support_anchors(value, subject=""):
    """Extract phrase-level anchors; do not manufacture evidence from every n-gram."""
    value = str(value or "").strip()
    subject = str(subject or "").strip()
    anchors = {
        token for token in re.findall(r"[A-Za-z0-9]{5,}", value.lower())
        if token not in _REINTERPRETATION_ENGLISH_STOP
    }
    # Split only at explicit separators. A complete distinctive Chinese phrase
    # is one anchor; overlapping fragments are deliberately not counted as extras.
    chunks = re.split(r"[，,。；;：:、|/]+|(?:并且|以及|同时|另外|而且)", value)
    place_suffix = r"(?:街|路|巷|区|市|省|县|镇|村|仓库|大厅|房间|办公室|车站|医院|学校)$"
    for chunk in chunks:
        part = chunk.strip(" \t\r\n“”‘’\"'（）()【】[] ")
        if len(part) < 3 or not re.fullmatch(r"[\u4e00-\u9fff]+", part):
            continue
        if part in _REINTERPRETATION_SUPPORT_STOP or part in subject:
            continue
        if any(term in part for term in _REINTERPRETATION_GENERIC_VALUE_TERMS):
            continue
        if re.search(r"(?:先生|女士|小姐|主任|经理|警官|队长|医生|律师|某)$", part):
            continue
        if re.search(place_suffix, part):
            continue
        if len(part) >= 5:
            anchors.add(part)
    return sorted(anchors, key=lambda x: (-len(x), x))


_REINTERPRETATION_DIRECTION_CUES = re.compile(
    r"不对劲|不合常理|反常|可疑|说不通|不可能|异常|疑点|不一致|对不上|"
    r"不符合|有问题|破绽|无法解释|与.{0,12}不符|记录不一致|时间对不上|"
    r"刻意隐瞒|被篡改|伪造|缺失|被删除|被替换|不该出现|不应该存在|"
    r"矛盾|漏洞|并非.{0,18}而是|不是.{0,18}而是"
)


def _reinterpretation_directional_cues_near_anchor(body, anchor, max_same_paragraph_distance=180):
    """Find suspicious/contradictory language in the anchor paragraph or its neighbor."""
    paragraphs = [p.strip() for p in re.split(r"(?:\r?\n\s*)+", str(body or "")) if p.strip()]
    if len(paragraphs) <= 1 and len(body or "") > 240:
        # Flattened source text: sentence windows preserve local proximity.
        paragraphs = [p.strip() for p in re.split(r"(?<=[。！？!?])", str(body or "")) if p.strip()]
    found = []
    for index, paragraph in enumerate(paragraphs):
        anchor_at = paragraph.find(anchor)
        if anchor_at < 0:
            continue
        anchor_end = anchor_at + len(anchor)
        for cue_index in range(max(0, index - 1), min(len(paragraphs), index + 2)):
            cue_paragraph = paragraphs[cue_index]
            for match in _REINTERPRETATION_DIRECTION_CUES.finditer(cue_paragraph):
                if cue_index == index:
                    distance = max(0, max(anchor_at - match.end(), match.start() - anchor_end))
                    if distance > max_same_paragraph_distance:
                        continue
                else:
                    distance = None
                found.append({
                    "cue": match.group(0),
                    "paragraph_index": cue_index,
                    "anchor_paragraph_index": index,
                    "proximity": "same_paragraph" if cue_index == index else "adjacent_paragraph",
                    "quote": cue_paragraph[max(0, match.start() - 42):min(len(cue_paragraph), match.end() + 42)],
                    "distance_chars": distance,
                })
    unique, seen = [], set()
    for item in found:
        key = (item["paragraph_index"], item["cue"], item["quote"])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique[:12]


def information_reinterpretation_support(chapter_scenes, candidates):
    """Attach earlier-anchor and local directional-cue evidence to reinterpretation candidates."""
    scene_positions = {scene.get("scene_id"): i for i, scene in enumerate(chapter_scenes)}
    enriched = []
    for original in candidates:
        item = dict(original)
        right_pos = scene_positions.get(item.get("right"))
        if right_pos is None:
            item.update({
                "retroactive_support_status": "INSUFFICIENT_EVIDENCE",
                "directional_support_status": "INSUFFICIENT_EVIDENCE",
                "supporting_scene_ids": [],
                "supporting_anchor_spans": [],
                "supporting_quotes": [],
                "directional_cue_spans": [],
                "directional_supporting_quotes": [],
                "support_check_basis": "reveal_scene_not_found_in_chapter_input",
                "directional_check_basis": "reveal_scene_not_found_in_chapter_input",
            })
            enriched.append(item)
            continue
        anchors = _reinterpretation_support_anchors(
            item.get("later_value", ""), item.get("subject_overlap", [""])[0]
            if item.get("subject_overlap") else ""
        )
        if _jieba_posseg is not None:
            # POS-tagged proper-noun candidates supplement phrase anchors; they do not verify identity.
            for token in _jieba_posseg.cut(str(item.get("later_value", ""))):
                word, flag = token.word.strip(), token.flag
                if flag in {"nr", "ns", "nt", "nz"} and len(word) >= 3:
                    if word not in _REINTERPRETATION_SUPPORT_STOP and not any(
                        term in word for term in _REINTERPRETATION_GENERIC_VALUE_TERMS
                    ) and word not in anchors:
                        anchors.append(word)
            anchors = sorted(anchors, key=lambda x: (-len(x), x))
        hits = []
        # Search only scenes before the reveal scene, never later scenes or other chapters.
        for scene in chapter_scenes[:right_pos]:
            body = scene.get("_body_for_compare", scene.get("excerpt", ""))
            if not body:
                continue
            for anchor in [value for value in anchors if value in body]:
                quote_at = body.find(anchor)
                quote = body[max(0, quote_at - 42):min(len(body), quote_at + len(anchor) + 42)]
                hits.append({
                    "scene_id": scene.get("scene_id", ""),
                    "anchor": anchor,
                    "quote": quote,
                    "directional_cues": _reinterpretation_directional_cues_near_anchor(body, anchor),
                })
        selected = []
        for hit in sorted(hits, key=lambda x: (-len(x["anchor"]), x["scene_id"])):
            if any(hit["anchor"] in old["anchor"] or old["anchor"] in hit["anchor"] for old in selected):
                continue
            selected.append(hit)
        strong = [hit for hit in selected if len(hit["anchor"]) >= 5]
        if strong or len(selected) >= 2:
            support_status = "EARLY_ANCHOR_FOUND"
        elif not anchors:
            support_status = "INSUFFICIENT_EVIDENCE"
        else:
            support_status = "NO_EARLY_ANCHOR_DETECTED"
        directional_hits = [cue for hit in selected for cue in hit.get("directional_cues", [])]
        if not anchors:
            directional_status = "INSUFFICIENT_EVIDENCE"
        elif not selected:
            directional_status = "NO_ANCHOR_OR_DIRECTION"
        elif directional_hits:
            directional_status = "DIRECTIONAL_CUE_FOUND"
        else:
            directional_status = "ANCHOR_ONLY_NO_DIRECTION"
        item.update({
            "retroactive_support_status": support_status,
            "directional_support_status": directional_status,
            "supporting_scene_ids": list(dict.fromkeys(hit["scene_id"] for hit in selected))[:8],
            "supporting_anchor_spans": [hit["anchor"] for hit in selected[:8]],
            "supporting_quotes": [
                {"scene_id": hit["scene_id"], "anchor": hit["anchor"], "quote": hit["quote"]}
                for hit in selected[:8]
            ],
            "directional_cue_spans": list(dict.fromkeys(cue["cue"] for cue in directional_hits))[:8],
            "directional_supporting_quotes": [
                {
                    "scene_id": hit["scene_id"], "anchor": hit["anchor"], "cue": cue["cue"],
                    "proximity": cue["proximity"], "paragraph_index": cue["paragraph_index"],
                    "quote": cue["quote"],
                }
                for hit in selected for cue in hit.get("directional_cues", [])
            ][:8],
            "support_anchor_extractor": (
                "phrase_anchors_plus_jieba_posseg_proper_noun_candidates"
                if _jieba_posseg is not None else "phrase_anchors_stdlib"
            ),
            "support_check_basis": "literal_substring_match_in_same_chapter_before_reveal;one_anchor_length_ge_5_or_two_independent_anchors",
            "directional_check_basis": "cue_in_anchor_paragraph_or_adjacent_paragraph;same_paragraph_distance_le_180_chars",
            "support_check_limitation": "no_anchor_detected_is_not_proof_of_invalid_twist;lexical_match_does_not_prove_causal_or_semantic_support",
            "directional_check_limitation": "cue_proximity_is_only_a_review_signal_not_semantic_or_causal_validation",
        })
        enriched.append(item)
    return enriched


def information_semantic_reinterpretation_candidates(chapter_scenes, min_gap=1,
                                                      max_gap=8, min_chars=260):
    """Find cross-wording earlier clue candidates from local semantic/concept matches.

    Later evidence must contain an explicit reinterpretation cue. Earlier evidence
    is searched only in preceding scenes of this chapter. Results are REVIEW only.
    """
    from semantic_support import (semantic_pair_match_many, split_evidence_sentences,\n                                  contextual_relation_support)

    found = []
    for right_index, reveal in enumerate(chapter_scenes):
        reveal_body = reveal.get("_body_for_compare", reveal.get("excerpt", ""))
        if reveal.get("characters", len(reveal_body)) < min_chars:
            continue
        entries = [
            entry for entry in reveal.get("state_delta_fingerprint", {}).get("entries", [])
            if entry.get("dimension") == "information"
        ]
        for entry in entries:
            later_quote = str(entry.get("quote", "")).strip()
            cue = REINTERPRETATION_CUES.search(later_quote)
            if not cue:
                continue
            matches = []
            start = max(0, right_index - max_gap)
            end = right_index - min_gap
            earlier_evidence = []
            for left_index in range(start, end + 1):
                earlier = chapter_scenes[left_index]
                earlier_body = earlier.get("_body_for_compare", earlier.get("excerpt", ""))
                for sentence in split_evidence_sentences(earlier_body):
                    earlier_evidence.append((earlier, sentence))
            evidence_rows = semantic_pair_match_many(
                [sentence for _, sentence in earlier_evidence], later_quote
            )
            for (earlier, sentence), evidence in zip(earlier_evidence, evidence_rows):
                if not evidence.get("matched"):
                    continue
                context_support = contextual_relation_support(
                    earlier.get("_body_for_compare", earlier.get("excerpt", "")),
                    reveal_body,
                    sentence,
                    later_quote,
                )
                if not context_support.get("matched"):
                    continue
                matches.append({
                    "scene_id": earlier.get("scene_id", ""),
                    "quote": sentence,
                    "similarity": evidence.get("similarity"),
                    "backend": evidence.get("backend"),
                    "shared_concepts": evidence.get("shared_concepts", []),
                    "match_basis": evidence.get("match_basis"),
                    "threshold": evidence.get("threshold"),
                    "context_relation": context_support,
                })
            if not matches:
                continue
            matches.sort(
                key=lambda item: (
                    bool(item.get("shared_concepts")),
                    item.get("similarity") if item.get("similarity") is not None else -1,
                    len(item.get("quote", "")),
                ),
                reverse=True,
            )
            best = matches[0]
            if any(
                item["left"] == best["scene_id"] and item["right"] == reveal["scene_id"]
                and item["evidence"]["later_scene_quote"] == later_quote
                for item in found
            ):
                continue
            best_index = next(
                (i for i, scene in enumerate(chapter_scenes)
                 if scene.get("scene_id") == best["scene_id"]), right_index
            )
            found.append({
                "left": best["scene_id"],
                "right": reveal["scene_id"],
                "intervening_scenes": right_index - best_index - 1,
                "relation": "cross_expression_semantic_candidate",
                "subject_overlap": [],
                "status": "REVIEW",
                "flag": "POSSIBLE_SEMANTIC_INFORMATION_REINTERPRETATION",
                "interpretation": "cross_expression_similarity_plus_shared_referent_candidate_not_fact_or_causal_proof",
                "reframing_cue": cue.group(0),
                "earlier_value": best["quote"],
                "later_value": later_quote,
                "semantic_support_status": "SEMANTIC_CANDIDATE_FOUND",
                "semantic_support_matches": matches[:5],
                "semantic_support_backend": best["backend"],
                "semantic_support_basis": best["match_basis"],\n                "contextual_relation_support": best.get("context_relation", {}),
                "evidence": {
                    "earlier_scene_quote": best["quote"],
                    "later_scene_quote": later_quote,
                },
            })
    return found
