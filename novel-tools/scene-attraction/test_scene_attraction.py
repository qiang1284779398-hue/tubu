# -*- coding: utf-8 -*-
import unittest
from scene_attraction import audit_text, markdown_report, split_chapters, split_scenes, split_scenes_detailed, tokenize, overlap_metrics, backend_info, nonadjacent_repeat_candidates, state_delta_repeat_candidates, state_delta_fingerprint, state_delta_classes, normalized_state_delta_repeat_candidates, information_progression_candidates

class SceneAttractionTests(unittest.TestCase):
    def test_chapter_split(self):
        text = "第一章 开始\n\n他推开门。\n\n第二章 结束\n\n她转身离开。"
        self.assertEqual(len(split_chapters(text)), 2)

    def test_explicit_scene_split(self):
        text = "他走进大厅。\n\n有人拦住他。\n\n***\n\n另一边，门外下起雨。\n\n她拿出手机。"
        scenes = split_scenes(text)
        self.assertEqual(len(scenes), 2)
        self.assertEqual(scenes[1][1], "HIGH")

    def test_exposition_only_warns(self):
        text = "第一章\n\n所谓古董鉴定，就是通过器物的形制和工艺判断年代。\n\n一般而言，市场里有很多不同门类。\n\n众所周知，收藏行业历史悠久。"
        report = audit_text(text)
        self.assertEqual(report["scenes"][0]["status"], "WARN")
        self.assertIn("POSSIBLE_EXPOSITION_ONLY", report["scenes"][0]["flags"])

    def test_evidence_is_from_body(self):
        text = "第一章\n\n罗青推开门，走进大厅。\n\n卖家拒绝展示，竞争者突然提高报价。\n\n罗青决定当众验证，结果卖家退开了。"
        report = audit_text(text)
        scene = report["scenes"][0]
        self.assertTrue(scene["evidence"]["action"])
        self.assertTrue(scene["evidence"]["result"])
        self.assertEqual(scene["boundary_confidence"], "LOW")

    def test_scene_role_is_only_a_candidate(self):
        text = "第一章\n\n罗青调查账本，发现一条线索。\n\n他继续核对记录，终于查到交易日期。"
        scene = audit_text(text)["scenes"][0]
        self.assertEqual(scene["primary_role_candidate"], "investigation")
        self.assertIn("investigation", scene["role_candidates"])

    def test_action_without_late_change_is_flagged(self):
        text = "第一章\n\n罗青冲进大厅，抓住桌沿。\n\n他拔出手机，决定立刻打电话。"
        scene = audit_text(text)["scenes"][0]
        self.assertIn("NO_LATE_CHANGE_SIGNAL", scene["flags"])

    def test_three_adjacent_same_role_candidate_is_flagged(self):
        text = (
            "第一章\n\n罗青调查账本，发现一条线索。\n\n***\n\n"
            "他调查仓库，核对门口记录。\n\n***\n\n"
            "他继续调查名单，发现另一个名字。"
        )
        report = audit_text(text)
        self.assertEqual(report["summary"]["same_role_runs"], 1)
        self.assertTrue(all("THREE_PLUS_SCENES_SAME_ROLE_CANDIDATE" in s["flags"]
                            for s in report["scenes"]))

    def test_textual_transition_has_boundary_evidence(self):
        text = "罗青推开大厅的门。\n\n卖家拒绝展示账本。\n\n两人争执起来。\n\n与此同时，另一边的仓库里，保安打开了监控。"
        scenes = split_scenes_detailed(text)
        self.assertEqual(len(scenes), 2)
        self.assertEqual(scenes[1][1]["confidence"], "MEDIUM")
        self.assertIn("与此同时", scenes[1][1]["cue"])

    def test_vague_time_phrase_alone_does_not_split(self):
        text = "罗青走进大厅。\n\n卖家拒绝报价。\n\n两人争执起来。\n\n半小时后，他终于冷静下来。"
        self.assertEqual(len(split_scenes(text)), 1)

    def test_scene_ids_are_unique_across_chapters(self):
        text = (
            "第一章 开始\n\n罗青调查账本，发现一条线索。\n\n***\n\n"
            "他调查仓库，核对门口记录。\n\n"
            "第二章 继续\n\n他继续调查名单，发现另一个名字。"
        )
        report = audit_text(text)
        ids = [scene["scene_id"] for scene in report["scenes"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(report["summary"]["same_role_runs"], 0)

    def test_no_cross_chapter_adjacent_overlap_warning(self):
        text = (
            "第一章 开始\n\n罗青调查账本，发现一条线索。\n\n"
            "第二章 继续\n\n罗青调查账本，发现一条线索。"
        )
        report = audit_text(text)
        self.assertEqual(report["summary"]["repeat_warnings"], 0)
        self.assertEqual(report["summary"]["exact_duplicates"], 0)

    def test_optional_backend_is_reported(self):
        info = backend_info()
        self.assertIn(info["tokenizer"], {"jieba", "regex_fallback"})
        self.assertIn(info["fuzzy_matcher"], {"rapidfuzz", "difflib_fallback"})
        report = audit_text("第一章\n\n罗青推开门，调查账本。")
        self.assertIn("analysis_backend", report)

    def test_chinese_tokenizer_returns_useful_terms(self):
        tokens = tokenize("罗青走进古董市场，调查一份交易账本。")
        self.assertTrue(tokens)
        self.assertIn("古董", tokens)
        self.assertIn("市场", tokens)
        self.assertIn("调查", tokens)

    def test_similarity_metrics_are_bounded(self):
        metrics = overlap_metrics(
            "罗青在古董市场调查账本，发现交易记录。",
            "罗青调查市场账本，找到了交易记录。"
        )
        for key in ("token_jaccard", "weighted_jaccard",
                    "sequence_similarity", "combined_similarity"):
            self.assertGreaterEqual(metrics[key], 0.0)
            self.assertLessEqual(metrics[key], 1.0)

    def _candidate_scene(self, scene_id, body, roles=None, values=None, chars=420):
        return {
            "scene_id": scene_id,
            "characters": chars,
            "_body_for_compare": body,
            "role_candidates": roles or ["transaction"],
            "value_candidates": values or ["conflict", "information"],
            "excerpt": body[:180],
        }

    def test_nonadjacent_rewritten_scene_pattern_is_detected(self):
        first = self._candidate_scene(
            "CH001_SC001",
            "antique market seller receipt bronze seal appraisal auction price evidence buyer refuses")
        middle = self._candidate_scene(
            "CH001_SC002",
            "rain starts outside station detective receives unrelated phone message")
        later = self._candidate_scene(
            "CH001_SC003",
            "antique market dealer receipt bronze seal appraisal auction price evidence customer refuses")
        found = nonadjacent_repeat_candidates([first, middle, later])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["left"], "CH001_SC001")
        self.assertEqual(found[0]["right"], "CH001_SC003")
        self.assertEqual(found[0]["intervening_scenes"], 1)
        self.assertIn("transaction", found[0]["shared_role_candidates"])
        self.assertIn("evidence", found[0]["shared_terms"])

    def test_recurring_character_name_alone_is_not_repeat(self):
        first = self._candidate_scene(
            "CH001_SC001",
            "luoqing climbs mountain rescues injured climber carries medical supplies",
            roles=["relationship"], values=["emotion", "relationship"])
        middle = self._candidate_scene("CH001_SC002", "storm hits village power outage")
        later = self._candidate_scene(
            "CH001_SC003",
            "luoqing repairs radio generator restores electricity contacts rescue team",
            roles=["relationship"], values=["emotion", "relationship"])
        found = nonadjacent_repeat_candidates([first, middle, later])
        self.assertEqual(found, [])

    def test_chinese_nonadjacent_pattern_detected_without_jieba(self):
        body_a = ("古董市场卖家拒绝出示收据。青铜印章鉴定记录显示年代。"
                  "买家提出交易条件，卖家拒绝报价。") * 4
        body_b = ("古董市场商户拒绝提供收据。青铜印章鉴定记录确认年代。"
                  "顾客提出交易条件，商户拒绝报价。") * 4
        first = self._candidate_scene("CH001_SC001", body_a, chars=420)
        middle = self._candidate_scene("CH001_SC002", "雨夜车站有人等待消息")
        later = self._candidate_scene("CH001_SC003", body_b, chars=420)
        found = nonadjacent_repeat_candidates([first, middle, later])
        self.assertEqual(len(found), 1)

    def test_nonadjacent_repeat_ignores_short_scenes(self):
        first = self._candidate_scene("CH001_SC001", "antique market receipt bronze seal appraisal auction", chars=180)
        middle = self._candidate_scene("CH001_SC002", "unrelated short bridge scene", chars=120)
        later = self._candidate_scene("CH001_SC003", "antique market dealer receipt bronze seal appraisal auction", chars=190)
        self.assertEqual(nonadjacent_repeat_candidates([first, middle, later]), [])

    def test_nonadjacent_detection_does_not_cross_chapters(self):
        text = (
            "第一章 开始\n\n罗青调查账本，发现交易记录。\n\n***\n\n"
            "他走到街边，接到一通电话。\n\n"
            "第二章 继续\n\n罗青调查账本，发现交易记录。"
        )
        report = audit_text(text)
        self.assertEqual(report["summary"]["nonadjacent_repeat_warnings"], 0)

    def test_state_change_evidence_detects_five_dimensions(self):
        text = (
            "第一章\n\n"
            "罗青改变目标，决定转而寻找失踪的账本。\n\n"
            "***\n\n"
            "他拿到关键钥匙，交出此前保管的合同。\n\n"
            "***\n\n"
            "调查终于查明账本被调包的真相。\n\n"
            "***\n\n"
            "同伴背叛了罗青，两人关系破裂。\n\n"
            "***\n\n"
            "罗青身份暴露，被警方盯上。"
        )
        report = audit_text(text)
        dims = set()
        evidence = {}
        for scene in report["scenes"]:
            dims.update(scene["state_change_dimensions"])
            evidence.update(scene["state_changes"])
        self.assertTrue({"goal", "resource", "information", "relationship", "risk"}.issubset(dims))
        self.assertTrue(all(evidence[key] for key in dims))

    def test_topic_mention_alone_is_not_state_change(self):
        text = (
            "第一章\n\n" +
            ("他一直想获得更多资源，也担心身份暴露，并且思考是否信任同伴。"
             "他知道账本里有信息，也有自己的目标。") * 12
        )
        scene = audit_text(text)["scenes"][0]
        self.assertEqual(scene["state_change_dimensions"], [])
        self.assertIn("NO_EXPLICIT_STATE_CHANGE_DETECTED", scene["flags"])

    def test_fear_or_intention_is_not_completed_state_change(self):
        text = (
            "第一章\n\n" +
            ("他担心身份暴露，也想获得资源，还在考虑是否信任同伴。") * 12
        )
        scene = audit_text(text)["scenes"][0]
        self.assertEqual(scene["state_change_dimensions"], [])
    
    def test_base_state_changes_filter_long_distance_hypothetical_and_rumour(self):
        text = (
            "第一章\n\n"
            "如果调查组查明账本被调包，就会启动复核程序。\n\n"
            "传闻同伴背叛了罗青，把撤离路线交给追捕者。"
        )
        scene = audit_text(text)["scenes"][0]
        self.assertEqual(scene["state_change_dimensions"], [])

    def test_base_state_change_keeps_asserted_fact_after_adversative(self):
        text = (
            "第一章\n\n"
            "董事会拟让林岚交出钥匙，但罗青已经拿到关键钥匙。"
        )
        scene = audit_text(text)["scenes"][0]
        self.assertIn("resource", scene["state_change_dimensions"])
        hit = scene["state_changes"]["resource"][0]
        self.assertIn("拿到", hit["trigger"])

    def test_state_change_report_keeps_body_evidence(self):
        text = "第一章\n\n罗青终于查明账本被调包，拿到了新的证据。"
        scene = audit_text(text)["scenes"][0]
        self.assertIn("information", scene["state_changes"])
        evidence = scene["state_changes"]["information"][0]
        self.assertEqual(evidence["trigger"], "查明")
        self.assertIn("账本被调包", evidence["quote"])

    def test_missing_state_change_gets_its_own_review_flag(self):
        text = "第一章\n\n" + ("罗青走进大厅，坐在椅子上，看着窗外的雨。") * 24
        scene = audit_text(text)["scenes"][0]
        self.assertIn("NO_EXPLICIT_STATE_CHANGE_DETECTED", scene["flags"])
        # This new flag alone is not part of the hard-WARN set.

    def test_scene_progression_detects_ordered_action_then_outcome(self):
        text = (
            "第一章\n\n罗青冲进仓库，抓住账本。\n\n"
            "卖家认输了，交易终于成交了。\n\n"
            "随后调查终于查明账本属于失踪买家。"
        )
        scene = audit_text(text)["scenes"][0]
        trace = scene["progression_evidence"]
        self.assertTrue(trace["ordered_action_then_outcome"])
        self.assertEqual(trace["scope"], "single_scene_only")
        self.assertEqual(trace["first_outcome"]["paragraph"], 2)
        self.assertTrue(trace["ordered_outcome_then_followup_change"])

    def test_scene_progression_does_not_infer_desire_or_motivation(self):
        text = "第一章\n\n罗青想赚钱，因为母亲需要手术费。他坐在椅子上。"
        trace = audit_text(text)["scenes"][0]["progression_evidence"]
        self.assertEqual(trace["action_evidence"], [])
        self.assertFalse(trace["ordered_action_then_outcome"])
        self.assertNotIn("desire", trace)

    def test_scene_progression_does_not_join_separate_scenes(self):
        text = (
            "第一章\n\n罗青冲进仓库。\n\n***\n\n"
            "卖家认输了，交易终于成交了。"
        )
        scenes = audit_text(text)["scenes"]
        self.assertEqual(len(scenes), 2)
        self.assertFalse(scenes[0]["progression_evidence"]["ordered_action_then_outcome"])
        self.assertFalse(scenes[1]["progression_evidence"]["ordered_action_then_outcome"])

    def test_scene_progression_reports_missing_later_outcome_without_hard_warning(self):
        text = "第一章\n\n" + ("罗青冲进仓库，抓住门框，环顾四周。\n\n" * 5)
        scene = audit_text(text)["scenes"][0]
        trace = scene["progression_evidence"]
        self.assertTrue(trace["action_evidence"])
        self.assertFalse(trace["ordered_action_then_outcome"])
        # The trace is evidence for review, not an automatic literary verdict.
        self.assertNotIn("ACTION_WITHOUT_OUTCOME_EVIDENCE", scene["flags"])

    def test_state_change_followthrough_links_later_action_by_shared_anchors(self):
        text = (
            "第一章\n\n罗青查明账本属于失踪买家。\n\n"
            "罗青把账本交给警方，随后打开仓库的监控。"
        )
        scene = audit_text(text)["scenes"][0]
        hits = scene["state_change_followthrough"]["information"]
        self.assertTrue(any(hit["corroborated"] for hit in hits))
        linked = next(hit for hit in hits if hit["corroborated"])
        self.assertIn("账本", linked["followthrough_evidence"][0]["shared_anchors"])

    def test_state_change_followthrough_rejects_unrelated_later_action(self):
        text = (
            "第一章\n\n罗青查明账本属于失踪买家。\n\n"
            "另一边，保安推开车门，走进停车场。"
        )
        scene = audit_text(text)["scenes"][0]
        hits = scene["state_change_followthrough"]["information"]
        self.assertFalse(any(hit["corroborated"] for hit in hits))

    def test_terminal_state_change_does_not_require_followthrough(self):
        text = "第一章\n\n罗青终于查明账本属于失踪买家。"
        scene = audit_text(text)["scenes"][0]
        self.assertTrue(scene["state_change_dimensions"])
        self.assertFalse(any(hit["corroborated"]
                             for group in scene["state_change_followthrough"].values()
                             for hit in group))
        self.assertNotIn("STATE_CHANGE_WITHOUT_FOLLOWTHROUGH", scene["flags"])


    def _attach_delta(self, scene, quote, trigger="查明"):
        scene["state_changes"] = {"information": [
            {"paragraph": 1, "trigger": trigger, "quote": quote}]}
        scene["state_change_followthrough"] = {}
        scene["state_delta_fingerprint"] = state_delta_fingerprint(scene)
        return scene

    def test_rewritten_scenes_with_same_state_increment_are_flagged(self):
        a = self._attach_delta(
            self._candidate_scene("CH001_SC001", "警方调查账本编号和交易记录"),
            "警方查明账本被调包，核实账本编号A17和北岸交易记录。", "查明")
        b = self._attach_delta(
            self._candidate_scene("CH001_SC003", "调查人员核实货单编号和仓库记录"),
            "调查人员发现货单遭到替换，确认货单编号A17和北岸交易记录。", "发现")
        middle = self._candidate_scene("CH001_SC002", "雨夜车站有人等待消息")
        found = state_delta_repeat_candidates([a, middle, b])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["matched_dimension"], "information")
        self.assertEqual(found[0]["status"], "REVIEW")

    def test_same_dimension_but_different_objects_is_not_flagged(self):
        a = self._attach_delta(
            self._candidate_scene("CH001_SC001", "警方调查账本编号"),
            "调查人员查明账本编号和交易记录。", "查明")
        b = self._attach_delta(
            self._candidate_scene("CH001_SC003", "医生检查生命体征"),
            "医生确认病人已经脱离危险，检查生命体征。", "确认")
        self.assertEqual(state_delta_repeat_candidates([
            a, self._candidate_scene("CH001_SC002", "middle unrelated"), b]), [])

    def test_shared_character_or_location_alone_is_not_state_delta_repeat(self):
        a = self._attach_delta(
            self._candidate_scene("CH001_SC001", "罗青走进仓库打开门窗"),
            "罗青陷入危险，随后走进仓库打开门窗。", "陷入危险")
        b = self._attach_delta(
            self._candidate_scene("CH001_SC003", "罗青走进仓库打开灯光"),
            "罗青成功脱险，随后走进仓库打开灯光。", "成功脱险")
        self.assertEqual(state_delta_repeat_candidates([
            a, self._candidate_scene("CH001_SC002", "middle unrelated"), b]), [])


    def test_single_shared_place_phrase_is_not_two_independent_anchors(self):
        a = self._attach_delta(
            self._candidate_scene("CH001_SC001", "河西仓库爆炸封路"),
            "罗青陷入绝境，河西仓库的通道被爆炸碎石封死。", "陷入绝境")
        b = self._attach_delta(
            self._candidate_scene("CH001_SC003", "河西仓库火灾扑灭"),
            "罗青成功脱险，河西仓库的火势被消防队彻底扑灭。", "成功脱险")
        self.assertEqual(state_delta_repeat_candidates([
            a, self._candidate_scene("CH001_SC002", "middle unrelated"), b]), [])

    def test_information_progression_is_not_mislabelled_as_repeat(self):
        left_quote = "调查员查明仓库门锁在凌晨被更换，门锁编号K17与维修登记表一致。"
        right_quote = "调查员证实更换仓库门锁的人使用了失窃的维修工牌，编号K17对应维修员周某。"
        left = self._attach_delta(self._candidate_scene("CH001_SC001", left_quote), left_quote, "查明")
        right = self._attach_delta(self._candidate_scene("CH001_SC003", right_quote), right_quote, "证实")
        right["_body_for_compare"] = right_quote
        middle = self._candidate_scene("CH001_SC002", "雨夜车站有人等待消息")
        progression = information_progression_candidates([left, middle, right])
        self.assertEqual(len(progression), 1)
        self.assertEqual(progression[0]["left"], "CH001_SC001")
        self.assertEqual(progression[0]["right"], "CH001_SC003")
        self.assertTrue(progression[0]["new_later_anchors"])
        self.assertEqual(state_delta_repeat_candidates([left, middle, right]), [])

    def test_same_information_increment_without_progression_stays_repeat_candidate(self):
        left_quote = "调查员查明北岸仓库交易流水来自假账本，编号A17与转运单吻合。"
        right_quote = "审计组证实北岸仓库交易流水对应假账本，编号A17与转运单一致。"
        left = self._attach_delta(self._candidate_scene("CH001_SC001", left_quote), left_quote, "查明")
        right = self._attach_delta(self._candidate_scene("CH001_SC003", right_quote), right_quote, "证实")
        right["_body_for_compare"] = right_quote
        middle = self._candidate_scene("CH001_SC002", "雨夜车站有人等待消息")
        self.assertEqual(information_progression_candidates([left, middle, right]), [])
        self.assertEqual(len(state_delta_repeat_candidates([left, middle, right])), 1)

    def test_state_delta_repeat_ignores_short_scenes(self):
        a = self._attach_delta(
            self._candidate_scene("CH001_SC001", "账本被调包", chars=180),
            "账本被调包，警方查明记录。")
        b = self._attach_delta(
            self._candidate_scene("CH001_SC003", "货单被替换", chars=190),
            "货单被替换，调查组发现记录。", "发现")
        self.assertEqual(state_delta_repeat_candidates([
            a, self._candidate_scene("CH001_SC002", "middle"), b]), [])

    def test_state_delta_repeat_does_not_cross_chapters(self):
        text = (
            "第一章\n\n警方查明账本被调包，核实账本编号和交易记录。\n\n"
            "第二章\n\n调查人员发现货单遭到替换，确认货单编号和仓库记录。"
        )
        report = audit_text(text)
        self.assertEqual(report["summary"]["state_delta_repeat_warnings"], 0)


    def test_audit_text_reports_repeated_state_delta_with_body_evidence(self):
        first = "警方查明账本被调包，核实账本编号A17和北岸交易记录。" + ("警方再次核对北岸交易记录A17。") * 32
        middle = "保安在大厅巡逻，检查门锁和照明设备。" * 20
        later = "调查组证实货单遭到替换，核实货单编号A17和北岸交易记录。" + ("调查组再次核对北岸交易记录A17。") * 32
        nl = chr(10)
        text = "第一章" + nl + nl + first + nl + nl + "***" + nl + nl + middle + nl + nl + "***" + nl + nl + later
        report = audit_text(text)
        self.assertEqual(report["summary"]["state_delta_repeat_warnings"], 1)
        item = report["state_delta_repeat_warnings"][0]
        self.assertEqual(item["matched_dimension"], "information")
        self.assertTrue(item["shared_anchors"])
        right = next(scene for scene in report["scenes"] if scene["scene_id"] == item["right"])
        self.assertIn("POSSIBLE_REPEATED_STATE_DELTA", right["flags"])
        self.assertIn(right["status"], {"REVIEW", "WARN"})

    def test_normalized_classes_match_different_surface_objects(self):
        left = "调查员查明甲账本存在一笔未登记的秘密转款，金额与内部审批单不符。"
        right = "审计员查明乙公司的付款凭证存在重复报销，财务入账金额与实际付款对不上。"
        self.assertIn(("information", "financial_record_discrepancy"), state_delta_classes(left))
        self.assertIn(("information", "financial_record_discrepancy"), state_delta_classes(right))

    def test_normalized_classes_do_not_collapse_opposite_or_distinct_changes(self):
        risk_up = "罗青身份暴露，警方已经掌握他的真实姓名。"
        risk_down = "林岚成功脱险，追捕人员失去了她的行踪。"
        info = "法医查明死者的真实死亡时间是周二凌晨。"
        resource = "罗青拿到一辆越野车，获得穿越山路的交通资源。"
        self.assertNotEqual(set(state_delta_classes(risk_up)), set(state_delta_classes(risk_down)))
        self.assertTrue(set(state_delta_classes(info)).isdisjoint(state_delta_classes(resource)))

    def test_unasserted_transition_contexts_are_filtered(self):
        samples = [
            "董事会撤销林岚的数据库权限的提案尚未通过，现有权限仍然有效。",
            "安全屋的位置尚未暴露，外部人员仍不知道具体地址。",
            "甲账本存在重复报销的说法尚未证实，初步核对没有发现差额。",
            "旧档案并未被篡改，所谓缺页只是装订错误。",
            "门禁记录并非值班经理刷卡的说法不成立，录像证实本人到场。",
            "两家商会没有正式结盟，只是在会上讨论了合作可能。",
            "所谓背叛罗青、把路线交给追捕者的传闻已经被证伪。",
            "如果不再寻找失踪者，就转而追查幕后者；但目前营救仍是首要任务。",
            "董事会拟授予林岚临时签字权，方案尚未通过。",
            "只有警报解除，巡逻队才会确认现场安全；现在入侵者仍在楼内。",
            "撤销共同经营协议只是对方提出的条件，双方尚未决裂，协议仍有效。",
            "罗青可能被警方盯上，但目前警方尚未掌握他的住址。",
        ]
        for text in samples:
            with self.subTest(text=text):
                self.assertEqual(state_delta_classes(text), [])

    def test_asserted_transition_still_matches_after_context_guard(self):
        samples = [
            ("调查员查明甲账本存在一笔未登记的秘密转款，金额与审批单不符。",
             ("information", "financial_record_discrepancy")),
            ("保密部门确认安全屋的位置已经暴露，门口摄像头拍到踩点者。",
             ("risk", "concealed_identity_or_location_exposed")),
            ("系统管理员撤销了罗青的数据库权限，他无法读取客户档案。",
             ("resource", "access_right_revoked")),
            ("两家商会正式结盟，共同承担南港航线的运输成本与风险。",
             ("relationship", "alliance_or_shared_operation_formed")),
            ("门禁记录并非值班经理本人刷卡，录像证明当时有人冒用身份。",
             ("information", "false_identity_attribution")),
        ]
        for text, expected in samples:
            with self.subTest(text=text):
                self.assertIn(expected, state_delta_classes(text))

    def test_asserted_fact_after_adversative_is_not_suppressed_by_plan(self):
        text = (
            "董事会拟撤销林岚的数据库权限，但系统管理员已经撤销罗青的数据库权限。"
        )
        self.assertIn(("resource", "access_right_revoked"), state_delta_classes(text))

    def test_asserted_fact_after_adversative_survives_unconfirmed_rumour(self):
        text = (
            "甲账本存在重复报销的传闻尚未证实，但是乙公司的付款凭证确有重复报销，"
            "财务入账金额与实际付款对不上。"
        )
        self.assertIn(("information", "financial_record_discrepancy"),
                      state_delta_classes(text))

    def test_normalized_repeat_candidate_requires_same_narrow_class(self):
        left = {"scene_id":"A", "characters":400,
                "excerpt":"调查员查明甲账本存在一笔未登记的秘密转款，金额与内部审批单不符。"}
        middle = {"scene_id":"M", "characters":400, "excerpt":"雨水落在空荡的站台。"}
        right = {"scene_id":"B", "characters":400,
                 "excerpt":"审计员查明乙公司的付款凭证存在重复报销，财务入账金额与实际付款对不上。"}
        found = normalized_state_delta_repeat_candidates([left, middle, right])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["matched_transition_classes"][0]["class"],
                         "financial_record_discrepancy")


    def test_summary_exposes_conditional_prohibition_exception_counters(self):
        text = (
            "第一章\n\n除非对方先泄密，否则绝不公开K-7789名单。\n\n"
            "对方先泄密了。\n\n我公开K-7789名单。"
        )
        summary = audit_text(text)["summary"]
        self.assertEqual(summary["conditional_prohibition_rules"], 1)
        self.assertEqual(summary["prohibition_exceptions_applied"], 1)
        self.assertGreaterEqual(summary["exception_condition_met_evidence"], 1)

    def test_audit_reports_normalized_state_delta_separately(self):
        first = "调查员查明甲账本存在一笔未登记的秘密转款，金额与内部审批单不符。" + ("他反复核对账目记录，确认审批流程存在问题。") * 20
        middle = "保安在大厅巡逻，检查门锁和照明设备。" * 12
        later = "审计员查明乙公司的付款凭证存在重复报销，财务入账金额与实际付款对不上。" + ("审计人员再次核对付款凭证和入账记录。") * 26
        nl = chr(10)
        text = "第一章" + nl + nl + first + nl + nl + "***" + nl + nl + middle + nl + nl + "***" + nl + nl + later
        self.assertIn(("information", "financial_record_discrepancy"), state_delta_classes(first))
        self.assertIn(("information", "financial_record_discrepancy"), state_delta_classes(later))
        report = audit_text(text)
        self.assertGreaterEqual(
            report["summary"]["normalized_state_delta_repeat_warnings"], 1,
            msg=str([(s["characters"], s["excerpt"][:90]) for s in report["scenes"]])
        )
        item = report["normalized_state_delta_repeat_warnings"][0]
        self.assertEqual(item["flag"], "POSSIBLE_NORMALIZED_STATE_DELTA_REPEAT")
        right = next(scene for scene in report["scenes"] if scene["scene_id"] == item["right"])
        self.assertIn("POSSIBLE_NORMALIZED_STATE_DELTA_REPEAT", right["flags"])


    def test_audit_exposes_information_value_type_candidates(self):
        text = "第一章\n\n" + ("调查员查明事故因为制动系统失灵。维修记录来自全市各区档案室。" * 12)
        report = audit_text(text)
        self.assertIn("information_value_type_counts", report["summary"])
        self.assertIn("information_atom_coverage", report)
        self.assertTrue(all("information_value_type" in row
                            for row in report["information_atom_coverage"]))

    def test_audit_reports_information_reinterpretation_candidates(self):
        first = "调查员查明维修记录来自旧档案室。" + ("他继续核对档案封存记录和交接手续。" * 20)
        second = "调查员查明维修记录其实来自地下档案柜。" + ("他再次核对档案封存记录和交接手续。" * 20)
        text = "第一章\n\n" + first + "\n\n***\n\n" + second
        report = audit_text(text)
        self.assertIn("information_reinterpretation_candidates", report)
        self.assertGreaterEqual(report["summary"]["information_reinterpretation_candidates"], 1)
        self.assertTrue(report["information_reinterpretation_candidates"])
    def test_main_report_includes_cross_paragraph_identity_audit(self):
        report = audit_text("周师傅走进仓库。\n\n他关上门。")
        self.assertIn("cross_paragraph_identity_audit", report)
        self.assertEqual(report["cross_paragraph_identity_audit"]["boundary_count"], 1)
        self.assertEqual(
            report["cross_paragraph_identity_audit"]["boundaries"][0]["status"],
            "UNRESOLVED_CROSS_PARAGRAPH_PRONOUN")

    def test_calendar_anchor_timeline_is_exported_to_json_and_markdown(self):
        text = (
            "第一章\n\n"
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。\n\n"
            "今天是2026年12月5日。\n\n"
            "当前日期是2026年12月7日。\n\n"
            "更正：今天是2026年12月6日。\n\n"
            "明天，对方先泄密K-7789名单。\n\n"
            "我公开K-7789名单。"
        )
        report = audit_text(text)
        scene = report["scenes"][0]
        audit = scene["prohibition_violation"]
        timeline = audit["calendar_anchor_timeline"]
        self.assertEqual(len(timeline), 3)
        self.assertEqual(
            [item["state_after_declaration"] for item in timeline],
            ["RESOLVED", "CONFLICT", "RESOLVED"],
        )
        self.assertEqual(report["summary"]["calendar_anchor_declarations"], 3)
        self.assertEqual(report["summary"]["calendar_anchor_conflicts"], 1)
        self.assertEqual(report["summary"]["calendar_anchor_corrections"], 1)
        markdown = markdown_report(report)
        self.assertIn("日期锚点时间线", markdown)
        self.assertIn("更正记录", markdown)
        self.assertIn("日期条件核验", markdown)

    def test_same_clause_anchor_order_is_visible_in_markdown_report(self):
        text = (
            "第一章\n\n"
            "除非对方明天先泄密K-7789名单，否则绝不公开K-7789名单。\n\n"
            "今天是2026年12月5日，对方明天先泄密K-7789名单。\n\n"
            "我公开K-7789名单。"
        )
        report = audit_text(text)
        markdown = markdown_report(report)
        self.assertIn("日期条件核验", markdown)
        self.assertIn("锚点日期=2026-12-05", markdown)
        self.assertIn("当前有效日期=2026-12-05", markdown)
    def test_no_fake_literary_score(self):
        report = audit_text("第一章\n\n他坐在窗边。")
        self.assertNotIn("score", report)
        self.assertEqual(report["mode"], "heuristic_screening_not_literary_scoring")
        self.assertEqual(report["version"], "1.40.0")


    def test_state_change_effectiveness_is_exposed_in_scene_and_summary(self):
        text = (
            "第一章\n\n罗青拿到合同编号A-7789，合同已经生效。\n\n"
            "合同编号A-7789被撤销，款项未到账。\n\n"
            "合同编号A-7789重新生效，款项已到账。"
        )
        report = audit_text(text)
        scene = report["scenes"][0]
        self.assertIn("state_change_effectiveness", scene)
        self.assertGreaterEqual(scene["state_change_effectiveness"]["candidate_count"], 1)
        self.assertIn("state_change_effectiveness_rows", report["summary"])
        self.assertGreaterEqual(report["summary"]["state_change_effectiveness_rows"], 1)
        self.assertNotIn("STATE_CHANGE_INVALIDATED", scene["flags"])


    def test_followthrough_rejects_same_character_different_object_identifier(self):
        text = (
            "第一章\n\n罗青查明账本编号A-7789属于失踪买家。\n\n"
            "罗青拿起账本编号B-9912，递给警方，警方完成登记入库。"
        )
        scene = audit_text(text)["scenes"][0]
        hits = scene["state_change_followthrough"].get("information", [])
        self.assertFalse(any(hit["corroborated"] for hit in hits))

    def test_followthrough_records_exact_object_binding_when_identifier_matches(self):
        text = (
            "第一章\n\n罗青查明账本编号A-7789属于失踪买家。\n\n"
            "罗青拿起账本编号A-7789，递给警方，警方完成登记入库。"
        )
        scene = audit_text(text)["scenes"][0]
        hits = scene["state_change_followthrough"].get("information", [])
        linked = next(hit for hit in hits if hit["corroborated"])
        binding = linked["followthrough_evidence"][0]["object_binding"]
        self.assertTrue(binding["compatible"])
        self.assertEqual(binding["shared_binding_keys"]["identifier"], ["a-7789"])


if __name__ == "__main__":
    unittest.main()
