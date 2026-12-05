# -*- coding: utf-8 -*-
import unittest

from commitment_fulfillment import audit_scene_commitments
from scene_attraction import audit_text


class SceneCommitmentTests(unittest.TestCase):
    def _audit(self, paragraphs):
        return audit_scene_commitments(paragraphs)

    def test_explicit_commitment_followed_by_same_object_delivery(self):
        paragraphs = [
            "我答应你，明天把编号A-7789的档案交给你。",
            "周师傅把编号A-7789的档案交给了林岚。",
        ]
        row = self._audit(paragraphs)["commitments"][0]
        self.assertEqual(row["status"], "FULFILLMENT_EVENT_CANDIDATE")
        self.assertEqual(row["latest_evidence"]["binding_strength"], "exact_key")

    def test_same_action_and_same_named_object_is_lexical_candidate(self):
        paragraphs = [
            "我保证把北岸档案交给你。",
            "他随后把北岸档案交给林岚。",
        ]
        row = self._audit(paragraphs)["commitments"][0]
        self.assertEqual(row["status"], "FULFILLMENT_EVENT_CANDIDATE")
        self.assertEqual(row["latest_evidence"]["binding_strength"], "lexical_only")

    def test_different_object_id_is_not_linked(self):
        paragraphs = [
            "我承诺把编号A-7789的档案交给你。",
            "他把编号B-9912的档案交给了你。",
        ]
        row = self._audit(paragraphs)["commitments"][0]
        self.assertEqual(row["status"], "COMMITMENT_WITHOUT_LATER_EVIDENCE")

    def test_missing_object_id_is_not_linked_to_strongly_bound_commitment(self):
        paragraphs = [
            "我承诺把编号A-7789的档案交给你。",
            "他把档案交给了你。",
        ]
        row = self._audit(paragraphs)["commitments"][0]
        self.assertEqual(row["status"], "COMMITMENT_WITHOUT_LATER_EVIDENCE")

    def test_attempt_is_not_counted_as_fulfillment(self):
        paragraphs = [
            "我答应把K-7789档案交给你。",
            "他尝试把K-7789档案交给你。",
        ]
        row = self._audit(paragraphs)["commitments"][0]
        self.assertEqual(row["status"], "FULFILLMENT_ATTEMPT_ONLY_CANDIDATE")

    def test_blocked_performance_is_not_called_breach(self):
        paragraphs = [
            "我承诺把K-7789档案交给你。",
            "他把K-7789档案交给你时被保安拦住。",
        ]
        row = self._audit(paragraphs)["commitments"][0]
        self.assertEqual(row["status"], "FULFILLMENT_BLOCKED_CANDIDATE")

    def test_explicit_noncompletion_is_separate_from_breach(self):
        paragraphs = [
            "我保证把K-7789档案交给你。",
            "最后他没有把K-7789档案交给你。",
        ]
        row = self._audit(paragraphs)["commitments"][0]
        self.assertEqual(row["status"], "EXPLICIT_NONFULFILLMENT_CANDIDATE")

    def test_explicit_breach_is_recorded_when_object_matches(self):
        paragraphs = [
            "我答应把K-7789档案交给你。",
            "他最终食言了，K-7789档案仍留在保险柜里。",
        ]
        row = self._audit(paragraphs)["commitments"][0]
        self.assertEqual(row["status"], "EXPLICIT_BREACH_CANDIDATE")

    def test_attempt_then_later_fulfillment_keeps_both_events(self):
        paragraphs = [
            "我承诺把K-7789档案交给你。",
            "他尝试把K-7789档案交给你，却被保安拦住。",
            "随后他把K-7789档案正式交给了你。",
        ]
        row = self._audit(paragraphs)["commitments"][0]
        self.assertEqual(len(row["later_evidence"]), 2)
        self.assertEqual(row["later_evidence"][0]["status"], "FULFILLMENT_BLOCKED_CANDIDATE")
        self.assertEqual(row["status"], "FULFILLMENT_EVENT_CANDIDATE")

    def test_unrelated_same_character_action_is_not_linked(self):
        paragraphs = [
            "我保证把北岸档案交给你。",
            "罗青打开了仓库大门，检查里面的旧设备。",
        ]
        row = self._audit(paragraphs)["commitments"][0]
        self.assertEqual(row["status"], "COMMITMENT_WITHOUT_LATER_EVIDENCE")

    def test_hypothetical_or_planned_action_is_not_fulfillment(self):
        paragraphs = [
            "我承诺把K-7789档案交给你。",
            "如果他把K-7789档案交给你，事情就解决了。",
            "他计划把K-7789档案交给你。",
            "他明天会把K-7789档案交给你。",
            "他将要把K-7789档案交给你。",
        ]
        row = self._audit(paragraphs)["commitments"][0]
        self.assertEqual(row["status"], "COMMITMENT_WITHOUT_LATER_EVIDENCE")

    def test_future_intention_without_commitment_marker_is_not_a_promise(self):
        result = self._audit([
            "我会把K-7789档案交给你。",
            "他把K-7789档案交给你。",
        ])
        self.assertEqual(result["candidate_count"], 0)

    def test_denied_or_reported_commitment_is_not_registered(self):
        samples = [
            "他并未承诺把K-7789档案交给你。",
            "据说他承诺把K-7789档案交给你。",
            "如果他承诺把K-7789档案交给你，大家就放心了。",
        ]
        for sample in samples:
            with self.subTest(sample=sample):
                self.assertEqual(self._audit([sample])["candidate_count"], 0)


    def test_breach_phrase_is_not_misread_as_a_new_commitment(self):
        result = self._audit(["他违背了承诺，K-7789档案没有交付。"])
        self.assertEqual(result["candidate_count"], 0)

    def test_commitment_without_supported_action_is_unclassified(self):
        row = self._audit(["我向你保证。"])["commitments"][0]
        self.assertEqual(row["status"], "COMMITMENT_ACTION_NOT_CLASSIFIED")

    def test_no_later_evidence_is_not_automatically_a_breach(self):
        result = self._audit(["我承诺把K-7789档案交给你。"])
        row = result["commitments"][0]
        self.assertEqual(row["status"], "COMMITMENT_WITHOUT_LATER_EVIDENCE")
        self.assertFalse(row["auto_reject_fulfillment"])
        self.assertFalse(row["auto_scene_status_change"])

    def test_separate_scene_is_not_joined_by_audit_text(self):
        text = (
            "第一章\n\n我承诺把K-7789档案交给你。\n\n***\n\n"
            "他把K-7789档案交给了你。"
        )
        report = audit_text(text)
        self.assertEqual(len(report["scenes"]), 2)
        first, second = report["scenes"]
        self.assertEqual(first["commitment_fulfillment"]["commitments"][0]["status"],
                         "COMMITMENT_WITHOUT_LATER_EVIDENCE")
        self.assertEqual(second["commitment_fulfillment"]["candidate_count"], 0)

    def test_scene_audit_exports_commitment_ledger_and_summary_count(self):
        text = "第一章\n\n我承诺把K-7789档案交给你。\n\n他把K-7789档案交给了你。"
        report = audit_text(text)
        self.assertIn("commitment_fulfillment", report["scenes"][0])
        self.assertEqual(report["summary"]["scene_commitments"], 1)
        self.assertEqual(report["scenes"][0]["commitment_fulfillment"]["commitments"][0]["status"],
                         "FULFILLMENT_EVENT_CANDIDATE")


if __name__ == "__main__":
    unittest.main()
