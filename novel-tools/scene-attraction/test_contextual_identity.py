# -*- coding: utf-8 -*-
import unittest
from contextual_identity import (classify_context_relation, event_signature, resolve_local_pronoun_antecedent, audit_cross_paragraph_identity_stability)
from calibrate_contextual import load_corpus, run_group
from calibrate_pronouns import load_cases, score
from calibrate_event_roles import load_cases as load_role_cases, evaluate as evaluate_roles, metrics as role_metrics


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
        self.assertEqual(r["decision_reason"], "pronoun_has_supported_local_antecedent")


    def test_transfer_recipient_role_resolves_only_with_explicit_cue(self):
        r = resolve_local_pronoun_antecedent(
            "周师傅把卡交给王主任。", "作为接收者，他随后签字。")
        self.assertEqual(r["status"], "RESOLVED_BY_EXPLICIT_EVENT_ROLE")
        self.assertEqual(r["selected"]["names"], ["王"])

    def test_transfer_actor_role_resolves_only_with_explicit_cue(self):
        r = resolve_local_pronoun_antecedent(
            "周师傅把卡交给王主任。", "作为交付者，他随后离开。")
        self.assertEqual(r["status"], "RESOLVED_BY_EXPLICIT_EVENT_ROLE")
        self.assertEqual(r["selected"]["names"], ["周"])

    def test_transfer_without_role_cue_remains_conflicted(self):
        r = resolve_local_pronoun_antecedent(
            "周师傅将文件递给王主任。", "他随后签字。")
        self.assertEqual(r["status"], "UNRESOLVED_ROLE_CONFLICT")
        self.assertIsNone(r["selected"])

    def test_subject_object_order_does_not_force_nearest_person(self):
        r = resolve_local_pronoun_antecedent(
            "周师傅把文件递给王主任，", "他随后签字。")
        self.assertEqual(r["status"], "UNRESOLVED_ROLE_CONFLICT")

    def test_role_cue_from_earlier_clause_does_not_leak(self):
        r = resolve_local_pronoun_antecedent(
            "周师傅把卡交给王主任。", "作为交付者的说明已经确认，后来他签字。")
        self.assertEqual(r["status"], "UNRESOLVED_ROLE_CONFLICT")
        self.assertIsNone(r["pronoun_role_cue"])

    def test_bare_role_word_is_not_a_pronoun_role_cue(self):
        r = resolve_local_pronoun_antecedent(
            "周师傅把卡交给王主任。", "接收者已经到场，后来他随后签字。")
        self.assertEqual(r["status"], "UNRESOLVED_ROLE_CONFLICT")
        self.assertIsNone(r["pronoun_role_cue"])

    def test_event_role_calibration_corpus(self):
        corpus = load_role_cases("event_role_calibration_cases.json")
        self.assertEqual(len(corpus["frozen_cases"]), 8)
        self.assertEqual(len(corpus["challenge_cases"]), 6)
        report = role_metrics(evaluate_roles(corpus["frozen_cases"]))
        self.assertEqual(report["count"], 8)

    def test_pronoun_calibration_corpus_shape_and_metrics(self):
        cases = load_cases("pronoun_calibration_cases.json")
        self.assertEqual(len(cases["frozen_cases"]), 20)
        self.assertEqual(len(cases["challenge_cases"]), 10)
        report = score(cases["frozen_cases"])
        self.assertEqual(report["count"], 20)

    def test_cross_paragraph_same_surface_is_only_lexical_evidence(self):
        r = audit_cross_paragraph_identity_stability("周师傅走进仓库。\n周师傅检查门锁。")
        self.assertEqual(r["boundaries"][0]["status"], "SAME_SURFACE_REAPPEARS")
        self.assertFalse(r["boundaries"][0]["auto_merged"])

    def test_cross_paragraph_explicit_alias_is_reported(self):
        r = audit_cross_paragraph_identity_stability("周师傅（又称老周）走进仓库。\n老周检查门锁。")
        self.assertEqual(r["boundaries"][0]["status"], "EXPLICIT_ALIAS_LINK_CANDIDATE")
        self.assertEqual(len(r["boundaries"][0]["explicit_alias_links"]), 1)

    def test_cross_paragraph_name_variant_without_alias_stays_unresolved(self):
        r = audit_cross_paragraph_identity_stability("周师傅走进仓库。\n老周主任检查门锁。")
        self.assertEqual(r["boundaries"][0]["status"], "UNRESOLVED_NAME_VARIANT")

    def test_cross_paragraph_competing_characters_do_not_resolve_pronoun(self):
        r = audit_cross_paragraph_identity_stability("周师傅和王主任在门口。\n他刷卡进入。")
        self.assertEqual(r["boundaries"][0]["status"], "UNRESOLVED_COMPETING_CHARACTERS")

    def test_cross_paragraph_single_candidate_pronoun_stays_unresolved(self):
        r = audit_cross_paragraph_identity_stability("周师傅走进仓库。\n他关上门。")
        self.assertEqual(r["boundaries"][0]["status"], "UNRESOLVED_CROSS_PARAGRAPH_PRONOUN")

    def test_cross_paragraph_pov_switch_blocks_carryover(self):
        r = audit_cross_paragraph_identity_stability("周师傅走进仓库。\n视角转到王主任这边，他打开文件。")
        self.assertEqual(r["boundaries"][0]["status"], "UNRESOLVED_POV_BOUNDARY")

    def test_cross_paragraph_audit_handles_no_identity_evidence(self):
        r = audit_cross_paragraph_identity_stability("灯亮了。\n门又关上。")
        self.assertEqual(r["boundaries"][0]["status"], "NO_CROSS_PARAGRAPH_IDENTITY_EVIDENCE")

    def test_cross_paragraph_calibration_corpus(self):
        from calibrate_cross_paragraph import evaluate, metrics
        import json
        with open("cross_paragraph_calibration_cases.json", encoding="utf-8") as handle:
            corpus = json.load(handle)
        self.assertEqual(len(corpus["frozen_cases"]), 8)
        self.assertEqual(len(corpus["challenge_cases"]), 4)
        self.assertGreaterEqual(metrics(evaluate(corpus["frozen_cases"]))["accuracy"], 0.90)

    def test_corpus_shape_and_metrics(self):
        corpus = load_corpus("contextual_calibration_cases.json")
        self.assertEqual(len(corpus["frozen_cases"]), 30)
        self.assertEqual(len(corpus["challenge_cases"]), 20)
        report = run_group(corpus["frozen_cases"])
        self.assertEqual(report["metrics"]["count"], 30)



    def test_identity_attribute_conflict_is_candidate_only(self):
        from identity_conflicts import audit_identity_attribute_conflicts
        r = audit_identity_attribute_conflicts(
            "周师傅的身份证号是110101199001011234。\\n周师傅的身份证号是110101199001011235。")
        self.assertEqual(r["conflict_count"], 1)
        self.assertEqual(r["comparisons"][0]["status"], "IDENTITY_ATTRIBUTE_CONFLICT_CANDIDATE")
        self.assertFalse(r["comparisons"][0]["auto_identity_decision"])
        self.assertFalse(r["comparisons"][0]["auto_merge"])

    def test_job_title_and_event_role_changes_are_not_identity_conflicts(self):
        from identity_conflicts import audit_identity_attribute_conflicts
        r = audit_identity_attribute_conflicts(
            "王主任在第一场负责接收。\\n王主任在第二场负责交付，后来升任队长。")
        self.assertEqual(r["conflict_count"], 0)

    def test_different_persons_are_not_compared(self):
        from identity_conflicts import audit_identity_attribute_conflicts
        r = audit_identity_attribute_conflicts(
            "周师傅的身份证号是110101199001011234。\\n王主任的身份证号是110101199001011235。")
        self.assertEqual(r["comparison_count"], 0)

    def test_identity_attribute_calibration_corpus(self):
        from calibrate_identity_attributes import evaluate, metrics
        import json
        with open("identity_attribute_calibration_cases.json", encoding="utf-8") as handle:
            corpus = json.load(handle)
        self.assertEqual(len(corpus["frozen_cases"]), 8)
        self.assertEqual(len(corpus["challenge_cases"]), 4)
        self.assertEqual(metrics(evaluate(corpus["frozen_cases"]))["accuracy"], 1.0)


if __name__ == "__main__":
    unittest.main()
