# -*- coding: utf-8 -*-
import unittest
from contextual_identity import classify_context_relation, event_signature, resolve_local_pronoun_antecedent
from calibrate_contextual import load_corpus, run_group\nfrom calibrate_pronouns import load_cases, score


class ContextualIdentityTests(unittest.TestCase):
    def test_same_identifier_and_event_is_same_event(self):
        r = classify_context_relation("设备编号 BK-17 的门禁记录显示刷卡进入",
                                      "复核 BK-17：门禁记录显示刷卡者进入仓库")
        self.assertEqual(r["relation"], "same_event")

    def test_same_person_different_event_is_not_same_event(self):
        r = classify_context_relation("周师傅在门口刷卡进入",
                                      "周师傅随后接到来电")
        self.assertEqual(r["relation"], "different_event")

    def test_same_place_does_not_establish_identity(self):
        r = classify_context_relation("罗青在北岸仓库发现文件",
                                      "调查员在北岸仓库发现门锁损坏")
        self.assertEqual(r["relation"], "unresolved")

    def test_pronoun_only_stays_unresolved(self):
        r = classify_context_relation("老周离开房间", "他随后刷卡进入仓库")
        self.assertEqual(r["relation"], "unresolved")

    def test_same_broad_type_but_different_action_is_different_event(self):
        r = classify_context_relation("编号 Z-31 的记录被篡改",
                                      "编号 Z-31 的记录后来被删除")
        self.assertEqual(r["relation"], "different_event")

    def test_shared_identifier_different_event_is_different_event(self):
        r = classify_context_relation("设备号 CAM-8 被替换",
                                      "CAM-8 设备后来被人拆走")
        self.assertEqual(r["relation"], "different_event")

    def test_explicit_alias_is_same_entity(self):
        r = classify_context_relation("周师傅（又称老周）在仓库刷卡进入",
                                      "老周（又称周师傅）在仓库刷卡进入")
        self.assertEqual(r["relation"], "same_entity")

    def test_event_signature_has_auditable_fields(self):
        sig = event_signature("周师傅在北岸仓库刷卡进入，设备编号 BK-17")
        self.assertIn("access", sig["event_types"])
        self.assertIn("BK-17", sig["identifiers"])
        self.assertIn("北岸", sig["location_mentions"])


    def test_unique_local_person_antecedent_resolves(self):
        r = resolve_local_pronoun_antecedent("周师傅走到门口。", "他刷卡进入。")
        self.assertEqual(r["status"], "RESOLVED_UNIQUE_LOCAL_ANTECEDENT")
        self.assertEqual(r["selected"]["names"], ["周"])

    def test_two_local_people_remain_ambiguous(self):
        r = resolve_local_pronoun_antecedent("周师傅和王主任在大厅。", "他走进仓库。")
        self.assertEqual(r["status"], "UNRESOLVED_MULTIPLE_ANTECEDENTS")
        self.assertEqual(len(r["candidates"]), 2)

    def test_no_explicit_antecedent_stays_unresolved(self):
        r = resolve_local_pronoun_antecedent("门突然开了。", "他走进房间。")
        self.assertEqual(r["status"], "UNRESOLVED_NO_EXPLICIT_ANTECEDENT")

    def test_far_antecedent_stays_unresolved(self):
        r = resolve_local_pronoun_antecedent("周师傅" + "经过走廊。" * 40, "他走进房间。")
        self.assertEqual(r["status"], "UNRESOLVED_TOO_DISTANT")

    def test_explicit_aliases_collapse_to_one_candidate(self):
        r = resolve_local_pronoun_antecedent("周师傅（又称老周）在门口。", "他随后离开。")
        self.assertEqual(r["status"], "RESOLVED_UNIQUE_LOCAL_ANTECEDENT")
        self.assertEqual(len(r["candidates"]), 1)

    def test_relation_uses_unique_pronoun_candidate(self):
        r = classify_context_relation("周师傅在门口刷卡进入。", "他随后刷卡进入仓库。")
        self.assertEqual(r["relation"], "same_entity")
        self.assertEqual(r["decision_reason"], "pronoun_has_unique_local_explicit_antecedent")

    def test_pronoun_calibration_corpus_shape_and_metrics(self):
        cases = load_cases("pronoun_calibration_cases.json")
        self.assertEqual(len(cases["frozen_cases"]), 20)
        self.assertEqual(len(cases["challenge_cases"]), 10)
        report = score(cases["frozen_cases"])
        self.assertEqual(report["count"], 20)

    def test_corpus_shape_and_metrics(self):
        corpus = load_corpus("contextual_calibration_cases.json")
        self.assertEqual(len(corpus["frozen_cases"]), 30)
        self.assertEqual(len(corpus["challenge_cases"]), 20)
        report = run_group(corpus["frozen_cases"])
        self.assertEqual(report["metrics"]["count"], 30)


if __name__ == "__main__":
    unittest.main()
