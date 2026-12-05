# -*- coding: utf-8 -*-
import unittest

from prohibition_violation import audit_scene_prohibitions, _calendar_anchor_before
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


    def test_exception_condition_met_before_forbidden_action_suppresses_violation_candidate(self):
        row = self._audit([
            "除非对方先泄密，否则绝不公开K-7789名单。",
            "对方先泄密了。",
            "随后我公开了K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")
        self.assertEqual(row["latest_evidence"]["exception_condition_state_before_act"],
                         "EXCEPTION_CONDITION_MET_CANDIDATE")

    def test_exception_condition_explicitly_not_met_leaves_prohibition_active(self):
        row = self._audit([
            "除非对方先泄密，否则绝不公开K-7789名单。",
            "对方并未泄密。",
            "随后我公开了K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "PROHIBITION_VIOLATION_EVENT_CANDIDATE")
        self.assertEqual(row["latest_evidence"]["exception_condition_state_before_act"],
                         "EXCEPTION_CONDITION_NOT_MET_CANDIDATE")

    def test_action_with_unresolved_exception_is_not_called_definite_violation(self):
        row = self._audit([
            "除非对方先泄密，否则绝不公开K-7789名单。",
            "我公开了K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")

    def test_exception_condition_met_only_after_action_is_not_retroactive(self):
        row = self._audit([
            "除非对方先泄密，否则绝不公开K-7789名单。",
            "我公开了K-7789名单。",
            "后来对方才泄密。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")
        self.assertTrue(row["latest_evidence"]["exception_condition_met_only_after_act"])

    def test_condition_for_a_different_actor_does_not_activate_exception(self):
        row = self._audit([
            "除非对方先泄密，否则绝不公开K-7789名单。",
            "记者先泄密了。",
            "我公开了K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")

    def test_hypothetical_condition_does_not_activate_exception(self):
        row = self._audit([
            "除非对方先泄密，否则绝不公开K-7789名单。",
            "如果对方先泄密，情况就不同了。",
            "我公开了K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")

    def test_reported_condition_does_not_activate_exception(self):
        row = self._audit([
            "除非对方先泄密，否则绝不公开K-7789名单。",
            "据说对方先泄密了。",
            "我公开了K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")

    def test_condition_and_action_in_same_clause_respect_word_order(self):
        row = self._audit([
            "除非对方先泄密，否则绝不公开K-7789名单。",
            "对方先泄密了，我随后公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")

    def test_condition_after_action_in_same_clause_does_not_apply(self):
        row = self._audit([
            "除非对方先泄密，否则绝不公开K-7789名单。",
            "我先公开K-7789名单，对方随后才泄密。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")

    def test_suffix_unless_clause_is_parsed(self):
        row = self._audit([
            "绝不公开K-7789名单，除非对方先泄密。",
            "对方先泄密了。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")
        self.assertEqual(row["exception_condition"]["placement"], "suffix")

    def test_unsupported_condition_stays_unresolved(self):
        row = self._audit([
            "除非出现不可预见的特殊情况，否则绝不公开K-7789名单。",
            "我公开了K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")
        self.assertEqual(row["exception_condition"]["parse_status"], "CONDITION_UNRESOLVED")

    def test_condition_evidence_does_not_cross_scene(self):
        text = (
            "第一章\n\n除非对方先泄密，否则绝不公开K-7789名单。\n\n"
            "***\n\n对方先泄密了。\n\n***\n\n我公开K-7789名单。"
        )
        report = audit_text(text)
        self.assertEqual(len(report["scenes"]), 3)
        first = report["scenes"][0]["prohibition_violation"]["prohibitions"][0]
        self.assertEqual(first["status"], "PROHIBITION_WITHOUT_LATER_EVIDENCE")
        self.assertEqual(first["exception_condition_timeline"], [])

    def test_unconditional_prohibition_behavior_remains_unchanged(self):
        row = self._audit([
            "不得交出K-7789名单。",
            "他把K-7789名单交给了记者。",
        ])["prohibitions"][0]
        self.assertIsNone(row["exception_condition"])
        self.assertEqual(row["status"], "PROHIBITION_VIOLATION_EVENT_CANDIDATE")


    def test_scene_audit_exports_prohibition_ledger(self):
        report = audit_text(
            "第一章\n\n不得交出K-7789名单。\n\n他把K-7789名单交给记者。"
        )
        scene = report["scenes"][0]
        self.assertIn("prohibition_violation", scene)
        self.assertEqual(report["summary"]["scene_prohibitions"], 1)
        self.assertEqual(scene["prohibition_violation"]["prohibitions"][0]["status"],
                         "PROHIBITION_VIOLATION_EVENT_CANDIDATE")


    def test_and_exception_requires_every_condition_to_be_met_first(self):
        row = self._audit([
            "除非对方先泄密且甲方先交付，否则绝不公开K-7789名单。",
            "对方先泄密了。",
            "甲方先交付了。",
            "随后我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["exception_condition"]["operator"], "AND")
        self.assertEqual(row["exception_condition"]["condition_count"], 2)
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")
        self.assertEqual(
            row["latest_evidence"]["exception_condition_state_before_act"],
            "EXCEPTION_CONDITION_MET_CANDIDATE",
        )

    def test_and_exception_does_not_apply_when_only_one_condition_is_met(self):
        row = self._audit([
            "除非对方先泄密且甲方先交付，否则绝不公开K-7789名单。",
            "对方先泄密了。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")

    def test_and_exception_stays_inactive_when_one_condition_is_explicitly_false(self):
        row = self._audit([
            "除非对方先泄密且甲方先交付，否则绝不公开K-7789名单。",
            "对方先泄密了。",
            "甲方并未交付。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "PROHIBITION_VIOLATION_EVENT_CANDIDATE")
        self.assertEqual(row["latest_evidence"]["exception_condition_state_before_act"],
                         "EXCEPTION_CONDITION_NOT_MET_CANDIDATE")

    def test_or_exception_applies_when_one_branch_is_met(self):
        row = self._audit([
            "除非对方先泄密或甲方先交付，否则绝不公开K-7789名单。",
            "甲方先交付了。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["exception_condition"]["operator"], "OR")
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")

    def test_or_exception_stays_inactive_only_when_every_branch_is_false(self):
        row = self._audit([
            "除非对方先泄密或甲方先交付，否则绝不公开K-7789名单。",
            "对方并未泄密。",
            "甲方并未交付。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "PROHIBITION_VIOLATION_EVENT_CANDIDATE")

    def test_mixed_and_or_expression_is_not_guessed(self):
        row = self._audit([
            "除非对方先泄密且甲方先交付或乙方先付款，否则绝不公开K-7789名单。",
            "对方先泄密了。",
            "甲方先交付了。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["exception_condition"]["parse_status"], "CONDITION_UNRESOLVED")
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")

    def test_condition_object_identifier_must_match_exactly(self):
        row = self._audit([
            "除非对方先泄密K-7789名单，否则绝不公开K-7789名单。",
            "对方先泄密B-9912名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")
        self.assertEqual(row["exception_condition_timeline"], [])

    def test_condition_object_identifier_match_can_activate_exception(self):
        row = self._audit([
            "除非对方先泄密K-7789名单，否则绝不公开K-7789名单。",
            "对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")
        self.assertEqual(row["exception_condition_timeline"][0]["binding_keys"]["identifier"],
                         ["k-7789"])

    def test_temporal_scope_anchor_must_reappear_in_condition_evidence(self):
        row = self._audit([
            "除非对方在周五前先泄密，否则绝不公开K-7789名单。",
            "对方先泄密了。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")
        self.assertEqual(row["exception_condition_timeline"], [])

    def test_relative_weekday_scope_remains_unresolved_without_calendar_anchor(self):
        row = self._audit([
            "除非对方在周五前先泄密，否则绝不公开K-7789名单。",
            "对方周五前先泄密了。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")
        self.assertEqual(row["exception_condition_timeline"], [])

    def test_absolute_date_before_deadline_activates_exception(self):
        row = self._audit([
            "除非对方在2026年12月5日前先泄密，否则绝不公开K-7789名单。",
            "2026年12月4日，对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")
        evidence = row["exception_condition_timeline"][0]
        self.assertEqual(evidence["temporal_scope_validation"], "TEMPORAL_SCOPE_VALID")
        self.assertEqual(evidence["temporal_scope_detail"]["evidence_dates"], ["2026-12-04"])

    def test_absolute_date_after_deadline_does_not_activate_exception(self):
        row = self._audit([
            "除非对方在2026-12-05前先泄密，否则绝不公开K-7789名单。",
            "2026-12-06，对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")
        self.assertEqual(row["exception_condition_timeline"], [])

    def test_absolute_date_on_deadline_is_not_before_deadline(self):
        row = self._audit([
            "除非对方在2026年12月5日前先泄密，否则绝不公开K-7789名单。",
            "2026年12月5日，对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")

    def test_absolute_date_on_same_day_scope_is_valid(self):
        row = self._audit([
            "除非对方在2026年12月5日当天先泄密，否则绝不公开K-7789名单。",
            "2026年12月5日，对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")



    def test_relative_tomorrow_before_deadline_uses_prior_scene_calendar_anchor(self):
        row = self._audit([
            "除非对方明天前先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2026年12月5日。",
            "2026年12月5日，对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")
        evidence = row["exception_condition_timeline"][0]
        self.assertEqual(evidence["temporal_scope_validation"], "TEMPORAL_SCOPE_VALID")
        self.assertEqual(evidence["temporal_scope_detail"]["deadline"], "2026-12-06")
        self.assertEqual(evidence["calendar_anchor"], "2026-12-05")

    def test_relative_tomorrow_event_date_can_be_derived_from_anchor(self):
        row = self._audit([
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2026-12-05。",
            "明天，对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")
        evidence = row["exception_condition_timeline"][0]
        self.assertEqual(evidence["temporal_scope_detail"]["operator"], "ON")
        self.assertEqual(evidence["temporal_scope_detail"]["evidence_dates"], ["2026-12-06"])

    def test_relative_deadline_does_not_include_tomorrow_itself(self):
        row = self._audit([
            "除非对方明天前先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2026年12月5日。",
            "2026年12月6日，对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")
        self.assertEqual(row["exception_condition_timeline"], [])

    def test_three_days_after_handles_leap_day_and_month_boundary(self):
        row = self._audit([
            "除非对方三天后先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2024年2月27日。",
            "三天后，对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")
        evidence = row["exception_condition_timeline"][0]
        self.assertEqual(evidence["temporal_scope_detail"]["deadline"], "2024-03-01")
        self.assertEqual(evidence["temporal_scope_detail"]["evidence_dates"], ["2024-03-01"])

    def test_chinese_numeral_day_offset_is_parsed(self):
        row = self._audit([
            "除非对方十二天后先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2024年12月20日。",
            "十二天后，对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")
        self.assertEqual(
            row["exception_condition_timeline"][0]["temporal_scope_detail"]["deadline"],
            "2025-01-01",
        )

    def test_relative_date_can_cross_year_boundary(self):
        row = self._audit([
            "除非对方三天后先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2024年12月29日。",
            "三天后，对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")
        self.assertEqual(
            row["exception_condition_timeline"][0]["temporal_scope_detail"]["deadline"],
            "2025-01-01",
        )

    def test_conflicting_prior_calendar_anchors_remain_unresolved(self):
        row = self._audit([
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2026年12月5日。",
            "当前日期是2026年12月7日。",
            "明天，对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")
        self.assertEqual(row["exception_condition_timeline"], [])

    def test_calendar_anchor_after_condition_evidence_is_not_used_retroactively(self):
        row = self._audit([
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。",
            "明天，对方先泄密K-7789名单。",
            "今天是2026年12月5日。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")
        self.assertEqual(row["exception_condition_timeline"], [])

    def test_invalid_calendar_anchor_is_ignored(self):
        row = self._audit([
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2026年2月30日。",
            "明天，对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")
        self.assertEqual(row["exception_condition_timeline"], [])

    def test_relative_date_cannot_borrow_calendar_anchor_from_another_scene(self):
        report = audit_text(
            "第一章\\n\\n"
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。\\n\\n"
            "我公开K-7789名单。\\n\\n***\\n\\n"
            "今天是2026年12月5日。\\n\\n"
            "明天，对方先泄密K-7789名单。"
        )
        first_scene = report["scenes"][0]
        self.assertEqual(
            first_scene["prohibition_violation"]["prohibitions"][0]["status"],
            "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE",
        )

    def test_explicit_calendar_correction_supersedes_conflicting_prior_anchor(self):
        row = self._audit([
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2026年12月5日。",
            "更正：今天是2026年12月6日。",
            "明天，对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")
        evidence = row["exception_condition_timeline"][0]
        self.assertEqual(evidence["calendar_anchor"], "2026-12-06")
        detail = evidence["temporal_scope_detail"]
        self.assertTrue(detail["calendar_anchor_correction_applied"])
        self.assertEqual(
            detail["calendar_anchor_correction_history"][-1]["replacement_date"],
            "2026-12-06",
        )

    def test_invalid_calendar_correction_blocks_stale_anchor_fallback(self):
        ordered = [
            (1, 1, "今天是2026年12月5日"),
            (2, 1, "更正：今天是2026年2月30日"),
        ]
        anchor = _calendar_anchor_before(ordered, len(ordered))
        self.assertEqual(anchor["status"], "INVALID")
        self.assertEqual(anchor["reason"], "invalid_prior_explicit_calendar_anchor")

    def test_later_valid_correction_recovers_from_invalid_anchor(self):
        ordered = [
            (1, 1, "今天是2026年12月5日"),
            (2, 1, "更正：今天是2026年2月30日"),
            (3, 1, "再次更正：今天是2026年12月6日"),
        ]
        anchor = _calendar_anchor_before(ordered, len(ordered))
        self.assertEqual(anchor["status"], "RESOLVED")
        self.assertEqual(anchor["date_iso"], "2026-12-06")
        self.assertTrue(anchor["correction_applied"])

    def test_uncorrected_distinct_calendar_anchors_still_conflict(self):
        ordered = [
            (1, 1, "今天是2026年12月5日"),
            (2, 1, "当前日期是2026年12月7日"),
        ]
        anchor = _calendar_anchor_before(ordered, len(ordered))
        self.assertEqual(anchor["status"], "CONFLICT")

    def test_relative_and_absolute_event_dates_must_agree(self):
        row = self._audit([
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2026年12月5日。",
            "明天（2026年12月7日），对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(
            row["status"],
            "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE",
        )
        self.assertEqual(row["exception_condition_timeline"], [])

    def test_correction_after_condition_event_does_not_rewrite_earlier_event(self):
        row = self._audit([
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2026年12月5日。",
            "明天，对方先泄密K-7789名单。",
            "更正：今天是2026年12月6日。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")
        evidence = row["exception_condition_timeline"][0]
        self.assertEqual(evidence["temporal_scope_detail"]["calendar_anchor"], "2026-12-05")

    def test_temporal_audit_exposes_conflicting_anchor_diagnostic(self):
        row = self._audit([
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2026年12月5日。",
            "当前日期是2026年12月7日。",
            "明天，对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["exception_condition_timeline"], [])
        self.assertEqual(len(row["temporal_checks"]), 1)
        check = row["temporal_checks"][0]
        self.assertEqual(check["temporal_status"], "TEMPORAL_SCOPE_UNRESOLVED")
        self.assertEqual(check["calendar_anchor_status"], "CONFLICT")
        self.assertEqual(check["calendar_anchor_dates"], ["2026-12-05", "2026-12-07"])

    def test_temporal_audit_exposes_invalid_anchor_without_old_date_fallback(self):
        row = self._audit([
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2026年12月5日。",
            "更正：今天是2026年2月30日。",
            "明天，对方先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        check = row["temporal_checks"][0]
        self.assertEqual(check["calendar_anchor_status"], "INVALID")
        self.assertIsNone(check["calendar_anchor_date"])
        self.assertEqual(check["reason"], "invalid_prior_explicit_calendar_anchor")

    def test_temporal_audit_keeps_anchor_date_at_event_time(self):
        row = self._audit([
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2026年12月5日。",
            "明天，对方先泄密K-7789名单。",
            "更正：今天是2026年12月6日。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["temporal_checks"][0]["calendar_anchor_date"], "2026-12-05")
        self.assertEqual(row["temporal_checks"][0]["paragraph"], 3)

    def test_same_clause_calendar_anchor_before_event_is_accepted(self):
        row = self._audit([
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2026年12月5日，对方明天先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE", msg=str(row))
        check = row["temporal_checks"][0]
        self.assertEqual(check["temporal_status"], "TEMPORAL_SCOPE_VALID")
        self.assertEqual(check["calendar_anchor_status"], "RESOLVED")
        self.assertEqual(check["calendar_anchor_date"], "2026-12-05")
        source = check["temporal_scope_detail"]["calendar_anchor_source"]
        self.assertEqual(source["paragraph"], 2)
        self.assertLess(source["position"], check["position"])

    def test_same_clause_calendar_anchor_after_event_is_not_used(self):
        row = self._audit([
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。",
            "对方明天先泄密K-7789名单，今天是2026年12月5日。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")
        self.assertEqual(row["exception_condition_timeline"], [])
        check = row["temporal_checks"][0]
        self.assertEqual(check["temporal_status"], "TEMPORAL_SCOPE_UNRESOLVED")
        self.assertEqual(check["calendar_anchor_status"], "MISSING")
        self.assertIsNone(check["calendar_anchor_date"])
        self.assertGreater(check["position"], 0)

    def test_same_clause_explicit_correction_before_event_uses_corrected_date(self):
        row = self._audit([
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。",
            "今天是2026年12月5日，更正：今天是2026年12月6日，对方明天先泄密K-7789名单。",
            "我公开K-7789名单。",
        ])["prohibitions"][0]
        self.assertEqual(row["status"], "EXCEPTION_APPLIES_CANDIDATE")
        check = row["temporal_checks"][0]
        self.assertEqual(check["calendar_anchor_date"], "2026-12-06")
        self.assertTrue(check["temporal_scope_detail"]["calendar_anchor_correction_applied"])
        self.assertEqual(check["temporal_scope_detail"]["calendar_anchor_source"]["paragraph"], 2)
    def test_weekday_and_month_end_scopes_remain_unresolved(self):
        for scope in ("下周五前", "月底前"):
            row = self._audit([
                f"除非对方在{scope}先泄密K-7789名单，否则绝不公开K-7789名单。",
                "今天是2026年12月5日。",
                "2026年12月5日，对方先泄密K-7789名单。",
                "我公开K-7789名单。",
            ])["prohibitions"][0]
            self.assertEqual(row["status"], "CONDITIONAL_RULE_ACT_WITH_UNRESOLVED_EXCEPTION_CANDIDATE")

    def test_summary_counts_multi_condition_exception_logic(self):
        text = (
            "第一章\n\n"
            "除非对方先泄密且甲方先交付，否则绝不公开K-7789名单。\n\n"
            "对方先泄密了。\n\n甲方先交付了。\n\n我公开K-7789名单。"
        )
        summary = audit_text(text)["summary"]
        self.assertEqual(summary["conditional_prohibition_multi_condition_rules"], 1)
        self.assertEqual(summary["conditional_prohibition_and_rules"], 1)
        self.assertEqual(summary["conditional_prohibition_or_rules"], 0)



if __name__ == "__main__":
    unittest.main()
