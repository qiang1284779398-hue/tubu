# -*- coding: utf-8 -*-
"""Optional local semantic matching for earlier-clue candidates.

No network calls are made. A SentenceTransformer model is loaded only when
SAE_SEMANTIC_MODEL points to a model already present on disk/cache.
"""
import math
import os
import re

_ENCODER = None
_ENCODER_ATTEMPTED = False
_ENCODER_STATUS = "disabled"

_CONCEPT_PATTERNS = {
    "time_discrepancy": re.compile(
        r"钟表.{0,8}(?:慢|快)|时钟.{0,8}(?:慢|快)|"
        r"(?:慢|快).{0,8}(?:钟表|时钟|分钟|秒)|"
        r"监控时间.{0,8}(?:修改|调整|篡改|异常|不一致|对不上)|"
        r"时间.{0,8}(?:修改|篡改|不一致|对不上|异常)|校时异常|时差异常"
    ),
    "record_tampering": re.compile(
        r"(?:记录|日志|档案|数据|文件|报告).{0,8}(?:篡改|伪造|删除|删改|替换|修改|不一致)|"
        r"(?:篡改|伪造|删除|删改|替换|修改).{0,8}(?:记录|日志|档案|数据|文件|报告)"
    ),
    "identity_mismatch": re.compile(
        r"冒名|冒用|冒名顶替|假身份|身份不符|身份被盗|指纹不符|声纹不符|人脸识别失败|"
        r"不是.{0,4}本人|他人登录|账号.{0,6}(?:盗用|冒用)|(?:盗用|冒用).{0,8}账号"
    ),
    "location_discrepancy": re.compile(
        r"位置.{0,8}(?:异常|漂移|不符|对不上)|定位.{0,8}(?:漂移|异常|不符)|"
        r"坐标不符|地点.{0,8}(?:不符|不一致|对不上)|不在现场|现场.{0,6}(?:无人|没人)|"
        r"门禁记录.{0,8}(?:异常|不一致|对不上)|"
        r"监控画面.{0,8}(?:地点|位置).{0,8}(?:不符|不一致)"
    ),
    "source_mismatch": re.compile(
        r"来源不明|来源不符|来源.{0,8}(?:不明|伪造|篡改|错误)|并非.{0,8}来源|"
        r"实际来源|真正来源|真实发件|发件服务器|发件地址|发送源"
    ),
}


def _load_local_encoder():
    global _ENCODER, _ENCODER_ATTEMPTED, _ENCODER_STATUS
    if _ENCODER_ATTEMPTED:
        return _ENCODER, _ENCODER_STATUS
    _ENCODER_ATTEMPTED = True
    model_path = os.environ.get("SAE_SEMANTIC_MODEL", "").strip()
    if not model_path:
        _ENCODER_STATUS = "disabled_no_model_path"
        return None, _ENCODER_STATUS
    if os.environ.get("SAE_DISABLE_OPTIONAL") == "1":
        _ENCODER_STATUS = "disabled_by_environment"
        return None, _ENCODER_STATUS
    try:
        from sentence_transformers import SentenceTransformer
        _ENCODER = SentenceTransformer(model_path, device="cpu", local_files_only=True)
        _ENCODER_STATUS = "sentence_transformers_local"
    except ImportError:
        _ENCODER_STATUS = "dependency_missing"
    except Exception as exc:
        _ENCODER_STATUS = "model_unavailable:" + type(exc).__name__
    return _ENCODER, _ENCODER_STATUS


def _concepts(text):
    text = str(text or "")
    found = []
    for name, pattern in _CONCEPT_PATTERNS.items():
        if not pattern.search(text):
            continue
        # Suppress common homographs that are not evidence tampering or
        # identity fraud in context (e.g. typography edits, actors/substitutes).
        if name == "record_tampering":
            has_integrity_cue = re.search(
                r"篡改|伪造|删除|删改|替换|造假|涂改|不一致", text
            )
            if re.search(r"格式|字体|排版|字号", text) and not has_integrity_cue:
                continue
        if name == "identity_mismatch":
            if re.search(r"演员|出演|替身|舞台|表演", text) and not re.search(
                r"门禁|账号|登录|指纹|声纹|人脸|证件|身份|刷卡", text
            ):
                continue
        found.append(name)
    return sorted(found)


