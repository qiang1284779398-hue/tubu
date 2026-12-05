# -*- coding: utf-8 -*-
import unittest

from prohibition_violation import audit_scene_prohibitions
from scene_attraction import audit_text


class SceneProhibitionTests(unittest.TestCase):
    def _audit(self, paragraphs):
        return audit_scene_prohibitions(paragraphs)

    def test_never_disclose_same_named_object_is_violation_candidate(self):
        result = self._audit([
            "我发誓绝不泄露北岸名单。",
            "他把北岸名单透露给了记者。",
        ])
        row = result["prohibitions"][0]
        self.assertEqual(row["action_class"], "disclosure")
        self.assertEqual(row["status"], "PROHIBITION_VIOLATION_EVENT_CANDIDATE")
        self.assertEqual(row["latest_evidence"]["binding_strength"], "lexical_target")

    def test_must_not_hand_over_same_object_is_violation_candidate(self):
        row = self._audit([
            "不得把K-7789档案交给外人。",
            "罗青把K-7789档案交给了记者。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "PROHIBITION_VIOLATION_EVENT_CANDIDATE")
        self.assertEqual(row["latest_evidence"]["binding_strength"], "exact_key")

    def test_different_object_identifier_is_not_linked(self):
        row = self._audit([
            "不得把K-7789档案交给外人。",
            "罗青把B-9912档案交给了记者。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "PROHIBITION_WITHOUT_LATER_EVIDENCE")

    def test_missing_strong_identifier_is_not_linked(self):
        row = self._audit([
            "不得把K-7789档案交给外人。",
            "罗青把档案交给了记者。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "PROHIBITION_WITHOUT_LATER_EVIDENCE")

    def test_cannot_harm_her_then_harm_her_is_candidate(self):
        row = self._audit([
            "你绝不能伤害她。",
            "他后来打了她。",
        ])["prohibitions"][0]
        self.assertEqual(row["action_class"], "harm")
        self.assertEqual(row["status"], "PROHIBITION_VIOLATION_EVENT_CANDIDATE")

    def test_unrelated_victim_is_not_linked(self):
        row = self._audit([
            "你绝不能伤害她。",
            "他后来伤害了林岚。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "PROHIBITION_WITHOUT_LATER_EVIDENCE")

    def test_non_eventual_denial_is_not_violation(self):
        row = self._audit([
            "绝不泄露北岸名单。",
            "他并没有泄露北岸名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "PROHIBITION_WITHOUT_LATER_EVIDENCE")

    def test_hypothetical_or_future_action_is_not_violation(self):
        row = self._audit([
            "不准公开K-7789名单。",
            "如果他公开K-7789名单，事情就糟了。",
            "他明天可能公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "PROHIBITION_WITHOUT_LATER_EVIDENCE")

    def test_attempt_is_separate_from_completed_violation(self):
        row = self._audit([
            "不得交出K-7789名单。",
            "他试图交出K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "PROHIBITION_ACT_ATTEMPT_CANDIDATE")

    def test_blocked_act_is_separate_from_completed_violation(self):
        row = self._audit([
            "不得交出K-7789名单。",
            "他交出K-7789名单时被保安拦住。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "PROHIBITION_ACT_BLOCKED_CANDIDATE")

    def test_coerced_action_is_preserved_as_distinct_context(self):
        row = self._audit([
            "绝不泄露K-7789名单。",
            "他被迫泄露K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "PROHIBITION_ACT_COERCED_CANDIDATE")
        self.assertIsNotNone(row["latest_evidence"]["coercion_note"])

    def test_reported_prohibition_is_not_registered(self):
        result = self._audit(["据说不得泄露K-7789名单。"])
        self.assertEqual(result["candidate_count"], 0)

    def test_hypothetical_prohibition_is_not_registered(self):
        result = self._audit(["如果不准泄露K-7789名单，记者就会离开。"])
        self.assertEqual(result["candidate_count"], 0)

    def test_denial_of_rule_is_not_misread_as_prohibition(self):
        result = self._audit(["并不是说不得泄露K-7789名单。"])
        self.assertEqual(result["candidate_count"], 0)

    def test_double_negative_compulsion_is_not_a_prohibition(self):
        result = self._audit(["他不得不泄露K-7789名单。"])
        self.assertEqual(result["candidate_count"], 0)

    def test_missing_later_evidence_is_not_compliance_verdict(self):
        row = self._audit(["绝不泄露K-7789名单。"])["prohibitions"][0]
        self.assertEqual(row["status"], "PROHIBITION_WITHOUT_LATER_EVIDENCE")
        self.assertFalse(row["auto_confirm_compliance"])
        self.assertFalse(row["auto_confirm_violation"])
        self.assertFalse(row["auto_scene_status_change"])

    def test_separate_scene_is_not_linked(self):
        text = (
            "第一章\n\n不得交出K-7789名单。\n\n***\n\n"
            "他把K-7789名单交给记者。"
        )
        report = audit_text(text)
        self.assertEqual(len(report["scenes"]), 2)
        self.assertEqual(report["scenes"][0]["prohibition_violation"]["prohibitions"][0]["status"],
                         "PROHIBITION_WITHOUT_LATER_EVIDENCE")
        self.assertEqual(report["scenes"][1]["prohibition_violation"]["candidate_count"], 0)

    def test_summary_counts_unverified_prohibitions_with_correct_status(self):
        report = audit_text("第一章\\n\\n绝不泄露K-7789名单。")
        self.assertEqual(report["summary"]["scene_prohibitions"], 1)
        self.assertEqual(report["summary"]["prohibition_unverified"], 1)

    def test_scene_audit_exports_prohibition_ledger(self):
        report = audit_text(
            "第一章\n\n不得交出K-7789名单。\n\n他把K-7789名单交给记者。"
        )
        scene = report["scenes"][0]
        self.assertIn("prohibition_violation", scene)
        self.assertEqual(report["summary"]["scene_prohibitions"], 1)
        self.assertEqual(scene["prohibition_violation"]["prohibitions"][0]["status"],
                         "PROHIBITION_VIOLATION_EVENT_CANDIDATE")


if __name__ == "__main__":
    unittest.main()
