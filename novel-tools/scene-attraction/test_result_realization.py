# -*- coding: utf-8 -*-
import unittest

from result_realization import audit_resource_realization

class ResourceRealizationTests(unittest.TestCase):
    def _run(self, paragraphs, quote=None):
        quote = quote or paragraphs[0]
        changes = {"resource": [{"paragraph": 1, "trigger": "拿到", "quote": quote}]}
        return audit_resource_realization(paragraphs, changes)

    def test_claim_followed_by_same_id_successful_use(self):
        paragraphs = [
            "罗青拿到门禁卡编号K-7789，权限已经开通。",
            "罗青刷卡编号K-7789，门开了，顺利进入档案室。",
        ]
        row = self._run(paragraphs)["claims"][0]
        self.assertEqual(row["status"], "OBSERVABLE_SUCCESS_CANDIDATE")
        self.assertEqual(row["operational_evidence"]["binding_strength"], "exact_key")

    def test_claim_followed_by_same_id_blocked_use(self):
        paragraphs = [
            "罗青获得门禁卡编号K-7789，权限已经开通。",
            "罗青刷卡编号K-7789，门禁拒绝，无法进入档案室。",
        ]
        row = self._run(paragraphs)["claims"][0]
        self.assertEqual(row["status"], "OPERATION_BLOCKED_CANDIDATE")

    def test_attempt_without_success_is_not_counted_as_success(self):
        paragraphs = [
            "罗青拿到门禁卡编号K-7789，权限已经开通。",
            "罗青尝试刷卡编号K-7789。",
        ]
        row = self._run(paragraphs)["claims"][0]
        self.assertEqual(row["status"], "OPERATION_ATTEMPT_WITHOUT_SUCCESS_EVIDENCE")

    def test_claim_without_later_operation_is_unverified(self):
        paragraphs = ["罗青拿到门禁卡编号K-7789，权限已经开通。"]
        row = self._run(paragraphs)["claims"][0]
        self.assertEqual(row["status"], "CLAIM_WITHOUT_OPERATIONAL_TRACE")

    def test_different_object_id_does_not_bind(self):
        paragraphs = [
            "罗青拿到门禁卡编号K-7789，权限已经开通。",
            "罗青刷卡编号K-9912，门开了，顺利进入档案室。",
        ]
        row = self._run(paragraphs)["claims"][0]
        self.assertEqual(row["status"], "CLAIM_WITHOUT_OPERATIONAL_TRACE")

    def test_missing_original_id_does_not_bind(self):
        paragraphs = [
            "罗青拿到门禁卡编号K-7789，权限已经开通。",
            "罗青刷卡，门开了，顺利进入档案室。",
        ]
        row = self._run(paragraphs)["claims"][0]
        self.assertEqual(row["status"], "CLAIM_WITHOUT_OPERATIONAL_TRACE")

    def test_hypothetical_operation_is_ignored(self):
        paragraphs = [
            "罗青拿到门禁卡编号K-7789，权限已经开通。",
            "如果罗青刷卡编号K-7789，门可能会打开。",
        ]
        row = self._run(paragraphs)["claims"][0]
        self.assertEqual(row["status"], "CLAIM_WITHOUT_OPERATIONAL_TRACE")

    def test_claim_denial_is_not_registered_as_acquisition(self):
        paragraphs = [
            "罗青并未拿到门禁卡编号K-7789，权限没有开通。",
            "罗青刷卡编号K-7789，门开了。",
        ]
        row = self._run(paragraphs)["claims"][0]
        self.assertEqual(row["status"], "CLAIM_WITHOUT_OPERATIONAL_TRACE")

    def test_same_scene_scope_and_no_automatic_verdict(self):
        paragraphs = [
            "罗青拿到门禁卡编号K-7789，权限已经开通。",
            "罗青刷卡编号K-7789，门开了，顺利进入档案室。",
        ]
        result = self._run(paragraphs)
        row = result["claims"][0]
        self.assertEqual(result["scope"], "single_scene_only")
        self.assertFalse(row["auto_accept_claim"])
        self.assertFalse(row["auto_reject_claim"])
        self.assertFalse(row["auto_scene_status_change"])

    def test_different_scene_is_not_joined_by_caller(self):
        paragraphs = ["罗青拿到门禁卡编号K-7789，权限已经开通。"]
        row = self._run(paragraphs)["claims"][0]
        self.assertEqual(row["status"], "CLAIM_WITHOUT_OPERATIONAL_TRACE")

if __name__ == "__main__":
    unittest.main()
