# -*- coding: utf-8 -*-
import json
import unittest
from pathlib import Path

from scene_attraction import audit_text
from state_change_counterevidence import audit_state_change_counterevidence, audit_state_change_effectiveness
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


    def test_effectiveness_marks_change_without_later_trace_as_unverified_not_failed(self):
        paragraphs = ["罗青终于查明账本编号A-7789对应失踪买家。"]
        changes = {"information": [{"paragraph": 1, "trigger": "查明", "quote": paragraphs[0]}]}
        row = audit_state_change_effectiveness(paragraphs, changes)["changes"][0]
        self.assertEqual(row["status"], "CHANGE_WITHOUT_LATER_TRACE_UNVERIFIED")
        self.assertFalse(row["auto_invalidate"])
        self.assertFalse(row["auto_scene_status_change"])

    def test_effectiveness_marks_supported_change_with_later_same_scene_trace(self):
        paragraphs = ["罗青查明账本编号A-7789属于失踪买家。", "罗青把账本编号A-7789交给警方，警方登记入库。"]
        changes = {"information": [{"paragraph": 1, "trigger": "查明", "quote": paragraphs[0]}]}
        support = {"information": [{"change_paragraph": 1, "corroborated": True, "followthrough_evidence": [{"paragraph": 2, "quote": paragraphs[1]}]}]}
        row = audit_state_change_effectiveness(paragraphs, changes, support)["changes"][0]
        self.assertEqual(row["status"], "CHANGE_WITH_LATER_SCENE_LOCAL_SUPPORT")

    def test_effectiveness_marks_reversal_at_scene_end(self):
        paragraphs = ["罗青拿到合同编号A-7789，合同已经生效。", "合同编号A-7789被撤销，款项未到账。"]
        changes = {"resource": [{"paragraph": 1, "trigger": "拿到", "quote": paragraphs[0]}]}
        counter = audit_state_change_counterevidence(paragraphs, changes)
        row = audit_state_change_effectiveness(paragraphs, changes, {}, counter)["changes"][0]
        self.assertEqual(row["status"], "REVERSED_BY_LATER_COUNTEREVIDENCE_CANDIDATE")

    def test_effectiveness_preserves_temporary_reversal_and_restoration(self):
        paragraphs = ["罗青拿到合同编号A-7789，合同已经生效。", "合同编号A-7789被撤销，款项未到账。", "合同编号A-7789重新生效，款项已到账。"]
        changes = {"resource": [{"paragraph": 1, "trigger": "拿到", "quote": paragraphs[0]}]}
        counter = audit_state_change_counterevidence(paragraphs, changes)
        row = audit_state_change_effectiveness(paragraphs, changes, {}, counter)["changes"][0]
        self.assertEqual(row["status"], "TEMPORARY_REVERSAL_THEN_RESTORATION_CANDIDATE")
        self.assertEqual(row["terminal_evidence_status"], "RESTORATION_CANDIDATE")
        self.assertEqual(row["terminal_evidence_paragraph"], 3)
        self.assertFalse(row["auto_invalidate"])
        self.assertFalse(row["auto_scene_status_change"])

    def test_effectiveness_is_scene_local_and_not_a_quality_judgment(self):
        paragraphs = ["罗青拿到合同编号A-7789，合同已经生效。"]
        changes = {"resource": [{"paragraph": 1, "trigger": "拿到", "quote": paragraphs[0]}]}
        result = audit_state_change_effectiveness(paragraphs, changes)
        self.assertEqual(result["scope"], "single_scene_only")
        self.assertIn("absence_of_later_trace_is_unverified_not_proof_the_change_did_not_happen", result["limitations"])


    def test_same_character_but_different_contract_id_is_not_counterevidence(self):
        paragraphs = [
            "罗青拿到合同编号A-7789，合同已经生效。",
            "罗青确认合同编号B-9912被撤销，款项未到账。",
        ]
        changes = {"resource": [{"paragraph": 1, "trigger": "拿到", "quote": paragraphs[0]}]}
        result = audit_state_change_counterevidence(paragraphs, changes)
        self.assertEqual(result["candidate_count"], 0)

    def test_same_contract_id_is_reported_as_bound_counterevidence(self):
        paragraphs = [
            "罗青拿到合同编号A-7789，合同已经生效。",
            "罗青确认合同编号A-7789被撤销，款项未到账。",
        ]
        changes = {"resource": [{"paragraph": 1, "trigger": "拿到", "quote": paragraphs[0]}]}
        result = audit_state_change_counterevidence(paragraphs, changes)
        self.assertEqual(result["candidate_count"], 1)
        binding = result["candidates"][0]["object_binding"]
        self.assertTrue(binding["compatible"])
        self.assertEqual(binding["shared_binding_keys"]["identifier"], ["a-7789"])



if __name__ == "__main__":
    unittest.main()
