# -*- coding: utf-8 -*-
import unittest

from calibrate_semantic import run_corpus, validate_corpus


class SemanticCalibrationTests(unittest.TestCase):
    def test_corpus_schema_and_unique_ids(self):
        validate_corpus({
            "frozen_cases": [{
                "case_id": "A", "earlier_text": "前文线索足够长",
                "later_text": "后文解释足够长", "gold_match": True,
                "category": "positive",
            }],
            "challenge_cases": [],
        })

    def test_duplicate_ids_are_rejected(self):
        item = {
            "case_id": "same", "earlier_text": "前文线索足够长",
            "later_text": "后文解释足够长", "gold_match": False,
            "category": "negative",
        }
        with self.assertRaises(ValueError):
            validate_corpus({"frozen_cases": [item, dict(item)]})

    def test_non_boolean_gold_label_is_rejected(self):
        item = {
            "case_id": "A", "earlier_text": "前文线索足够长",
            "later_text": "后文解释足够长", "gold_match": "yes",
            "category": "positive",
        }
        with self.assertRaises(ValueError):
            validate_corpus({"frozen_cases": [item]})

    def test_empty_frozen_set_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_corpus({"frozen_cases": []})

    def test_strict_gate_uses_frozen_set_only(self):
        corpus = {
            "frozen_cases": [{
                "case_id": "P", "earlier_text": "钟表慢了七分钟",
                "later_text": "监控时间其实被人为修改", "gold_match": True,
                "category": "positive",
            }],
            "challenge_cases": [{
                "case_id": "N", "earlier_text": "桂花开了香气很浓",
                "later_text": "监控时间其实被人为修改", "gold_match": False,
                "category": "challenge",
            }],
        }
        report = run_corpus(corpus, min_precision=1.0, max_false_positives=0)
        self.assertTrue(report["strict_policy"]["passed"])
        self.assertEqual(report["challenge_observation_only"]["count"], 1)

    def test_concept_bridge_handles_rephrased_identity_and_source(self):
        from semantic_support import semantic_pair_match
        self.assertTrue(semantic_pair_match(
            "有人冒用失踪船员的身份进入港区",
            "门禁记录显示刷卡者并不是登记的本人",
        )["matched"])
        self.assertTrue(semantic_pair_match(
            "这封信的来源一直不明",
            "邮件的真实发件服务器是内部中继站",
        )["matched"])

    def test_concept_bridge_rejects_typography_and_actor_context(self):
        from semantic_support import semantic_pair_match
        self.assertFalse(semantic_pair_match(
            "文件被人篡改，签名遭到替换",
            "文件格式被修改，字体换成宋体",
        )["matched"])
        self.assertFalse(semantic_pair_match(
            "门禁记录显示刷卡者不是本人",
            "演员不是本人出演，替身完成动作戏",
        )["matched"])


if __name__ == "__main__":
    unittest.main()
