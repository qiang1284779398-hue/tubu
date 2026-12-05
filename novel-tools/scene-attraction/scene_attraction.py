#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SAE v1.39.0: conservative, evidence-first scene attraction audit."""
from __future__ import annotations
import argparse, json, re, hashlib, os, difflib, math
from information_atoms import information_atom_delta_candidates, information_atom_coverage, information_reinterpretation_candidates, information_reinterpretation_support, information_semantic_reinterpretation_candidates
from contextual_identity import audit_cross_paragraph_identity_stability
from identity_conflicts import audit_identity_attribute_conflicts
from state_change_counterevidence import audit_state_change_counterevidence, audit_state_change_effectiveness
from result_realization import audit_resource_realization
from commitment_fulfillment import audit_scene_commitments
from prohibition_violation import audit_scene_prohibitions
from state_object_binding import binding_compatibility
from collections import Counter
from pathlib import Path

JIEBA_AVAILABLE = False
RAPIDFUZZ_AVAILABLE = False
USER_DICT_LOADED = False
if os.environ.get("SAE_DISABLE_OPTIONAL") != "1":
    try:
        import jieba
        JIEBA_AVAILABLE = True
    except ImportError:
        jieba = None
    try:
        from rapidfuzz import fuzz
        RAPIDFUZZ_AVAILABLE = True
    except ImportError:
        fuzz = None

VERSION = "1.39.0"
CHAPTER_RE = re.compile(r"^\s*(?:第[零〇一二三四五六七八九十百千万\d]+[章节回卷].*|Chapter\s+\d+.*|卷[一二三四五六七八九十\d]+.*)\s*$", re.I)
SCENE_MARK_RE = re.compile(r"^\s*(?:\*{3,}|[-—_]{3,}|【场景(?:切换|转换)?】|场景(?:切换|转换)\s*[:：]?)\s*$")
TRANSITION_RE = re.compile(r"(?:与此同时|另一边|镜头转向|画面一转|切回|视线转到|回到.{1,16}(?:房间|街道|大厅|屋内|屋外|楼上|楼下))")
TIME_SHIFT_RE = re.compile(r"(?:次日清晨|第二天一早|第二天|当晚|半小时后|几小时后|一个时辰后|数小时后|翌日|傍晚时分|天亮后)")
LOCATION_SHIFT_RE = re.compile(r"(?:来到|抵达|回到|走进|进入|赶到|此时.{0,10}(?:房间|街道|大厅|屋内|屋外|楼上|楼下|仓库|医院|警局|车站|市场|办公室|码头|山洞|营地))")
ACTION_RE = re.compile(r"(?:走|跑|冲|推|拉|抓|打|踢|砸|摔|拔|举|递|接过|拿起|放下|转身|抬手|挥手|点头|摇头|站起|坐下|打开|关上|冲进|离开|追上|挡住|拦住|按下|签下|撕开|掏出|递给|扑向|躲开|扣动|启动|逃|杀|救|抢|夺|撞|跪|退|逼近|迈步)")
DIALOGUE_RE = re.compile(r"[“「『\"]")
BLOCK_RE = re.compile(r"(?:但是|然而|却|偏偏|不料|突然|没想到|问题是|就在这时|与此同时|反而|拒绝|不肯|不答应|拦住|阻止|威胁|质问|反驳|争抢|竞争|对峙|冲突|条件|代价|交换|赌|挑战|命令|警告)")
DECISION_RE = re.compile(r"(?:决定|答应|拒绝|选择|只好|必须|索性|干脆|不再|宁可|宁愿|下定决心|开口道|说道|点头|摇头|签字|交出|放弃)")
RESULT_RE = re.compile(r"(?:结果是|结果|换来|失去|获得|拿到|夺得|败下阵|认输|沉默了|脸色一变|愣住|退开|离开了|答应了|拒绝了|成交了|完成了|失败了|成功了|倒在地上|门.{0,3}关上|电话.{0,3}挂断|合同.{0,3}签下|关系.{0,3}破裂)")
EMOTION_RE = re.compile(r"(?:哭|笑|怒|愤怒|害怕|恐惧|绝望|崩溃|颤抖|发抖|心疼|羞辱|屈辱|兴奋|狂喜|痛苦|失望|后悔|松了口气|脸色发白|眼眶|咬紧牙关|冷汗)")
INFO_RE = re.compile(r"(?:原来|竟然|居然|真相|秘密|身份|证据|线索|发现|认出|看出|明白了|意识到|终于知道|消息|报告|记录|名单|照片|监控|账本|鉴定|年代|来源)")
RELATION_RE = re.compile(r"(?:相信|信任|背叛|原谅|结盟|合作|分手|断绝|认错|道歉|承诺|保护|救了|出卖|疏远|靠近|称呼|改口|站在.{0,8}一边)")
PAYOFF_RE = re.compile(r"(?:赢了|赢下|成功|成交|拿下|到手|兑现|报仇|反击|付出代价|被赶走|被揭穿|被打脸|道歉|赔偿|认输|伏法|落网|夺回|救出|解围)")
EXPOSITION_RE = re.compile(r"(?:所谓|顾名思义|在这个世界|众所周知|一直以来|自古以来|历史上|通常来说|一般而言|简单来说|换句话说|也就是说|他知道|她知道|他明白|她明白|他想起|她想起)")
ROLE_PATTERNS = {
    "confrontation": re.compile(r"(?:质问|反驳|争吵|对峙|拒绝|威胁|拦住|阻止|挑战|警告|冲突|不肯|不答应)"),
    "transaction": re.compile(r"(?:买|卖|报价|出价|成交|付款|转账|签约|合同|交换|竞价|赔偿|条件|交易)"),
    "investigation": re.compile(r"(?:调查|寻找|追查|检查|鉴定|证据|线索|监控|记录|名单|照片|查到|发现|核对)"),
    "pursuit": re.compile(r"(?:追|逃|躲|冲向|扑向|追上|甩开|逃跑|追赶|拦截|搜捕)"),
    "revelation": re.compile(r"(?:原来|竟然|居然|真相|秘密|身份|揭开|揭穿|意识到|明白了|认出|看出)"),
    "relationship": re.compile(r"(?:相信|信任|背叛|原谅|结盟|合作|道歉|承诺|保护|出卖|疏远|分手|改口)"),
    "aftermath": re.compile(r"(?:事后|结束后|离开后|沉默|收拾|善后|余波|代价|赔偿|伤口|后果|从此)"),
    "exposition": re.compile(r"(?:所谓|顾名思义|众所周知|一般而言|通常来说|在这个世界|历史上|简单来说|换句话说|也就是说)")
}

# Explicit state-transition language only; mere topic mentions do not count.
STATE_CHANGE_PATTERNS = {
    "goal": re.compile(r"(?:改变目标|改了主意|改变主意|转而(?:寻找|调查|保护|追查|对付|营救)|决定(?:放弃|改为|转而|不再)|放弃(?:原定|原来的|原先的)?目标|不再(?:打算|准备|追求)|目标从.{1,24}(?:变成|改为))"),
    "resource": re.compile(r"(?:获得|拿到|夺得|夺回|失去|交出|交付|付出|赔偿|转账|收款|付款|签下合同|被没收|被扣押|资源.{0,8}(?:增加|减少|耗尽|归还))"),
    "information": re.compile(r"(?:查明|得知|获悉|发现了|终于发现|证实|确认了|揭露|揭穿|认出|看穿|识破|收到(?:消息|通知|报告)|获知|弄清(?:楚)?|真相大白)"),
    "relationship": re.compile(r"(?:开始信任|不再相信|重新信任|背叛了|原谅了|决裂|断绝关系|结成同盟|正式结盟|解除婚约|和好如初|关系(?:破裂|缓和|恶化|改善)|从此(?:反目|联手|分道扬镳))"),
    "risk": re.compile(r"(?:身份暴露|行踪暴露|被发现了|被.{0,4}盯上|遭到追捕|被通缉|受了重伤|身受重伤|中枪|中毒|被绑架|被控制|警报解除|危机解除|成功脱险|逃过一劫|陷入(?:危险|绝境)|局势恶化|风险(?:升高|降低))")
}
TOKEN_RE = re.compile(r"[\u4e00-\u9fff]{2,}|[A-Za-z]{3,}|\d+")
STOP_TOKENS = {"一个","一些","这个","那个","自己","对方","他们","她们","我们","你们","然后","于是","因为","所以","但是","如果","已经","正在","还是","不是","没有","什么","怎么","可以","只是","而且","不过"}


def tokenize(text):
    """Use jieba when installed; otherwise emit overlapping Chinese bigrams."""
    if JIEBA_AVAILABLE:
        words = jieba.lcut(text, cut_all=False)
        tokens = [w.strip().lower() for w in words
                  if w.strip() and (len(w.strip()) > 1 or w.strip().isdigit())]
    else:
        tokens = []
        for word in TOKEN_RE.findall(text):
            word = word.lower()
            if re.fullmatch(r"[\u4e00-\u9fff]+", word):
                # Character bigrams preserve useful Chinese overlap without
                # requiring an external tokenizer. IDF later downweights common
                # fragments; jieba remains preferable for project-specific terms.
                tokens.extend(word[i:i + 2] for i in range(len(word) - 1))
                if len(word) == 1:
                    tokens.append(word)
            else:
                tokens.append(word)
    return [w for w in tokens if w not in STOP_TOKENS]


def load_user_dictionary(path):
    """Load project-specific names/terms into jieba when the optional tokenizer exists."""
    global USER_DICT_LOADED
    if not JIEBA_AVAILABLE:
        return False
    jieba.load_userdict(str(path))
    USER_DICT_LOADED = True
    return True


def backend_info():
    return {"tokenizer":"jieba" if JIEBA_AVAILABLE else "regex_fallback",
            "user_dictionary_loaded":USER_DICT_LOADED,
            "fuzzy_matcher":"rapidfuzz" if RAPIDFUZZ_AVAILABLE else "difflib_fallback",
            "optional_dependencies_enabled":bool(JIEBA_AVAILABLE or RAPIDFUZZ_AVAILABLE)}

def read_text(path: Path) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try: return path.read_text(encoding=enc)
        except UnicodeDecodeError: pass
    raise UnicodeError(f"无法识别文本编码：{path}")

def split_chapters(text: str):
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    chapters, current, title = [], [], "全文"
    for line in lines:
        if CHAPTER_RE.match(line.strip()) and current:
            chapters.append((title, "\n".join(current).strip()))
            title, current = line.strip(), []
        elif CHAPTER_RE.match(line.strip()):
            title = line.strip()
        else: current.append(line)
    if current: chapters.append((title, "\n".join(current).strip()))
    return [(t, b) for t, b in chapters if b.strip()] or [("全文", text.strip())]

