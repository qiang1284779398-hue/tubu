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
        r"钟表.{0,8}(?:慢|快|停)|时钟.{0,8}(?:慢|快|停)|"
        r"(?:慢|快).{0,8}(?:钟表|时钟|分钟|秒)|"
        r"监控时间.{0,8}(?:修改|篡改|异常|不一致|对不上)|"
        r"时间.{0,8}(?:修改|篡改|不一致|对不上|异常)|校时异常|时差异常"
    ),
    "record_tampering": re.compile(
        r"(?:记录|日志|档案|数据|文件|报告).{0,8}(?:篡改|伪造|删除|替换|修改|不一致)|"
        r"(?:篡改|伪造|删除|替换|修改).{0,8}(?:记录|日志|档案|数据|文件|报告)"
    ),
    "identity_mismatch": re.compile(
        r"冒名|假身份|身份不符|身份被盗|指纹不符|声纹不符|人脸识别失败|"
        r"不是本人|他人登录|账号.{0,6}(?:盗用|冒用)"
    ),
    "location_discrepancy": re.compile(
        r"位置.{0,8}(?:异常|漂移|不符|对不上)|定位.{0,8}(?:漂移|异常|不符)|"
        r"坐标不符|不在现场|现场.{0,6}(?:无人|没人)|"
        r"门禁记录.{0,8}(?:异常|不一致|对不上)|"
        r"监控画面.{0,8}(?:地点|位置).{0,8}(?:不符|不一致)"
    ),
    "source_mismatch": re.compile(
        r"来源不明|来源不符|来源.{0,8}(?:伪造|篡改|错误)|并非.{0,8}来源|"
        r"实际来源|真正来源|发件地址|发送源"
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
    return sorted(name for name, pattern in _CONCEPT_PATTERNS.items() if pattern.search(text))


def _cosine(left, right):
    left = left.tolist() if hasattr(left, "tolist") else list(left)
    right = right.tolist() if hasattr(right, "tolist") else list(right)
    dot = sum(float(a) * float(b) for a, b in zip(left, right))
    left_norm = math.sqrt(sum(float(a) ** 2 for a in left))
    right_norm = math.sqrt(sum(float(b) ** 2 for b in right))
    if not left_norm or not right_norm:
        return 0.0
    return dot / (left_norm * right_norm)


def semantic_pair_match(earlier_text, later_text, encoder=None, threshold=None):
    """Return a conservative candidate match; never asserts causal support."""
    earlier_text = str(earlier_text or "").strip()
    later_text = str(later_text or "").strip()
    if len(earlier_text) < 5 or len(later_text) < 5:
        return {"matched": False, "backend": "insufficient_text",
                "similarity": None, "shared_concepts": []}
    shared = sorted(set(_concepts(earlier_text)) & set(_concepts(later_text)))
    backend_status = "concept_bridge_only"
    similarity = None
    if encoder is None:
        encoder, backend_status = _load_local_encoder()
    if encoder is not None:
        try:
            vectors = encoder.encode([earlier_text, later_text], normalize_embeddings=True)
            similarity = round(_cosine(vectors[0], vectors[1]), 4)
            backend_status = "sentence_transformers_local"
        except Exception as exc:
            backend_status = "embedding_error:" + type(exc).__name__
    if threshold is None:
        try:
            threshold = float(os.environ.get("SAE_SEMANTIC_THRESHOLD", "0.58"))
        except ValueError:
            threshold = 0.58
    embedding_match = similarity is not None and similarity >= threshold
    return {
        "matched": bool(shared or embedding_match),
        "backend": backend_status,
        "similarity": similarity,
        "threshold": threshold if similarity is not None else None,
        "shared_concepts": shared,
        "match_basis": ("shared_domain_concept_bridge" if shared else
                        "local_sentence_embedding_threshold" if embedding_match else
                        "no_semantic_match"),
    }


def split_evidence_sentences(text, max_sentences=60):
    chunks = [part.strip() for part in re.split(r"(?<=[。！？!?；;])|[\r\n]+", str(text or ""))]
    return [part for part in chunks if len(part) >= 5][:max_sentences]
