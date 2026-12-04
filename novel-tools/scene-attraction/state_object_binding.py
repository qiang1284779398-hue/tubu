# -*- coding: utf-8 -*-
"""Conservative exact-object binding keys for scene-local state evidence."""
import re

# Exact identifiers and quantified amounts are stronger than shared character,
# location, topic, or dimension words. They are deliberately not fuzzy-matched.
_PATTERNS = {
    "identifier": re.compile(r"(?<![A-Za-z0-9])[A-Z]{1,8}[-_][A-Z0-9]{2,}(?![A-Za-z0-9])|(?<![A-Za-z0-9])[A-Z]{1,5}\d{3,}(?![A-Za-z0-9])"),
    "amount": re.compile(r"(?<!\d)\d+(?:\.\d+)?\s*(?:万元|亿元|千元|元|美元|港元|英镑|欧元)(?![\u4e00-\u9fff])"),
    "quoted_object": re.compile(r"[《「『“]([^》」』”]{2,40})[》」』”]"),
}

def object_binding_keys(text):
    text = str(text or "")
    return {kind: sorted({m.group(0).strip().lower() for m in pattern.finditer(text)})
            for kind, pattern in _PATTERNS.items() if pattern.search(text)}

def binding_compatibility(left, right):
    """Return exact binding decision; no keys means lexical fallback is permitted."""
    a, b = object_binding_keys(left), object_binding_keys(right)
    shared, conflicts, missing = {}, [], []
    for kind, values in a.items():
        other = set(b.get(kind, []))
        overlap = sorted(set(values) & other)
        if overlap:
            shared[kind] = overlap
        elif other:
            conflicts.append(kind)
        else:
            missing.append(kind)
    compatible = not conflicts and not missing
    return {
        "compatible": compatible,
        "has_strong_binding": bool(a),
        "shared_binding_keys": shared,
        "conflicting_binding_types": conflicts,
        "missing_binding_types": missing,
        "left_binding_keys": a,
        "right_binding_keys": b,
        "policy": "exact_identifier_amount_or_quoted_object_only",
    }
