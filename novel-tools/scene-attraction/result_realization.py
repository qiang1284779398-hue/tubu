# -*- coding: utf-8 -*-
"""Scene-local resource outcome realization audit (stdlib only).

Separates a textual acquisition/permission claim from later observable use.
All outputs are review candidates; no claim is automatically accepted/rejected.
"""
import re
from state_object_binding import binding_compatibility

CLAIM_RE = re.compile(
    r"(?:拿到|获得|取得|领到|收到|到账|开通|获准|授权|解锁|"
    r"权限(?:已经|已)?(?:开通|生效)|合同(?:已经|已)?生效|"
    r"成功取得|正式获得)"
)
OPERATION_RE = re.compile(
    r"(?:使用|启用|调用|执行|刷卡|插入(?:钥匙|卡)|输入密码|登录|"
    r"进入|打开|启动|读取|调取|下载|提交|付款|支付|转账|签署|"
    r"交付|发放|领取|操作)"
)
SUCCESS_RE = re.compile(
    r"(?:成功(?:进入|打开|登录|调用|执行|读取|下载|提交|支付|付款|转账|签署)|"
    r"验证通过|权限验证通过|门开了|顺利进入|已经进入|成功启动|"
    r"读取到|下载完成|提交成功|支付成功|付款成功|转账成功|签署完成|"
    r"执行成功|调用成功|操作成功|正常使用)"
)
BLOCKED_RE = re.compile(
    r"(?:权限不足|无权访问|拒绝访问|门禁拒绝|刷卡失败|登录失败|"
    r"调用失败|执行失败|读取失败|下载失败|提交失败|支付失败|付款失败|"
    r"转账失败|签署失败|无法进入|不能进入|打不开|无法打开|无法使用|"
    r"不能使用|未获授权|授权失败|验证失败|仍被拦截|操作被拒绝)"
)
UNASSERTED_RE = re.compile(
    r"(?:如果|假如|倘若|可能|或许|打算|准备|计划|考虑|提议|建议|"
    r"希望|想要|未能|没有|并未|尚未|不曾|声称|据说)"
)
ANCHOR_STOP = {
    "罗青", "林岚", "周师傅", "王主任", "后来", "随后", "第二天",
    "次日", "之前", "此前", "已经", "仍然", "依旧", "目标", "资源",
    "信息", "关系", "风险", "合同", "档案", "编号", "身份", "他们",
    "这个", "拿到", "获得", "取得", "成功", "失败", "使用", "打开",
}

def _anchors(text):
    return {
        token.lower()
        for token in re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z]{3,}|\d{3,}", str(text or ""))
        if token not in ANCHOR_STOP and len(token) >= 2
    }

def _clause(text, start, end):
    left = max(text.rfind(mark, 0, start) for mark in "。！？；")
    right_candidates = [text.find(mark, end) for mark in "。！？；"]
    right_candidates = [value for value in right_candidates if value >= 0]
    right = min(right_candidates) if right_candidates else len(text)
    return text[left + 1:right]

def _asserted(pattern, paragraph):
    for match in pattern.finditer(paragraph):
        clause = _clause(paragraph, match.start(), match.end())
        prefix = paragraph[max(0, match.start() - 12):match.start()]
        if UNASSERTED_RE.search(prefix + clause):
            continue
        return match, clause
    return None, None

def audit_resource_realization(paragraphs, state_changes):
    """Check whether a resource/permission claim is later operationalized in this scene."""
    paragraphs = [str(value) for value in paragraphs]
    rows = []
    for hit in (state_changes or {}).get("resource", []):
        origin = int(hit.get("paragraph", 0))
        if origin < 1 or origin > len(paragraphs):
            continue
        claim_quote = str(hit.get("quote", paragraphs[origin - 1]))
        claim_match, claim_clause = _asserted(CLAIM_RE, claim_quote)
        if not claim_match:
            continue
        later = None
        for index in range(origin, len(paragraphs)):
            paragraph = paragraphs[index]
            operation, operation_clause = _asserted(OPERATION_RE, paragraph)
            if not operation:
                continue
            binding = binding_compatibility(claim_quote, paragraph)
            if not binding.get("compatible"):
                continue
            shared = sorted(_anchors(claim_quote) & _anchors(paragraph))
            # A strong exact key can bind the object by itself; otherwise require
            # at least one distinctive lexical anchor and label it lexical-only.
            strong = bool(binding.get("shared_binding_keys"))
            if not strong and not any(len(token) >= 4 for token in shared):
                continue
            blocked, blocked_clause = _asserted(BLOCKED_RE, operation_clause)
            success, success_clause = _asserted(SUCCESS_RE, operation_clause)
            if blocked:
                status = "OPERATION_BLOCKED_CANDIDATE"
                outcome_clause = blocked_clause
            elif success:
                status = "OBSERVABLE_SUCCESS_CANDIDATE"
                outcome_clause = success_clause
            else:
                status = "OPERATION_ATTEMPT_WITHOUT_SUCCESS_EVIDENCE"
                outcome_clause = operation_clause
            later = {
                "paragraph": index + 1,
                "operation_trigger": operation.group(0),
                "operation_quote": paragraph[:220],
                "outcome_quote": outcome_clause[:220],
                "status": status,
                "shared_anchors": shared[:10],
                "object_binding": binding,
                "binding_strength": "exact_key" if strong else "lexical_only",
            }
            break
        rows.append({
            "dimension": "resource",
            "claim_paragraph": origin,
            "claim_trigger": claim_match.group(0),
            "claim_quote": claim_quote[:220],
            "status": later["status"] if later else "CLAIM_WITHOUT_OPERATIONAL_TRACE",
            "operational_evidence": later,
            "scope": "same_scene_only",
            "auto_accept_claim": False,
            "auto_reject_claim": False,
            "auto_scene_status_change": False,
        })
    counts = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    return {
        "scope": "single_scene_only",
        "candidate_count": len(rows),
        "status_counts": counts,
        "claims": rows,
        "policy": "resource_claim_then_later_object_bound_operation_and_outcome_cue",
        "limitations": [
            "only_explicit_resource_and_permission_claims_are_checked",
            "lexical_success_or_block_cues_are_candidates_not_proof_of_real_world_effect",
            "without_exact_object_keys_lexical_binding_is_weaker_and_must_be_reviewed",
            "no_cross_scene_persistence_or_causal_inference",
            "never_accepts_or_rejects_a_claim_or_changes_scene_status_automatically",
        ],
    }
