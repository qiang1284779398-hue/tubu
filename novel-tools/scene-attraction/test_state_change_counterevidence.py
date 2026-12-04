# -*- coding: utf-8 -*-
import json
import unittest
from pathlib import Path

from scene_attraction import audit_text
from state_change_counterevidence import audit_state_change_counterevidence
from calibrate_state_change_counterevidence import evaluate, metrics


class StateChangeCounterevidenceTests(unittest.TestCase):
    def test_later_resource_reversal_is_candidate_and_original_is_retained(self):
        text = (
            "第一章\n\n"
            "罗青拿到合同编号A-7789，合同已经生效。\n\n"
            "次日，合同编号A-7789被撤销，款项未到账。"
        )
        scene = audit_text(text)["scenes"][0]
        self.assertIn("resource", scene["state_changes"])
        audit = scene["state_change_counterevidence"]
        self.assertGreaterEqual(audit["candidate_count"], 1)
        candidate = audit["candidates"][0]
        self.assertEqual(candidate["status"], "COUNTEREVIDENCE_CANDIDATE")
        self.assertTrue(candidate["original_change_retained"])
        self.assertFalse(candidate["auto_invalidate"])
        self.assertFalse(candidate["auto_scene_status_change"])
        self.assertNotIn("STATE_CHANGE_INVALIDATED", scene["flags"])

    def test_later_restoration_is_reported_without_erasing_counterevidence(self):
        paragraphs = [
            "罗青拿到合同编号A-7789，合同已经生效。",
            "合同编号A-7789被撤销，款项未到账。",
            "合同编号A-7789重新生效，款项已到账。",
        ]
        state_changes = {"resource": [{"paragraph": 1, "trigger": "拿到",
                                      "quote": paragraphs[0]}]}
        result = audit_state_change_counterevidence(paragraphs, state_changes)
        self.assertEqual(result["candidate_count"], 1)
        candidate = result["candidates"][0]
        self.assertEqual(candidate["status"], "COUNTEREVIDENCE_CANDIDATE")
        self.assertEqual(candidate["later_reversal_candidate"]["status"], "LATER_REVERSAL_CANDIDATE")
        self.assertEqual(candidate["later_reversal_candidate"]["paragraph"], 3)
        self.assertTrue(candidate["original_change_retained"])
        self.assertFalse(candidate["auto_invalidate"])
        self.assertEqual(result["later_reversal_candidate_count"], 1)

    def test_unrelated_later_event_is_not_counterevidence(self):
        paragraphs = [
            "罗青拿到合同编号A-7789，合同已经生效。",
            "另一边，停车场灯光熄灭，保安跑向出口。",
        ]
        state_changes = {"resource": [{"paragraph": 1, "trigger": "拿到",
                                      "quote": paragraphs[0]}]}
        result = audit_state_change_counterevidence(paragraphs, state_changes)
        self.assertEqual(result["candidate_count"], 0)

    def test_hypothetical_reversal_is_not_counterevidence(self):
        paragraphs = [
            "罗青拿到合同编号A-7789，合同已经生效。",
            "如果合同编号A-7789被撤销，款项可能未到账。",
        ]
        state_changes = {"resource": [{"paragraph": 1, "trigger": "拿到",
                                      "quote": paragraphs[0]}]}
        result = audit_state_change_counterevidence(paragraphs, state_changes)
        self.assertEqual(result["candidate_count"], 0)

    def test_counterevidence_does_not_cross_scene_boundary(self):
        text = (
            "第一章\n\n罗青拿到合同编号A-7789，合同已经生效。\n\n"
            "***\n\n次日，合同编号A-7789被撤销，款项未到账。"
        )
        report = audit_text(text)
        self.assertEqual(len(report["scenes"]), 2)
        self.assertEqual(report["summary"]["state_change_counterevidence_candidates"], 0)

    def test_frozen_and_challenge_calibration_corpus(self):
        path = Path("state_change_counterevidence_cases.json")
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(len(data["frozen_cases"]), 8)
        self.assertEqual(len(data["challenge_cases"]), 4)
        self.assertEqual(metrics(evaluate(data["frozen_cases"]))["accuracy"], 1.0, msg=str(evaluate(data["frozen_cases"])))
        self.assertEqual(metrics(evaluate(data["challenge_cases"]))["accuracy"], 1.0, msg=str(evaluate(data["challenge_cases"])))


if __name__ == "__main__":
    unittest.main()
