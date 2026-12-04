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


if __name__ == "__main__":
    unittest.main()