def split_scenes_detailed(chapter_text: str):
    """Return conservative scene groups with evidence for each incoming boundary."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", chapter_text) if p.strip()]
    if not paras:
        return []
    groups, current = [], []
    incoming = {"confidence": "LOW", "type": "chapter_start",
                "cue": "章节起点；正文没有显式场景边界证据"}
    for p in paras:
        explicit = bool(SCENE_MARK_RE.match(p))
        shift = TRANSITION_RE.search(p)
        time_shift = TIME_SHIFT_RE.search(p)
        location_shift = LOCATION_SHIFT_RE.search(p)
        # A vague time phrase alone is not enough to split a scene.
        transition = len(current) >= 3 and (bool(shift) or
                     (bool(time_shift) and bool(location_shift)))
        if explicit or transition:
            if current:
                groups.append((current, incoming))
            if explicit:
                incoming = {"confidence": "HIGH", "type": "explicit_separator",
                            "cue": p[:100]}
                current = []
                continue
            cue_parts = []
            if shift: cue_parts.append(shift.group(0))
            if time_shift: cue_parts.append(time_shift.group(0))
            if location_shift: cue_parts.append(location_shift.group(0))
            incoming = {"confidence": "MEDIUM", "type": "textual_transition",
                        "cue": "；".join(cue_parts) or p[:100]}
        current.append(p)
    if current:
        groups.append((current, incoming))
    return groups


def split_scenes(chapter_text: str):
    """Backward-compatible two-field view; use split_scenes_detailed for audits."""
    return [(paras, boundary["confidence"])
            for paras, boundary in split_scenes_detailed(chapter_text)]

def evidence(paras, regex, limit=2):
    out = []
    for i, p in enumerate(paras):
        if regex.search(p):
            out.append({"paragraph": i + 1, "quote": p[:220]})
            if len(out) >= limit: break
    return out

def fingerprint(text):
    compact = re.sub(r"\s+", "", text)
    return hashlib.sha1(compact.encode("utf-8")).hexdigest()[:12]

def state_change_evidence(paras):
    """Extract explicit, observable state-transition claims from body paragraphs."""
    found = {}
    for dimension, pattern in STATE_CHANGE_PATTERNS.items():
        hits = []
        for i, paragraph in enumerate(paras):
            # A paragraph may contain an unasserted proposal followed by a
            # completed fact of the same dimension. Inspect every match rather
            # than allowing the first rejected match to hide later evidence.
            for match in pattern.finditer(paragraph):
                # First retain the close-prefix guard, then apply the same
                # clause/adversative assertion guard used by normalized classes.
                prefix = paragraph[max(0, match.start() - 6):match.start()]
                if re.search(r"(?:想|希望|打算|准备|试图|担心|害怕|避免|是否|可能|如何|怎样|未能|没有|并未)$", prefix):
                    continue
                if not _transition_match_is_asserted(paragraph, match, dimension):
                    continue
                hits.append({"paragraph":i + 1, "trigger":match.group(0), "quote":paragraph[:220]})
                break
            if len(hits) >= 3:
                break
        if hits:
            found[dimension] = hits
    return found



def scene_progression_evidence(paras):
    """Trace observable within-scene action -> later result/change evidence.

    This is a scene-level reading-value trace only. It does not infer character
    desire, motivation, causality, or links between separate scenes.
    """
    actions = evidence(paras, ACTION_RE, limit=3)
    outcomes = evidence(paras, RESULT_RE, limit=3)
    payoffs = evidence(paras, PAYOFF_RE, limit=3)
    changes = []
    for dimension, hits in state_change_evidence(paras).items():
        for hit in hits:
            changes.append({**hit, "dimension": dimension})
    changes.sort(key=lambda item: (item["paragraph"], item["dimension"]))
    action = actions[0] if actions else None
    later_outcomes = ([x for x in outcomes + payoffs
                       if action and x["paragraph"] > action["paragraph"]])
    later_changes = ([x for x in changes
                      if action and x["paragraph"] > action["paragraph"]])
    first_outcome = min(later_outcomes, key=lambda x: x["paragraph"]) if later_outcomes else None
    # A follow-up change must occur in a paragraph after the detected outcome.
    followup_changes = ([x for x in changes
                         if first_outcome and x["paragraph"] > first_outcome["paragraph"]])
    return {
        "scope": "single_scene_only",
        "interpretation": "ordered_textual_evidence_not_proven_causality",
        "action_evidence": actions,
        "later_outcome_evidence": later_outcomes[:3],
        "later_state_change_evidence": later_changes[:3],
        "first_outcome": first_outcome,
        "followup_state_change_evidence": followup_changes[:3],
        "ordered_action_then_outcome": bool(action and first_outcome),
        "ordered_outcome_then_followup_change": bool(first_outcome and followup_changes),
        "terminal_state_change_dimensions": sorted({x["dimension"] for x in changes})
    }


CHANGE_ANCHOR_STOP = {
    "他", "她", "他们", "她们", "自己", "对方", "东西", "事情",
    "然后", "于是", "已经", "终于", "开始", "继续", "随后", "之后",
    "发现", "查明", "得知", "获得", "拿到", "失去", "交出", "决定",
    "改变", "关系", "目标", "资源", "信息", "风险", "成功", "失败",
    "打开", "关闭", "进入", "离开", "冲进", "走进", "看见", "知道"
}


def change_anchor_terms(text):
    """Extract conservative lexical anchors; these are not semantic entities."""
    terms = set()
    for run in re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z]{3,}|\d+", text):
        if not re.fullmatch(r"[\u4e00-\u9fff]+", run):
            if run.lower() not in CHANGE_ANCHOR_STOP:
                terms.add(run.lower())
            continue
        if len(run) <= 4:
            candidates = {run}
        else:
            candidates = {run[i:i + n] for n in (2, 3, 4)
                          for i in range(max(0, len(run) - n + 1))}
        terms.update(term for term in candidates
                     if term not in CHANGE_ANCHOR_STOP and len(term) >= 2
                     and not ACTION_RE.search(term)
                     and not RESULT_RE.search(term)
                     and not any(pattern.search(term) for pattern in STATE_CHANGE_PATTERNS.values()))
    return terms


def state_change_followthrough(paras, state_changes):
    """Find later same-scene action/result text sharing lexical anchors with a change."""
    report = {}
    for dimension, hits in state_changes.items():
        dimension_hits = []
        for hit in hits:
            before = change_anchor_terms(hit["quote"])
            candidates = []
            for paragraph_index in range(hit["paragraph"], len(paras)):
                paragraph = paras[paragraph_index]
                if not (ACTION_RE.search(paragraph) or RESULT_RE.search(paragraph)):
                    continue
                binding = binding_compatibility(hit["quote"], paragraph)
                if not binding["compatible"]:
                    continue
                overlap = sorted(before & change_anchor_terms(paragraph))
                if len(overlap) >= 2 or any(len(term) >= 4 for term in overlap):
                    candidates.append({
                        "paragraph": paragraph_index + 1,
                        "shared_anchors": overlap[:8],
                        "object_binding": binding,
                        "quote": paragraph[:220]
                    })
                    break
            dimension_hits.append({
                "change_paragraph": hit["paragraph"],
                "trigger": hit["trigger"],
                "corroborated": bool(candidates),
                "followthrough_evidence": candidates
            })
        report[dimension] = dimension_hits
    return report

def state_delta_fingerprint(scene):
    """Create an auditable lexical fingerprint for explicit state changes."""
    entries = []
    for dimension, hits in scene.get("state_changes", {}).items():
        for hit in hits:
            entries.append({
                "dimension": dimension,
                "trigger": hit.get("trigger", ""),
                "anchors": sorted(change_anchor_terms(hit.get("quote", ""))),
                "quote": hit.get("quote", "")[:220]
            })
    return {
        "dimensions": sorted(scene.get("state_changes", {})),
        "entries": entries,
        "corroborated_dimensions": sorted(
            d for d, hits in scene.get("state_change_followthrough", {}).items()
            if any(h.get("corroborated") for h in hits)
        ),
        "interpretation": "lexical_state_delta_candidate_not_semantic_meaning"
    }


# Narrow, rule-based transition classes for an experimental second-pass detector.
# These classes describe explicit textual patterns, not full semantic understanding.
STATE_DELTA_CLASS_PATTERNS = [
    ("information", "financial_record_discrepancy",
     re.compile(r"(?:账本|货单|采购单|付款凭证|入库签收|财务入账).{0,28}(?:未登记|虚报|重复报销|不符|对不上|涂改|隐瞒)")),
    ("information", "evidence_tampering_or_removal",
     re.compile(r"(?:(?:证词|录音|供述|档案|材料|印章|合同).{0,18}(?:抽走|剪掉|伪造|篡改|缺失))|(?:(?:被抽走|被剪掉|遭到篡改|遭到伪造).{0,12}(?:证词|录音|供述|档案|材料))")),
    ("information", "false_identity_attribution",
     re.compile(r"(?:签名|门禁记录|指纹|刷卡).{0,18}(?:并非|不是|不属于|不符)")),
    ("resource", "priority_or_exclusive_access_granted",
     re.compile(r"(?:独家使用权|优先装卸权|优先使用权|独家经营权)")),
    ("resource", "administrative_authority_granted",
     re.compile(r"(?:授予|允许|代行).{0,14}(?:签字权|审批权|批准权|审批)")),
    ("resource", "access_right_revoked",
     re.compile(r"(?:撤销|冻结|取消).{0,14}(?:权限|通行资格|访问权|进入资格)")),
    ("risk", "concealed_identity_or_location_exposed",
     re.compile(r"(?:身份暴露|行踪暴露|位置暴露|秘密会面的地点.{0,8}(?:泄露|暴露)|安全屋.{0,8}(?:泄露|暴露)|据点.{0,8}(?:泄露|暴露)|被警方盯上|遭到.{0,8}追查|锁定.{0,12}(?:落脚点|住址|路线))")),
    ("relationship", "cooperation_terminated",
     re.compile(r"(?:正式决裂|彻底反目|撤销共同经营协议|解除共同项目授权|停止分红|停止收益分配)")),
    ("relationship", "internal_betrayal_leaks_secret",
     re.compile(r"(?:背叛|出卖).{0,24}(?:路线|名单|情报|秘密|机密|供给|交给)")),
    ("relationship", "alliance_or_shared_operation_formed",
     re.compile(r"(?:正式结盟|结成同盟|结成联盟|共同承担).{0,24}(?:成本|风险|费用|安全)")),
    ("goal", "switch_from_immediate_task_to_perpetrator",
     re.compile(r"(?:(?:不再|放弃).{0,16}(?:寻找|营救|解决|处理).{0,20}(?:转而|开始).{0,12}(?:追查|调查))|(?:转而追查|开始调查).{0,16}(?:幕后|下令|责任人)")),
    ("risk", "immediate_threat_neutralized",
     re.compile(r"(?:警报解除|危机解除|闯入者已经撤离|可疑人员已被控制|即时威胁消除|恢复安全状态)")),
]


UNASSERTED_TRANSITION_CUES = re.compile(
    r"(?:尚未(?:通过|实施|生效|发生|确认|证实|表决)?|并未|没有|未曾|不曾|未能|还没|"
    r"如果|假如|除非|只有|一旦|可能|拟|准备|计划|打算|考虑|提议|建议|"
    r"传闻|传言|说法|据称|声称|所谓)"
)
DENIED_CLAIM_CUES = re.compile(
    r"(?:的说法不成立|传闻不实|传言不实|被证伪|并非事实|是假消息|不是真的|并不属实)"
)


def _transition_match_is_asserted(text, match, label):
    """Reject plans, hypotheticals, rumours and explicit denials around a rule hit.

    This is a conservative clause-level guard, not general Chinese negation parsing.
    The identity-attribution class intentionally contains '不是/并非' as its
    positive factual pattern, so those tokens are not globally treated as negation.
    """
    # Isolate the smallest adversative clause containing this match.
    # A plan/rumour in one clause must not suppress a separate completed fact
    # after “但/然而/不过/可是/另一方面”.
    spans = []
    start = 0
    for boundary in re.finditer(r"(?:但(?:是)?|然而|不过|可是|另一方面|反而|与此同时)", text):
        if start < boundary.start():
            spans.append((start, boundary.start()))
        start = boundary.end()
    if start < len(text):
        spans.append((start, len(text)))
    containing = next(((x, y) for x, y in spans if x <= match.start() < y),
                      (0, len(text)))
    segment = text[containing[0]:containing[1]]

    # Then narrow to the punctuation-delimited clause inside that segment.
    local_start = match.start() - containing[0]
    local_end = match.end() - containing[0]
    left = max(segment.rfind(mark, 0, local_start) for mark in "。！？；\n")
    right_candidates = [segment.find(mark, local_end) for mark in "。！？；\n"]
    right_candidates = [pos for pos in right_candidates if pos >= 0]
    clause = segment[left + 1:(min(right_candidates) if right_candidates else len(segment))]
    if UNASSERTED_TRANSITION_CUES.search(clause):
        return False
    if DENIED_CLAIM_CUES.search(clause):
        return False
    # Explicit post-event qualifications not covered by punctuation.
    if re.search(r"(?:尚未执行|尚未实施|没有发生|并未发生|仍未发生|只是提案|只是讨论)", clause):
        return False
    return True


def state_delta_classes(text):
    """Return narrow asserted transition classes; no embedding or semantic model."""
    found = set()
    for dimension, label, pattern in STATE_DELTA_CLASS_PATTERNS:
        for match in pattern.finditer(text):
            if _transition_match_is_asserted(text, match, label):
                found.add((dimension, label))
                break
    return sorted(found)


def normalized_state_delta_repeat_candidates(chapter_scenes, min_gap=2, max_gap=5,
                                             min_chars=260):
    """Experimental same-class repeat screen; stricter than dimension-only matching."""
    found = []
    for i, left in enumerate(chapter_scenes):
        if left.get("characters", 0) < min_chars:
            continue
        left_classes = set(state_delta_classes(left.get("excerpt", "")))
        if not left_classes:
            continue
        for j in range(i + min_gap, min(len(chapter_scenes), i + max_gap + 1)):
            right = chapter_scenes[j]
            if right.get("characters", 0) < min_chars:
                continue
            shared = sorted(left_classes & set(state_delta_classes(right.get("excerpt", ""))))
            if not shared:
                continue
            found.append({
                "left": left["scene_id"], "right": right["scene_id"],
                "intervening_scenes": j-i-1,
                "matched_transition_classes": [
                    {"dimension": dimension, "class": label}
                    for dimension, label in shared
                ],
                "status": "REVIEW",
                "flag": "POSSIBLE_NORMALIZED_STATE_DELTA_REPEAT",
                "interpretation": "same_narrow_rule_class_not_semantic_proof",
                "evidence": {
                    "left_scene_excerpt": left.get("excerpt", ""),
                    "right_scene_excerpt": right.get("excerpt", "")
                }
            })
    return found


def shared_anchor_spans(left_text, right_text, min_span=4):
    """Return independent exact text spans shared by two change quotes.

    Unlike overlapping character n-grams, spans are non-overlapping in both
    quotes, so one place/name cannot masquerade as several independent anchors.
    """
    matcher = difflib.SequenceMatcher(None, left_text, right_text, autojunk=False)
    blocks = []
    for block in matcher.get_matching_blocks():
        if block.size < min_span:
            continue
        phrase = left_text[block.a:block.a + block.size]
        cursor = 0
        # Split a single matching run at punctuation/conjunctions. For example,
        # "编号A17和北岸交易记录" contains two independent anchors, not one.
        for part in re.split(r"[，。；：、！？（）()\\s]+|和|与|及", phrase):
            if len(part) < min_span:
                continue
            offset = phrase.find(part, cursor)
            if offset < 0:
                continue
            cursor = offset + len(part)
            part = part.strip()
            if (part in CHANGE_ANCHOR_STOP or ACTION_RE.search(part)
                    or RESULT_RE.search(part)
                    or any(pattern.search(part) for pattern in STATE_CHANGE_PATTERNS.values())):
                continue
            blocks.append((block.a + offset, block.b + offset, len(part), part))
    blocks.sort(key=lambda item: (-item[2], item[0], item[1]))
    selected = []
    for candidate in blocks:
        a0, b0, size, phrase = candidate
        if any(not (a0 + size <= a1 or a0 >= a1 + n)
               or not (b0 + size <= b1 or b0 >= b1 + n)
               for a1, b1, n, _ in selected):
            continue
        selected.append(candidate)
    selected.sort(key=lambda item: item[0])
    return [item[3] for item in selected]


INFORMATION_PROGRESSION_CUES = re.compile(
    r"(?:进一步|随后|继而|顺着.{0,8}(?:追查|追踪|查找)|追溯|溯源|源头|"
    r"实施者|操作者|更换.{0,8}的人|修改.{0,8}的人|由.{1,12}(?:实施|操作|伪造|更换|修改)|"
    r"是谁|幕后|寄件人|使用了.{0,12}(?:工牌|工具|账号|设备))"
)


def information_progression_candidates(chapter_scenes, min_gap=2, max_gap=5,
                                       min_chars=260):
    """Identify cautious same-fact follow-ups that add a new causal/source layer.

    This is not general narrative understanding. It requires the same information
    dimension, at least two independent shared text spans, an explicit progression
    cue in the later scene, and at least one new long lexical anchor.
    """
    found = []
    for i, left in enumerate(chapter_scenes):
        if left.get("characters", 0) < min_chars:
            continue
        left_entries = [x for x in left.get("state_delta_fingerprint", {}).get("entries", [])
                        if x.get("dimension") == "information"]
        if not left_entries:
            continue
        for j in range(i + min_gap, min(len(chapter_scenes), i + max_gap + 1)):
            right = chapter_scenes[j]
            if right.get("characters", 0) < min_chars:
                continue
            right_entries = [x for x in right.get("state_delta_fingerprint", {}).get("entries", [])
                             if x.get("dimension") == "information"]
            right_text = right.get("_body_for_compare", right.get("excerpt", ""))
            cue = INFORMATION_PROGRESSION_CUES.search(right_text)
            if not cue:
                continue
            best = None
            for a in left_entries:
                for b in right_entries:
                    shared = shared_anchor_spans(a.get("quote", ""), b.get("quote", ""))
                    if len(shared) < 2:
                        continue
                    left_terms = change_anchor_terms(a.get("quote", ""))
                    right_terms = change_anchor_terms(b.get("quote", ""))
                    new_terms = sorted(x for x in right_terms - left_terms if len(x) >= 4)
                    if not new_terms:
                        continue
                    score = (len(shared), sum(map(len, shared)), len(new_terms))
                    if best is None or score > best[0]:
                        best = (score, a, b, shared, new_terms)
            if best is None:
                continue
            _, a, b, shared, new_terms = best
            found.append({
                "left": left["scene_id"], "right": right["scene_id"],
                "intervening_scenes": j - i - 1,
                "progression_cue": cue.group(0),
                "shared_anchors": shared[:8],
                "new_later_anchors": new_terms[:8],
                "status": "REVIEW",
                "flag": "POSSIBLE_INFORMATION_PROGRESSION_NOT_REPEAT",
                "interpretation": "same_information_thread_with_new_causal_or_source_detail_candidate",
                "evidence": {
                    "left_change_quote": a.get("quote", ""),
                    "right_change_quote": b.get("quote", "")
                }
            })
    return found


def state_delta_repeat_candidates(chapter_scenes, min_gap=2, max_gap=5,
                                  min_chars=260, dimension_threshold=0.8):
    """Compare state increments within one chapter using independent shared spans."""
    found = []
    for i, left in enumerate(chapter_scenes):
        lf = left.get("state_delta_fingerprint", {})
        ld = set(lf.get("dimensions", []))
        if left.get("characters", 0) < min_chars or not ld:
            continue
        for j in range(i + min_gap, min(len(chapter_scenes), i + max_gap + 1)):
            right = chapter_scenes[j]
            rf = right.get("state_delta_fingerprint", {})
            rd = set(rf.get("dimensions", []))
            if right.get("characters", 0) < min_chars or not rd:
                continue
            union = ld | rd
            dim_sim = len(ld & rd) / len(union) if union else 0.0
            if dim_sim < dimension_threshold:
                continue
            best = None
            for a in lf.get("entries", []):
                for b in rf.get("entries", []):
                    if a["dimension"] != b["dimension"]:
                        continue
                    shared = shared_anchor_spans(a.get("quote", ""), b.get("quote", ""))
                    # Require two independent matched spans. Overlapping n-grams
                    # from one person/place phrase do not count as separate evidence.
                    if len(shared) < 2:
                        continue
                    # A later scene may continue the same investigation by adding
                    # the cause/source/actor of an earlier fact. Keep it out of the
                    # repeat bucket when explicit progression and new detail agree.
                    if a["dimension"] == "information":
                        left_terms = change_anchor_terms(a.get("quote", ""))
                        right_terms = change_anchor_terms(b.get("quote", ""))
                        later_text = right.get("_body_for_compare", right.get("excerpt", ""))
                        has_progression = bool(INFORMATION_PROGRESSION_CUES.search(later_text))
                        adds_new_detail = any(len(x) >= 4 for x in right_terms - left_terms)
                        if has_progression and adds_new_detail:
                            continue
                    score = (len(shared), sum(map(len, shared)))
                    if best is None or score > best[0]:
                        best = (score, a, b, shared)
            if best is None:
                continue
            _, a, b, shared = best
            found.append({
                "left": left["scene_id"], "right": right["scene_id"],
                "intervening_scenes": j-i-1,
                "shared_dimensions": sorted(ld & rd),
                "dimension_similarity": round(dim_sim, 3),
                "matched_dimension": a["dimension"],
                "left_trigger": a["trigger"], "right_trigger": b["trigger"],
                "shared_anchors": shared[:10],
                "evidence": {
                    "left_change_quote": a["quote"], "right_change_quote": b["quote"],
                    "left_scene_excerpt": left.get("excerpt", ""),
                    "right_scene_excerpt": right.get("excerpt", "")
                },
                "status": "REVIEW",
                "flag": "POSSIBLE_REPEATED_STATE_DELTA",
                "interpretation": "possible_repeated_reader_state_increment_not_semantic_proof"
            })
    found.sort(key=lambda x: (-len(x["shared_anchors"]), -x["dimension_similarity"], x["left"], x["right"]))
    kept, per_right = [], Counter()
    for item in found:
        if per_right[item["right"]] < 2:
            kept.append(item)
            per_right[item["right"]] += 1
    return kept


def scene_audit(chapter_title, chapter_index, index, paras, boundary):
    confidence = boundary["confidence"]
    body = "\n\n".join(paras)
    chars = len(re.sub(r"\s", "", body))
    patterns = {
        "action": ACTION_RE, "dialogue": DIALOGUE_RE, "block": BLOCK_RE,
        "decision": DECISION_RE, "result": RESULT_RE, "emotion": EMOTION_RE,
        "information": INFO_RE, "relationship": RELATION_RE, "payoff": PAYOFF_RE,
        "exposition": EXPOSITION_RE,
    }
    paragraph_hits = {key: [i for i, p in enumerate(paras) if regex.search(p)]
                      for key, regex in patterns.items()}
    counts = {f"{key}_paragraphs": len(hits) for key, hits in paragraph_hits.items()}
    role_counts = {role: sum(bool(regex.search(p)) for p in paras)
                   for role, regex in ROLE_PATTERNS.items()}
    sorted_roles = sorted(role_counts.items(), key=lambda item: item[1], reverse=True)
    primary_role = sorted_roles[0][0] if sorted_roles and sorted_roles[0][1] else "undetermined"
    role_candidates = [name for name, n in sorted_roles if n > 0 and n >= max(1, sorted_roles[0][1] * 0.45)]
    value_types = []
    for name, key in (("conflict","block_paragraphs"),("emotion","emotion_paragraphs"),
                      ("information","information_paragraphs"),("relationship","relationship_paragraphs"),
                      ("payoff","payoff_paragraphs")):
        if counts[key]: value_types.append(name)
    n = max(1, len(paras))
    early_end = max(1, (n + 2) // 3)
    late_start = max(0, (2 * n) // 3)
    early_pressure = any(i < early_end for i in paragraph_hits["block"])
    middle_action = any(early_end <= i < max(early_end + 1, late_start)
                        for i in paragraph_hits["action"] + paragraph_hits["decision"])
    late_result = any(i >= late_start for key in ("result","payoff","relationship","information")
                      for i in paragraph_hits[key])
    total_signal_hits = sum(len(v) for v in paragraph_hits.values())
    per_paragraph = [sum(i in hits for hits in paragraph_hits.values()) for i in range(len(paras))]
    concentration = max(per_paragraph) / total_signal_hits if total_signal_hits else 0.0
    arc = {"early_pressure_detected":early_pressure, "middle_action_detected":middle_action,
           "late_change_signal_detected":late_result, "signal_concentration":round(concentration,3),
           "interpretation":"heuristic_positions_only"}
    state_changes = state_change_evidence(paras)
    progression = scene_progression_evidence(paras)
    change_followthrough = state_change_followthrough(paras, state_changes)
    counterevidence = audit_state_change_counterevidence(paras, state_changes)
    effectiveness = audit_state_change_effectiveness(paras, state_changes, change_followthrough, counterevidence)
    resource_realization = audit_resource_realization(paras, state_changes)
    commitments = audit_scene_commitments(paras)
    prohibitions = audit_scene_prohibitions(paras)
    flags = []
    if confidence == "LOW": flags.append("SCENE_BOUNDARY_UNCERTAIN")
    if chars < 220: flags.append("VERY_SHORT_SCENE_REVIEW")
    if counts["exposition_paragraphs"] >= max(2, len(paras)//2) and counts["action_paragraphs"] == 0 and counts["dialogue_paragraphs"] == 0:
        flags.append("POSSIBLE_EXPOSITION_ONLY")
    if counts["action_paragraphs"] == 0 and counts["dialogue_paragraphs"] == 0 and counts["result_paragraphs"] == 0:
        flags.append("NO_OBVIOUS_EVENT_SIGNAL")
    if counts["decision_paragraphs"] and counts["result_paragraphs"] == 0:
        flags.append("DECISION_WITHOUT_DETECTED_RESULT")
    if (counts["action_paragraphs"] or counts["decision_paragraphs"]) and not late_result:
        flags.append("NO_LATE_CHANGE_SIGNAL")
    if total_signal_hits >= 4 and concentration >= 0.75:
        flags.append("SIGNALS_CLUSTERED_IN_ONE_PARAGRAPH")
    if not value_types: flags.append("NO_VALUE_SIGNAL_DETECTED")
    if chars >= 260 and not state_changes:
        flags.append("NO_EXPLICIT_STATE_CHANGE_DETECTED")
    hard_warn = {"POSSIBLE_EXPOSITION_ONLY","NO_OBVIOUS_EVENT_SIGNAL","NO_VALUE_SIGNAL_DETECTED",
                 "NO_LATE_CHANGE_SIGNAL","SIGNALS_CLUSTERED_IN_ONE_PARAGRAPH"}
    status = "WARN" if hard_warn.intersection(flags) else "REVIEW" if flags else "PASS"
    return {
        "scene_id":f"CH{chapter_index:03d}_SC{index:03d}", "chapter":chapter_title,
        "chapter_index":chapter_index, "boundary_evidence":boundary,
        "boundary_confidence":confidence, "paragraphs":len(paras), "characters":chars,
        "primary_role_candidate":primary_role, "role_candidates":role_candidates,
        "value_candidates":value_types, "state_changes":state_changes,
        "state_change_dimensions":sorted(state_changes), "state_change_followthrough":change_followthrough, "state_change_counterevidence":counterevidence, "state_change_effectiveness":effectiveness, "resource_realization":resource_realization, "commitment_fulfillment":commitments, "prohibition_violation":prohibitions, "progression_evidence":progression, "arc_signals":arc, "counts":counts,
        "flags":flags, "status":status,
        "evidence":{
            "action":evidence(paras,ACTION_RE), "block":evidence(paras,BLOCK_RE),
            "decision":evidence(paras,DECISION_RE), "result":evidence(paras,RESULT_RE),
            "emotion":evidence(paras,EMOTION_RE), "information":evidence(paras,INFO_RE),
            "relationship":evidence(paras,RELATION_RE), "payoff":evidence(paras,PAYOFF_RE)},
        "fingerprint":fingerprint(body), "excerpt":body[:360],
        "_body_for_compare":body}

def overlap_metrics(a, b, document_frequency=None, document_count=0):
    ta, tb = tokenize(a), tokenize(b)
    sa, sb = set(ta), set(tb)
    if not sa or not sb:
        return {"token_jaccard":0.0,"weighted_jaccard":0.0,
                "sequence_similarity":0.0,"combined_similarity":0.0}
    jaccard = len(sa & sb) / len(sa | sb)
    df = document_frequency or {}
    def weight(token):
        return 1.0 + math.log((document_count + 1) / (df.get(token, 0) + 1))
    weighted_intersection = sum(weight(t) for t in sa & sb)
    weighted_union = sum(weight(t) for t in sa | sb)
    weighted = weighted_intersection / weighted_union if weighted_union else 0.0
    left, right = " ".join(ta), " ".join(tb)
    if RAPIDFUZZ_AVAILABLE:
        sequence = fuzz.ratio(left, right) / 100.0
    else:
        sequence = difflib.SequenceMatcher(None, left, right, autojunk=False).ratio()
    combined = 0.65 * weighted + 0.35 * sequence
    return {"token_jaccard":round(jaccard,4),"weighted_jaccard":round(weighted,4),
            "sequence_similarity":round(sequence,4),"combined_similarity":round(combined,4)}


def overlap_ratio(a, b):
    """Backward-compatible similarity scalar."""
    return overlap_metrics(a, b)["combined_similarity"]

def nonadjacent_repeat_candidates(chapter_scenes, document_frequency=None,
                                  document_count=0, min_gap=2, max_gap=5,
                                  min_chars=260, threshold=0.46):
    """Find possible repeated scene patterns separated by intervening scenes.

    This is a conservative lexical/structural candidate detector, not semantic
    proof. A candidate needs meaningful text overlap plus a shared role/value
    signal; recurring names alone are not sufficient evidence.
    """
    candidates = []
    for i, left in enumerate(chapter_scenes):
        for j in range(i + min_gap, min(len(chapter_scenes), i + max_gap + 1)):
            right = chapter_scenes[j]
            if min(left["characters"], right["characters"]) < min_chars:
                continue
            metrics = overlap_metrics(left["_body_for_compare"], right["_body_for_compare"],
                                      document_frequency, document_count)
            shared_roles = sorted(set(left.get("role_candidates", [])) &
                                  set(right.get("role_candidates", [])))
            shared_values = sorted(set(left.get("value_candidates", [])) &
                                   set(right.get("value_candidates", [])))
            structural_match = bool(shared_roles) or len(shared_values) >= 2
            if metrics["combined_similarity"] < threshold or not structural_match:
                continue
            if metrics["weighted_jaccard"] < 0.34 and metrics["sequence_similarity"] < 0.58:
                continue
            ta = set(tokenize(left["_body_for_compare"]))
            tb = set(tokenize(right["_body_for_compare"]))
            shared_terms = sorted(ta & tb, key=lambda t: (
                -(1.0 + math.log((document_count + 1) /
                                 ((document_frequency or {}).get(t, 0) + 1))), t))
            candidates.append({
                "left":left["scene_id"], "right":right["scene_id"],
                "intervening_scenes":j-i-1,
                "similarity":metrics["combined_similarity"],
                "similarity_metrics":metrics,
                "shared_role_candidates":shared_roles,
                "shared_value_candidates":shared_values,
                "shared_terms":shared_terms[:8],
                "evidence":{
                    "left_excerpt":left.get("excerpt", ""),
                    "right_excerpt":right.get("excerpt", "")
                },
                "status":"REVIEW",
                "interpretation":"possible_nonadjacent_scene_pattern_repeat"
            })
    candidates.sort(key=lambda x: (-x["similarity"], x["left"], x["right"]))
    kept, per_right = [], Counter()
    for item in candidates:
        if per_right[item["right"]] >= 2:
            continue
        kept.append(item)
        per_right[item["right"]] += 1
    return kept

def audit_text(text):
    all_scenes, chapters = [], []
    for chapter_index, (title, body) in enumerate(split_chapters(text), 1):
        scenes = [scene_audit(title, chapter_index, i+1, p, boundary)
                  for i, (p, boundary) in enumerate(split_scenes_detailed(body))]
        chapters.append({"chapter_index":chapter_index,"title":title,"scene_count":len(scenes)})
        all_scenes.extend(scenes)
    repeat_warnings, nonadjacent_repeat_warnings, exact_duplicates, role_runs = [], [], [], []
    # Chapter-local document frequency downweights names and terms repeated everywhere.
    token_sets = [set(tokenize(scene["_body_for_compare"])) for scene in all_scenes]
    document_frequency = Counter(token for tokens in token_sets for token in tokens)
    document_count = max(1, len(token_sets))
    # Adjacent text comparison is chapter-local: chapter endings must not bleed
    # into the next chapter's opening scene.
    for i in range(1,len(all_scenes)):
        a,b = all_scenes[i-1],all_scenes[i]
        if a["chapter_index"] != b["chapter_index"]:
            continue
        metrics = overlap_metrics(a["_body_for_compare"],b["_body_for_compare"],
                                  document_frequency,document_count)
        ratio = metrics["combined_similarity"]
        if a["fingerprint"] == b["fingerprint"]:
            exact_duplicates.append({"left":a["scene_id"],"right":b["scene_id"],"type":"EXACT_SCENE_DUPLICATE"})
            b["flags"].append("EXACT_SCENE_DUPLICATE")
            b["status"] = "WARN"
        elif min(a["characters"],b["characters"]) >= 220 and ratio >= 0.52:
            repeat_warnings.append({"left":a["scene_id"],"right":b["scene_id"],
                                    "token_overlap":round(ratio,3),"similarity_metrics":metrics,
                                    "status":"REVIEW"})
            b["flags"].append("ADJACENT_SCENE_TEXT_OVERLAP")
            if b["status"] == "PASS": b["status"] = "REVIEW"
    # Non-adjacent pattern checks stay within chapters and skip the immediate
    # neighbor (already handled above). A distance of 2-5 scenes is examined.
    by_chapter = {}
    for scene in all_scenes:
        by_chapter.setdefault(scene["chapter_index"], []).append(scene)
    for chapter_index, chapter_scenes in by_chapter.items():
        found = nonadjacent_repeat_candidates(chapter_scenes, document_frequency,
                                              document_count)
        nonadjacent_repeat_warnings.extend(found)
        scene_by_id = {x["scene_id"]:x for x in chapter_scenes}
        for item in found:
            later = scene_by_id[item["right"]]
            if "NONADJACENT_SCENE_PATTERN_REPEAT" not in later["flags"]:
                later["flags"].append("NONADJACENT_SCENE_PATTERN_REPEAT")
            if later["status"] == "PASS":
                later["status"] = "REVIEW"
    # Chapter-local state-delta repeat screening; never joins separate chapters.
    state_delta_repeat_warnings = []
    by_chapter = {}
    for scene in all_scenes:
        scene["state_delta_fingerprint"] = state_delta_fingerprint(scene)
        by_chapter.setdefault(scene["chapter_index"], []).append(scene)
    for chapter_scenes in by_chapter.values():
        found = state_delta_repeat_candidates(chapter_scenes)
        state_delta_repeat_warnings.extend(found)
        scene_by_id = {x["scene_id"]: x for x in chapter_scenes}
        for item in found:
            later = scene_by_id[item["right"]]
            if item["flag"] not in later["flags"]:
                later["flags"].append(item["flag"])
            if later["status"] == "PASS":
                later["status"] = "REVIEW"
    # Experimental narrow transition-class screen; kept separate from lexical matches.
    information_progression_warnings = []
    for chapter_scenes in by_chapter.values():
        progression_inputs = [
            {**scene, "_body_for_compare": scene.get("_body_for_compare", scene.get("excerpt", ""))}
            for scene in chapter_scenes
        ]
        information_progression_warnings.extend(
            information_progression_candidates(progression_inputs)
        )
    information_atom_delta_warnings = []
    for chapter_scenes in by_chapter.values():
        information_atom_delta_warnings.extend(information_atom_delta_candidates(chapter_scenes))
    information_atom_coverage_rows = []
    for chapter_scenes in by_chapter.values():
        information_atom_coverage_rows.extend(information_atom_coverage(chapter_scenes))
    information_reinterpretation_warnings = []
    for chapter_scenes in by_chapter.values():
        candidates = information_reinterpretation_candidates(chapter_scenes)
        semantic_candidates = information_semantic_reinterpretation_candidates(chapter_scenes)
        known = {
            (item.get("left"), item.get("right"),
             item.get("evidence", {}).get("later_scene_quote", ""))
            for item in candidates
        }
        for item in semantic_candidates:
            key = (item.get("left"), item.get("right"),
                   item.get("evidence", {}).get("later_scene_quote", ""))
            if key not in known:
                candidates.append(item)
                known.add(key)
        information_reinterpretation_warnings.extend(
            information_reinterpretation_support(chapter_scenes, candidates)
        )
    normalized_state_delta_repeat_warnings = []
    for chapter_scenes in by_chapter.values():
        normalized_inputs = [
            {**scene, "excerpt": scene.get("_body_for_compare", scene.get("excerpt", ""))}
            for scene in chapter_scenes
        ]
        found = normalized_state_delta_repeat_candidates(normalized_inputs)
        normalized_state_delta_repeat_warnings.extend(found)
        scene_by_id = {x["scene_id"]: x for x in chapter_scenes}
        for item in found:
            later = scene_by_id[item["right"]]
            if item["flag"] not in later["flags"]:
                later["flags"].append(item["flag"])
            if later["status"] == "PASS":
                later["status"] = "REVIEW"
    # Same-role runs are also chapter-local; each chapter starts a fresh run.
    by_chapter = {}
    for scene in all_scenes:
        by_chapter.setdefault(scene["chapter_index"], []).append(scene)
    for chapter_index, chapter_scenes in by_chapter.items():
        run_start = 0
        while run_start < len(chapter_scenes):
            role = chapter_scenes[run_start]["primary_role_candidate"]
            run_end = run_start + 1
            while (run_end < len(chapter_scenes) and role != "undetermined"
                   and chapter_scenes[run_end]["primary_role_candidate"] == role):
                run_end += 1
            if role != "undetermined" and run_end-run_start >= 3:
                ids = [x["scene_id"] for x in chapter_scenes[run_start:run_end]]
                role_runs.append({"chapter_index":chapter_index,"role_candidate":role,
                                  "scene_ids":ids,"status":"REVIEW"})
                for scene in chapter_scenes[run_start:run_end]:
                    scene["flags"].append("THREE_PLUS_SCENES_SAME_ROLE_CANDIDATE")
                    if scene["status"] == "PASS": scene["status"] = "REVIEW"
            run_start = run_end
    for s in all_scenes: s.pop("_body_for_compare",None)
    counts = Counter(s["status"] for s in all_scenes)
    cross_paragraph_identity = audit_cross_paragraph_identity_stability(text)
    identity_attribute_conflicts = audit_identity_attribute_conflicts(text)
    cross_paragraph_status_counts = Counter(x["status"] for x in cross_paragraph_identity["boundaries"])
    all_calendar_anchors = [
        item for scene in all_scenes
        for item in scene["prohibition_violation"].get("calendar_anchor_timeline", [])
    ]
    all_temporal_checks = [
        item
        for scene in all_scenes
        for rule in scene["prohibition_violation"].get("prohibitions", [])
        for item in rule.get("temporal_checks", [])
    ]
    return {
        "engine":"SAE","version":VERSION,"mode":"heuristic_screening_not_literary_scoring",
        "analysis_backend":backend_info(),
        "summary":{"chapters":len(chapters),"scenes":len(all_scenes),"status_counts":dict(counts),
                   "repeat_warnings":len(repeat_warnings),
                   "nonadjacent_repeat_warnings":len(nonadjacent_repeat_warnings),
                   "exact_duplicates":len(exact_duplicates),
                   "same_role_runs":len(role_runs),
                   "state_delta_repeat_warnings":len(state_delta_repeat_warnings),
                   "normalized_state_delta_repeat_warnings":len(normalized_state_delta_repeat_warnings),
                   "information_progression_candidates":len(information_progression_warnings),
                   "information_atom_delta_candidates":len(information_atom_delta_warnings),
                   "information_atom_coverage_rows":len(information_atom_coverage_rows),
                   "information_atom_covered":sum(x["coverage_status"] == "COVERED" for x in information_atom_coverage_rows),
                   "information_atom_partial":sum(x["coverage_status"] == "PARTIAL" for x in information_atom_coverage_rows),
                   "information_atom_new":sum(x["coverage_status"] == "NEW" for x in information_atom_coverage_rows),
                   "information_value_type_counts":dict(Counter(x["information_value_type"] for x in information_atom_coverage_rows)),
                   "information_reinterpretation_candidates":len(information_reinterpretation_warnings),
                   "information_reinterpretation_early_anchor_found":sum(x.get("retroactive_support_status") == "EARLY_ANCHOR_FOUND" for x in information_reinterpretation_warnings),
                   "information_reinterpretation_no_anchor_detected":sum(x.get("retroactive_support_status") == "NO_EARLY_ANCHOR_DETECTED" for x in information_reinterpretation_warnings),
                   "information_reinterpretation_insufficient_evidence":sum(x.get("retroactive_support_status") == "INSUFFICIENT_EVIDENCE" for x in information_reinterpretation_warnings),
                   "information_reinterpretation_directional_cue_found":sum(x.get("directional_support_status") == "DIRECTIONAL_CUE_FOUND" for x in information_reinterpretation_warnings),
                   "information_reinterpretation_anchor_only_no_direction":sum(x.get("directional_support_status") == "ANCHOR_ONLY_NO_DIRECTION" for x in information_reinterpretation_warnings),
                   "information_reinterpretation_no_anchor_or_direction":sum(x.get("directional_support_status") == "NO_ANCHOR_OR_DIRECTION" for x in information_reinterpretation_warnings),
                   "information_semantic_reinterpretation_candidates":sum(x.get("flag") == "POSSIBLE_SEMANTIC_INFORMATION_REINTERPRETATION" for x in information_reinterpretation_warnings),
                   "cross_paragraph_identity_boundaries":cross_paragraph_identity["boundary_count"],
                   "cross_paragraph_identity_review_candidates":sum(v for k,v in cross_paragraph_status_counts.items() if k.startswith("UNRESOLVED_")),
"identity_attribute_conflict_candidates":identity_attribute_conflicts["conflict_count"],
                    "state_change_counterevidence_candidates":sum(x["state_change_counterevidence"]["candidate_count"] for x in all_scenes),
                    "state_change_later_reversal_candidates":sum(x["state_change_counterevidence"]["later_reversal_candidate_count"] for x in all_scenes),
                   "state_change_effectiveness_rows":sum(x["state_change_effectiveness"]["candidate_count"] for x in all_scenes),
                   "state_change_effectiveness_unverified":sum(row["status"] == "CHANGE_WITHOUT_LATER_TRACE_UNVERIFIED" for x in all_scenes for row in x["state_change_effectiveness"]["changes"]),
                   "state_change_effectiveness_reversed":sum(row["status"] == "REVERSED_BY_LATER_COUNTEREVIDENCE_CANDIDATE" for x in all_scenes for row in x["state_change_effectiveness"]["changes"]),
                   "state_change_effectiveness_restored":sum(row["status"] == "TEMPORARY_REVERSAL_THEN_RESTORATION_CANDIDATE" for x in all_scenes for row in x["state_change_effectiveness"]["changes"]), "resource_realization_claims":sum(x["resource_realization"]["candidate_count"] for x in all_scenes), "resource_realization_success_candidates":sum(row["status"] == "OBSERVABLE_SUCCESS_CANDIDATE" for x in all_scenes for row in x["resource_realization"]["claims"]), "resource_realization_blocked_candidates":sum(row["status"] == "OPERATION_BLOCKED_CANDIDATE" for x in all_scenes for row in x["resource_realization"]["claims"]), "resource_realization_unverified":sum(row["status"] == "CLAIM_WITHOUT_OPERATIONAL_TRACE" for x in all_scenes for row in x["resource_realization"]["claims"]), "scene_commitments":sum(x["commitment_fulfillment"]["candidate_count"] for x in all_scenes), "commitment_fulfillment_event_candidates":sum(row["status"] == "FULFILLMENT_EVENT_CANDIDATE" for x in all_scenes for row in x["commitment_fulfillment"]["commitments"]), "commitment_explicit_breach_candidates":sum(row["status"] == "EXPLICIT_BREACH_CANDIDATE" for x in all_scenes for row in x["commitment_fulfillment"]["commitments"]), "commitment_without_later_evidence":sum(row["status"] == "COMMITMENT_WITHOUT_LATER_EVIDENCE" for x in all_scenes for row in x["commitment_fulfillment"]["commitments"]), "calendar_anchor_declarations":len(all_calendar_anchors),
                    "calendar_anchor_conflicts":sum(item["state_after_declaration"] == "CONFLICT" for item in all_calendar_anchors),
                    "calendar_anchor_invalid":sum(item["state_after_declaration"] == "INVALID" for item in all_calendar_anchors),
                    "calendar_anchor_corrections":sum(item["is_correction"] for item in all_calendar_anchors),
                    "temporal_scope_checks":len(all_temporal_checks),
                    "temporal_scope_unresolved":sum(item["temporal_status"] == "TEMPORAL_SCOPE_UNRESOLVED" for item in all_temporal_checks),
                    "temporal_scope_outside":sum(item["temporal_status"] == "TEMPORAL_SCOPE_OUTSIDE" for item in all_temporal_checks),
                    "scene_prohibitions":sum(x["prohibition_violation"]["candidate_count"] for x in all_scenes), "prohibition_violation_events":sum(row["status"] == "PROHIBITION_VIOLATION_EVENT_CANDIDATE" for x in all_scenes for row in x["prohibition_violation"]["prohibitions"]), "prohibition_coerced_events":sum(row["status"] == "PROHIBITION_ACT_COERCED_CANDIDATE" for x in all_scenes for row in x["prohibition_violation"]["prohibitions"]), "prohibition_unverified":sum(row["status"] == "PROHIBITION_WITHOUT_LATER_EVIDENCE" for x in all_scenes for row in x["prohibition_violation"]["prohibitions"]), "conditional_prohibition_rules":sum(row.get("exception_condition") is not None for x in all_scenes for row in x["prohibition_violation"]["prohibitions"]), "conditional_prohibition_multi_condition_rules":sum((row.get("exception_condition") or {}).get("condition_count", 0) > 1 for x in all_scenes for row in x["prohibition_violation"]["prohibitions"]), "conditional_prohibition_and_rules":sum((row.get("exception_condition") or {}).get("operator") == "AND" for x in all_scenes for row in x["prohibition_violation"]["prohibitions"]), "conditional_prohibition_or_rules":sum((row.get("exception_condition") or {}).get("operator") == "OR" for x in all_scenes for row in x["prohibition_violation"]["prohibitions"]), "prohibition_exceptions_applied":sum(row["status"] == "EXCEPTION_APPLIES_CANDIDATE" for x in all_scenes for row in x["prohibition_violation"]["prohibitions"]), "conditional_prohibition_unresolved":sum(row["status"] == "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE" for x in all_scenes for row in x["prohibition_violation"]["prohibitions"]), "exception_condition_met_evidence":sum(event["status"] == "EXCEPTION_CONDITION_MET_CANDIDATE" for x in all_scenes for row in x["prohibition_violation"]["prohibitions"] for event in row.get("exception_condition_timeline", [])), "exception_condition_not_met_evidence":sum(event["status"] == "EXCEPTION_CONDITION_NOT_MET_CANDIDATE" for x in all_scenes for row in x["prohibition_violation"]["prohibitions"] for event in row.get("exception_condition_timeline", []))},
        "chapters":chapters,"scenes":all_scenes,"repeat_warnings":repeat_warnings,
        "nonadjacent_repeat_warnings":nonadjacent_repeat_warnings,
        "state_delta_repeat_warnings":state_delta_repeat_warnings,
        "normalized_state_delta_repeat_warnings":normalized_state_delta_repeat_warnings,
        "information_progression_candidates":information_progression_warnings,
        "information_atom_delta_candidates":information_atom_delta_warnings,
        "information_atom_coverage":information_atom_coverage_rows,
        "information_reinterpretation_candidates":information_reinterpretation_warnings,
        "cross_paragraph_identity_audit":cross_paragraph_identity,
        "identity_attribute_conflict_audit":identity_attribute_conflicts,
        "exact_duplicates":exact_duplicates,"same_role_runs":role_runs,
        "limitations":["词典命中只是候选信号，不代表真正产生文学效果。",
                       "场景角色和推进弧线由词项位置推测，不是语义理解。",
                       "未标记的场景边界可能无法准确识别；低置信度场景不得视为通过。",
                       "同类场景连续出现只是疲劳候选，不代表必然重复或无聊。",
                       "状态变化只提取明确转变词句；隐含变化可能漏检，词面命中也需要人工核对。",
                       "状态变化类型归一化只覆盖少量窄规则；同类候选不证明两场给读者带来相同信息，必须复核原文。",
                       "信息原子账只登记显式关系词两侧的原文片段；对象、关系和值均为词面候选，不是实体消歧或语义事实解析。",
                       "信息价值类型只按显式关系词和范围词分类；新对象/属性/关系/因果/身份/范围均是候选，不代表文学价值或剧情进步。",
                       "信息反向审计只识别显式重新解释词和前场信息原子的词面主体匹配；不证明读者此前形成了某种理解，也不证明新解释真实成立。",
                       "程序不判断张力、情绪感染力、人物魅力或读者是否想继续读。",
                       "跨段人物身份审计只显示相邻换行段的显式称谓/别名线索；代词不会跨段自动消解，也不自动合并人物。",
"身份属性冲突审计只比较相邻段中同一明确称谓对应的少数固定字段；冲突只是复核候选，不自动判定身份、合并人物或改变场景状态。",
                        "场景内反证审计只检查原状态变化之后的同场景段落、少量维度专属反向词和共享词面锚点；候选不推翻原变化、不改变场景状态。",
                       "承诺履行账只核对明确承诺词、有限动作类别及同场景后续对象线索；无后续证据只代表未核验，不能推断违约。",
                       "承诺人/执行人身份未被完整消歧；词面对象匹配只产生人工复核候选，不证明履行因果或承诺已完成。",
                       "禁止行为账只核对明确禁令、少量行为类别和同场景同目标证据；未出现违反证据不代表已经证明守规。",
                       "条件例外目前只解析明确的“除非……否则……”及句尾“……，除非……”结构；只在同场景且条件证据先于被禁止行为时考虑例外。",
                       "条件主体必须有明确相同词面锚点；条件未决时不报告确定违反，条件在行为之后才成立也不追溯豁免。",
                       "被迫行为保留为单独候选状态；尝试、受阻、否定、假设与未来计划不会直接算作已完成违反。",
                       "本报告不是小说总分，也不能替代独立盲读。"]}

def markdown_report(report):
    s = report["summary"]
    lines = [
        "# SAE 场景引力审计报告", "",
        f"- 版本：{report['version']}",
        f"- 分析后端：分词={report.get('analysis_backend',{}).get('tokenizer')}；相似度={report.get('analysis_backend',{}).get('fuzzy_matcher')}；专有词典={report.get('analysis_backend',{}).get('user_dictionary_loaded',False)}",
        f"- 章节：{s['chapters']}；场景：{s['scenes']}",
        f"- PASS：{s['status_counts'].get('PASS',0)} / WARN：{s['status_counts'].get('WARN',0)} / REVIEW：{s['status_counts'].get('REVIEW',0)}",
        f"- 相邻重复候选：{s.get('repeat_warnings',0)}；非相邻重复候选：{s.get('nonadjacent_repeat_warnings',0)}；状态增量重复候选：{s.get('state_delta_repeat_warnings',0)}；完全重复：{s.get('exact_duplicates',0)}；连续同类场景：{s.get('same_role_runs',0)}",
        f"- 跨表达语义关联候选：{s.get('information_semantic_reinterpretation_candidates',0)}",
        f"- 场景内承诺候选：{s.get('scene_commitments',0)}；履行事件候选：{s.get('commitment_fulfillment_event_candidates',0)}；明确违约候选：{s.get('commitment_explicit_breach_candidates',0)}；没有后续证据（未核验）：{s.get('commitment_without_later_evidence',0)}",
        f"- 场景内禁止行为候选：{s.get('scene_prohibitions',0)}；违反行为候选：{s.get('prohibition_violation_events',0)}；被迫行为候选：{s.get('prohibition_coerced_events',0)}；没有后续证据（未核验）：{s.get('prohibition_unverified',0)}",
        f"- 条件例外规则：{s.get('conditional_prohibition_rules',0)}；例外已满足候选：{s.get('prohibition_exceptions_applied',0)}；条件未决行动：{s.get('conditional_prohibition_unresolved',0)}；条件成立/不成立证据：{s.get('exception_condition_met_evidence',0)}/{s.get('exception_condition_not_met_evidence',0)}", "",
        f"- 日期锚点：{s.get('calendar_anchor_declarations',0)} 项；冲突声明：{s.get('calendar_anchor_conflicts',0)}；无效声明：{s.get('calendar_anchor_invalid',0)}；更正：{s.get('calendar_anchor_corrections',0)}；时间核验：{s.get('temporal_scope_checks',0)} 项（未决={s.get('temporal_scope_unresolved',0)}，超界={s.get('temporal_scope_outside',0)})", "",
        "> 跨表达语义关联需概念类型与上下文显式指代共同支持；未检出不等于线索不存在。", "",
        "> 本报告是正文结构筛查，不是文学评分。", ""
    ]
    for x in report["scenes"]:
        arc = x.get("arc_signals", {})
        lines += [
            f"## {x['scene_id']} [{x['status']}]", "",
            f"- 边界置信度：{x['boundary_confidence']}；边界证据：{x['boundary_evidence'].get('cue','无')}；字数（去空白字符）：{x['characters']}；段落：{x['paragraphs']}",
            f"- 主要场景功能候选：{x.get('primary_role_candidate','未识别')}；其他候选：{', '.join(x.get('role_candidates',[])) or '无'}",
            f"- 价值候选：{', '.join(x['value_candidates']) or '未检测到'}",
            f"- 明确状态变化：{', '.join(x.get('state_change_dimensions',[])) or '未检测到（不等于剧情没有变化）'}",
            f"- 同场景后续反证候选：{x.get('state_change_counterevidence',{}).get('candidate_count',0)}（只供复核，不自动推翻原变化）",
            f"- 状态变化有效性证据：{x.get('state_change_effectiveness',{}).get('candidate_count',0)} 条；未见后续轨迹={sum(row['status'] == 'CHANGE_WITHOUT_LATER_TRACE_UNVERIFIED' for row in x.get('state_change_effectiveness',{}).get('changes',[]))}；反向候选={sum(row['status'] == 'REVERSED_BY_LATER_COUNTEREVIDENCE_CANDIDATE' for row in x.get('state_change_effectiveness',{}).get('changes',[]))}；恢复候选={sum(row['status'] == 'TEMPORARY_REVERSAL_THEN_RESTORATION_CANDIDATE' for row in x.get('state_change_effectiveness',{}).get('changes',[]))}",
            f"- 后续行为佐证维度：{', '.join(k for k, hits in x.get('state_change_followthrough',{}).items() if any(h['corroborated'] for h in hits)) or '未检测到（不等于变化无效）'}",
            f"- 推进信号：前段压力={arc.get('early_pressure_detected',False)}；中段行动={arc.get('middle_action_detected',False)}；后段变化={arc.get('late_change_signal_detected',False)}；信号集中度={arc.get('signal_concentration',0)}",
            f"- 风险：{', '.join(x['flags']) or '无'}", "",
            "**正文摘录**", "", x["excerpt"].replace("\n"," "), ""
        ]
        prohibition_audit = x.get("prohibition_violation", {})
        anchor_timeline = prohibition_audit.get("calendar_anchor_timeline", [])
        if anchor_timeline:
            lines += ["**日期锚点时间线（仅按正文显式声明）**", ""]
            for anchor in anchor_timeline:
                date_label = anchor.get("declared_date") or "无效日期"
                effective = anchor.get("effective_date") or "未解析"
                correction_label = "；明确更正" if anchor.get("is_correction") else ""
                conflict_label = (
                    "；冲突日期=" + "、".join(anchor.get("conflicting_dates", []))
                    if anchor.get("conflicting_dates") else ""
                )
                reason_label = "；原因=" + anchor["reason"] if anchor.get("reason") else ""
                lines.append(
                    f"- 顺序 {anchor['event_order']}；第 {anchor['paragraph']} 段/分句 {anchor['clause']}；"
                    f"声明={date_label}；声明后状态={anchor['state_after_declaration']}；"
                    f"当前有效日期={effective}{correction_label}{conflict_label}{reason_label}；"
                    f"原文：「{anchor['quote']}」"
                )
                correction = anchor.get("correction_record")
                if correction:
                    superseded = "、".join(
                        item.get("date_iso") or "无效日期"
                        for item in correction.get("superseded", [])
                    ) or "无"
                    lines.append(
                        f"  - 更正记录：替换此前日期={superseded}；新日期="
                        f"{correction.get('replacement_date') or '无效日期'}"
                    )
            lines.append("")
        for prohibition in prohibition_audit.get("prohibitions", []):
            for check in prohibition.get("temporal_checks", []):
                detail = check.get("temporal_scope_detail") or {}
                reason = check.get("reason") or "无"
                anchor_status = check.get("calendar_anchor_status") or "MISSING"
                anchor_date = check.get("calendar_anchor_date") or "未解析"
                lines.append(
                    f"- 日期条件核验（禁令第 {prohibition['prohibition_paragraph']} 段；"
                    f"证据第 {check['paragraph']} 段/分句 {check['clause']}）："
                    f"{check['temporal_status']}；范围={check.get('scope_text') or '无'}；"
                    f"锚点状态={anchor_status}；锚点日期={anchor_date}；原因={reason}；"
                    f"事件日期={ '、'.join(detail.get('evidence_dates', [])) or '未识别' }；"
                    f"原文：「{check['quote']}」"
                )
            lines.append("")
        for claim in x.get("resource_realization", {}).get("claims", []):
            lines.append(f"- 资源/权限宣称（第 {claim['claim_paragraph']} 段）：{claim['status']}；原文：「{claim['claim_quote']}」")
            operational = claim.get("operational_evidence")
            if operational:
                lines.append(f"  - 后续操作（第 {operational['paragraph']} 段）：{operational['status']}；操作：「{operational['operation_quote']}」；结果：「{operational['outcome_quote']}」；绑定={operational['binding_strength']}")
        for commitment in x.get("commitment_fulfillment", {}).get("commitments", []):
            lines.append(f"- 场景内承诺（第 {commitment['commitment_paragraph']} 段）：{commitment['status']}；动作={commitment.get('commitment_action_class') or '未分类'}；承诺原文：「{commitment['commitment_quote']}」")
            for event in commitment.get("later_evidence", []):
                lines.append(f"  - 后续证据（第 {event['paragraph']} 段）：{event['status']}；触发={event.get('trigger') or event.get('action_trigger')}；对象绑定={event['binding_strength']}；原文：「{event['quote']}」")
            lines.append("  - 承诺人/执行人身份未自动确认；仅为同场景人工复核候选，不自动判定兑现或违约。")
        for prohibition in x.get("prohibition_violation", {}).get("prohibitions", []):
            lines.append(f"- 场景内禁止行为（第 {prohibition['prohibition_paragraph']} 段）：{prohibition['status']}；类型={prohibition['action_class']}；规则={prohibition['prohibition_trigger']}；原文：「{prohibition['prohibition_quote']}」")
            condition = prohibition.get("exception_condition")
            if condition:
                lines.append(f"  - 条件例外：{condition.get('text') or '未解析'}；解析={condition.get('parse_status')}；行为主体锚点={condition.get('actor_anchor') or '未识别'}")
                for condition_event in prohibition.get("exception_condition_timeline", []):
                    lines.append(f"    - 条件证据（第 {condition_event['paragraph']} 段）：{condition_event['status']}；原文：「{condition_event['quote']}」")
            for event in prohibition.get("later_evidence", []):
                lines.append(f"  - 后续行为（第 {event['paragraph']} 段）：{event['status']}；动作={event['trigger']}；目标绑定={event['binding_strength']}；共同目标={ '、'.join(event['shared_target_tokens']) or '精确编号绑定' }；原文：「{event['quote']}」")
            lines.append("  - 行为人身份、主观故意与规则适用范围未自动确认；只供人工复核，不自动判定违规或守规。")
        for candidate in x.get("state_change_counterevidence", {}).get("candidates", []):
            lines.append(f"- 反证候选（{candidate['dimension']}）：原段 {candidate['original_paragraph']}「{candidate['original_quote']}」；后段 {candidate['counterevidence_paragraph']}「{candidate['counterevidence_quote']}」")
            lines.append("  - 反向触发=" + candidate["counterevidence_trigger"] + "；共同锚点=" + "、".join(candidate["shared_anchors"]) + "；原变化保留；不自动撤销或改变场景状态")
            later = candidate.get("later_reversal_candidate")
            if later:
                lines.append(f"  - 后续恢复候选：第 {later['paragraph']} 段「{later['quote']}」；触发={later['trigger']}；仍需人工复核，不自动抵消反证")
        for kind, items in x["evidence"].items():
            if items:
                lines.append(f"- {kind}证据：" + " / ".join(i["quote"].replace("\n"," ") for i in items))
        lines.append("")
    attribute_audit = report.get("identity_attribute_conflict_audit", {})
    if attribute_audit.get("comparisons"):
        lines += ["## 固定身份属性冲突候选（保守审计）", "",
                  f"- 对照记录：{attribute_audit.get('comparison_count', 0)}；冲突候选：{attribute_audit.get('conflict_count', 0)}",
                  "- 仅比较相邻段落中完全相同的人物称谓和明确固定字段；职务变化、事件角色变化、别名推断均不作为冲突依据。", ""]
        for item in attribute_audit["comparisons"]:
            lines.append(f"- 段落 {item['paragraph_pair'][0]} → {item['paragraph_pair'][1]}；人物={item['person_surface']}；状态={item['status']}")
            for comparison in item["comparisons"]:
                lines.append(f"  - {comparison['field']}：前段={ '、'.join(comparison['left_values']) }；后段={ '、'.join(comparison['right_values']) }")
        lines.append("")
    identity_audit = report.get("cross_paragraph_identity_audit", {})
    if identity_audit.get("boundaries"):
        lines += ["## 跨段人物身份稳定性（保守候选）", "",
                  f"- 相邻段落边界：{identity_audit.get('boundary_count', 0)}；未决候选：{s.get('cross_paragraph_identity_review_candidates', 0)}",
                  "- 该项只报告显式称谓/别名证据；跨段代词不自动消解，不自动合并人物。", ""]
        for item in identity_audit["boundaries"]:
            lines.append(
                f"- 段落 {item['paragraph_pair'][0]} → {item['paragraph_pair'][1]}：{item['status']}；"
                f"前段人物={ '、'.join(item['left_names']) or '无' }；"
                f"后段人物={ '、'.join(item['right_names']) or '无' }；"
                f"代词={ '、'.join(item['pronouns']) or '无' }"
            )
            if item["explicit_alias_links"]:
                lines.append("  - 显式别名候选：" + "；".join(" / ".join(pair) for pair in item["explicit_alias_links"]))
        lines.append("")
    if report.get("nonadjacent_repeat_warnings"):
        lines += ["## 非相邻场景重复候选（仅供复核）", ""]
        for item in report["nonadjacent_repeat_warnings"]:
            lines.append(
                f"- {item['left']} ↔ {item['right']}；中间隔 {item['intervening_scenes']} 场；"
                f"相似度 {item['similarity']}；共同功能={', '.join(item['shared_role_candidates']) or '无'}；"
                f"共同价值信号={', '.join(item['shared_value_candidates']) or '无'}"
            )
            lines.append(f"  - 共同词项：{', '.join(item['shared_terms']) or '无'}")
            lines.append("  - 左场景：" + item["evidence"]["left_excerpt"].replace("\n", " "))
            lines.append("  - 右场景：" + item["evidence"]["right_excerpt"].replace("\n", " "))
        lines.append("")
    if report.get("state_delta_repeat_warnings"):
        lines += ["## 状态增量重复候选（仅供复核）", ""]
        for item in report["state_delta_repeat_warnings"]:
            lines.append(
                f"- {item['left']} ↔ {item['right']}；中间隔 {item['intervening_scenes']} 场；"
                f"共同维度={', '.join(item['shared_dimensions'])}；锚点={', '.join(item['shared_anchors'])}"
            )
            lines.append(f"  - 变化触发：{item['left_trigger']} ↔ {item['right_trigger']}；匹配维度={item['matched_dimension']}")
            lines.append("  - 左侧变化：" + item["evidence"]["left_change_quote"].replace("\n", " "))
            lines.append("  - 右侧变化：" + item["evidence"]["right_change_quote"].replace("\n", " "))
        lines.append("")
    if report.get("information_progression_candidates"):
        lines += ["## 信息递进候选（不计入重复警告，仅供复核）", ""]
        for item in report["information_progression_candidates"]:
            lines.append(
                f"- {item['left']} → {item['right']}；递进线索={item['progression_cue']}；"
                f"共享锚点={ '、'.join(item['shared_anchors']) }；新增细节={ '、'.join(item['new_later_anchors']) }"
            )
            lines.append("  - 前场信息：" + item["evidence"]["left_change_quote"].replace("\\n", " "))
            lines.append("  - 后场信息：" + item["evidence"]["right_change_quote"].replace("\\n", " "))
        lines.append("")
    if report.get("information_atom_coverage"):
        rows = report["information_atom_coverage"]
        lines += ["## 读者信息覆盖估算（词面候选）", ""]
        lines.append(
            f"- 已覆盖：{s.get('information_atom_covered', 0)}；部分新增："
            f"{s.get('information_atom_partial', 0)}；新信息候选：{s.get('information_atom_new', 0)}"
        )
        for item in rows:
            lines.append(
                f"- [{item['coverage_status']}] [{item['information_value_type']}] {item['scene_id']}；对象={item['subject']}；"
                f"关系={item['relation']}；值={item['value']}；覆盖比例={item['coverage_ratio']:.0%}"
            )
            if item["prior_scene_ids"]:
                lines.append(
                    "  - 对照前场：" + "、".join(item["prior_scene_ids"]) +
                    "；此前值=" + "、".join(item["prior_values"])
                )
            if item["new_value_anchors"]:
                lines.append("  - 新增词面片段：" + "、".join(item["new_value_anchors"]))
            lines.append("  - 原文：" + item["evidence"].replace("\n", " "))
        lines.append("")
    if report.get("information_reinterpretation_candidates"):
        lines += ["## 信息反向解释候选（显式线索，仅供复核）", ""]
        for item in report["information_reinterpretation_candidates"]:
            lines.append("- " + item["left"] + " → " + item["right"] + "；关系=" + item["relation"] + "；触发线索=" + item["reframing_cue"] + "；主体重合=" + "、".join(item["subject_overlap"]))
            lines.append("  - 前场信息：" + item["evidence"]["earlier_scene_quote"])
            lines.append("  - 后场重解释：" + item["evidence"]["later_scene_quote"])
            lines.append("  - 前文锚点核验：" + item.get("retroactive_support_status", "INSUFFICIENT_EVIDENCE"))
            lines.append("  - 线索方向性核验：" + item.get("directional_support_status", "INSUFFICIENT_EVIDENCE"))
            lines.append("  - 锚点提取方式：" + item.get("support_anchor_extractor", "phrase_anchors_stdlib"))
            if item.get("semantic_support_status"):
                lines.append("  - 跨表达语义关联：" + item["semantic_support_status"] +
                             "；后端=" + item.get("semantic_support_backend", "concept_bridge_only") +
                             "；依据=" + item.get("semantic_support_basis", ""))
                for match in item.get("semantic_support_matches", [])[:3]:
                    score = match.get("similarity")
                    score_text = ("；相似度=" + str(score)) if score is not None else ""
                    lines.append("  - 语义候选证据（" + match["scene_id"] + score_text + "）：" + match["quote"])
                    relation = match.get("context_relation", {}).get("identity_event_relation", {})
                    if relation:
                        lines.append("  - 上下文关系候选：" + relation.get("relation", "unresolved") +
                                     "；判定依据=" + relation.get("decision_reason", "") +
                                     "；共享事件动作=" + "、".join(relation.get("shared_event_actions", [])))
                        pronoun = relation.get("pronoun_resolution", {})
                        if pronoun:
                            lines.append("  - 局部代词指代：" + pronoun.get("status", "未检出") +
                                         "；候选=" + "、".join("/".join(x.get("names", [])) for x in pronoun.get("candidates", [])) +
                                         "；证据窗口=" + pronoun.get("evidence_window", ""))
            if item.get("directional_cue_spans"):
                lines.append("  - 附近疑点线索：" + "、".join(item["directional_cue_spans"]))
            for support in item.get("directional_supporting_quotes", [])[:4]:
                lines.append("  - 方向性证据（" + support["scene_id"] + "，" + support["proximity"] + "）：" + support["quote"].replace("\\n", " "))
            if item.get("supporting_anchor_spans"):
                lines.append("  - 检出的前文锚点：" + "、".join(item["supporting_anchor_spans"]))
            for support in item.get("supporting_quotes", [])[:4]:
                lines.append("  - 支撑片段（" + support["scene_id"] + "）：" + support["quote"].replace("\\n", " "))
            lines.append("  - 注意：未检出锚点不等于反转无效；该检查仅为同章前文词面匹配。")
        lines.append("")
    if report.get("information_atom_delta_candidates"):
        lines += ["## 信息原子增量候选（词面片段，仅供复核）", ""]
        for item in report["information_atom_delta_candidates"]:
            lines.append(
                f"- {item['left']} → {item['right']}；对象片段重合={'、'.join(item['subject_overlap'])}；"
                f"关系={item['relation']}；前值={item['earlier_value']}；后值={item['later_value']}"
            )
            lines.append("  - 新增值锚点：" + "、".join(item["new_value_anchors"]))
            lines.append("  - 前场原文：" + item["evidence"]["left_atom"].replace("\\n", " "))
            lines.append("  - 后场原文：" + item["evidence"]["right_atom"].replace("\\n", " "))
        lines.append("")
    if report.get("normalized_state_delta_repeat_warnings"):
        lines += ["## 状态变化类型归一化重复候选（实验性，仅供复核）", ""]
        for item in report["normalized_state_delta_repeat_warnings"]:
            classes = "、".join(x["class"] for x in item["matched_transition_classes"])
            lines.append(
                f"- {item['left']} ↔ {item['right']}；中间隔 {item['intervening_scenes']} 场；"
                f"共同窄类别={classes}"
            )
            lines.append("  - 左场景：" + item["evidence"]["left_scene_excerpt"].replace("\n", " ")[:300])
            lines.append("  - 右场景：" + item["evidence"]["right_scene_excerpt"].replace("\n", " ")[:300])
        lines.append("")
    if report.get("same_role_runs"):
        lines += ["## 连续同类场景候选", ""]
        for run in report["same_role_runs"]:
            lines.append(f"- {run['role_candidate']}：{'、'.join(run['scene_ids'])}")
        lines.append("")
    lines += ["## 局限", ""] + [f"- {x}" for x in report["limitations"]]
    return "\n".join(lines)

def main():
    ap = argparse.ArgumentParser(description="SAE v1.18.0 场景引力正文审计（可选增强）")
    ap.add_argument("novel", help="小说 TXT 文件")
    ap.add_argument("--user-dict", help="可选：项目专有名词词典（jieba词典格式）")
    ap.add_argument("--json-out", default="sae-report.json")
    ap.add_argument("--md-out", default="sae-report.md")
    args = ap.parse_args()
    if args.user_dict:
        if load_user_dictionary(args.user_dict):
            print(f"已加载专有名词词典：{args.user_dict}")
        else:
            print("提示：未安装 jieba，专有名词词典未加载；将使用基础分词。")
    report = audit_text(read_text(Path(args.novel)))
    Path(args.json_out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(args.md_out).write_text(markdown_report(report), encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    print(f"报告已写入：{args.json_out}；{args.md_out}")

if __name__ == "__main__": main()