def _cosine(left, right):
    left = left.tolist() if hasattr(left, "tolist") else list(left)
    right = right.tolist() if hasattr(right, "tolist") else list(right)
    dot = sum(float(a) * float(b) for a, b in zip(left, right))
    left_norm = math.sqrt(sum(float(a) ** 2 for a in left))
    right_norm = math.sqrt(sum(float(b) ** 2 for b in right))
    if not left_norm or not right_norm:
        return 0.0
    return dot / (left_norm * right_norm)


_VECTOR_CACHE = {}


def _encode_vectors(encoder, texts, use_cache=False):
    """Encode a batch once; cache only the configured local production encoder."""
    unique = list(dict.fromkeys(str(text) for text in texts))
    cached_encoder = use_cache and encoder is _ENCODER
    result = {}
    missing = []
    for text in unique:
        if cached_encoder and text in _VECTOR_CACHE:
            result[text] = _VECTOR_CACHE[text]
        else:
            missing.append(text)
    if missing:
        vectors = encoder.encode(missing, normalize_embeddings=True)
        for text, vector in zip(missing, vectors):
            value = tuple(float(x) for x in (
                vector.tolist() if hasattr(vector, "tolist") else vector
            ))
            result[text] = value
            if cached_encoder:
                _VECTOR_CACHE[text] = value
        if cached_encoder and len(_VECTOR_CACHE) > 2048:
            for key in list(_VECTOR_CACHE)[:len(_VECTOR_CACHE) - 2048]:
                _VECTOR_CACHE.pop(key, None)
    return result


def semantic_pair_match_many(earlier_texts, later_text, encoder=None, threshold=None):
    """Batch-match many earlier sentences against one reveal sentence."""
    later_text = str(later_text or "").strip()
    earlier_texts = [str(text or "").strip() for text in earlier_texts]
    if threshold is None:
        try:
            threshold = float(os.environ.get("SAE_SEMANTIC_THRESHOLD", "0.58"))
        except ValueError:
            threshold = 0.58
    active_encoder = encoder
    backend_status = "concept_bridge_only"
    if active_encoder is None:
        active_encoder, backend_status = _load_local_encoder()
    elif active_encoder is not None:
        backend_status = "sentence_transformers_local"
    valid = [text for text in earlier_texts if len(text) >= 5]
    vectors = {}
    if active_encoder is not None and len(later_text) >= 5 and valid:
        try:
            vectors = _encode_vectors(active_encoder, valid + [later_text],
                                      use_cache=(encoder is None))
        except Exception as exc:
            backend_status = "embedding_error:" + type(exc).__name__
            vectors = {}
    results = []
    for earlier_text in earlier_texts:
        if len(earlier_text) < 5 or len(later_text) < 5:
            results.append({
                "matched": False, "backend": "insufficient_text",
                "similarity": None, "shared_concepts": [],
            })
            continue
        shared = sorted(set(_concepts(earlier_text)) & set(_concepts(later_text)))
        similarity = None
        if earlier_text in vectors and later_text in vectors:
            similarity = round(_cosine(vectors[earlier_text], vectors[later_text]), 4)
        embedding_match = similarity is not None and similarity >= threshold
        results.append({
            "matched": bool(shared or embedding_match),
            "backend": backend_status,
            "similarity": similarity,
            "threshold": threshold if similarity is not None else None,
            "shared_concepts": shared,
            "match_basis": (
                "shared_domain_concept_bridge" if shared else
                "local_sentence_embedding_threshold" if embedding_match else
                "no_semantic_match"
            ),
        })
    return results


def semantic_pair_match(earlier_text, later_text, encoder=None, threshold=None):
    """Single-pair compatibility wrapper around the batched semantic matcher."""
    return semantic_pair_match_many(
        [earlier_text], later_text, encoder=encoder, threshold=threshold
    )[0]


def split_evidence_sentences(text, max_sentences=60):
    chunks = [part.strip() for part in re.split(r"(?<=[。！？!?；;])|[\r\n]+", str(text or ""))]
    return [part for part in chunks if len(part) >= 5][:max_sentences]
