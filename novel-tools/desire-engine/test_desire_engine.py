import copy
import unittest
from desire_engine import validate, audit


class DesireEngineTests(unittest.TestCase):
    def data(self):
        return {
            "manuscript": "正文.txt",
            "characters": [{"name": "主角"}, {"name": "对手"}],
            "desires": [
                {"id": "D1", "character": "主角", "want": "拿到账册", "stakes": "坐牢",
                 "cost": "暴露秘密", "strategy": "潜入", "active_chapters": [1, 3]},
                {"id": "D2", "character": "对手", "want": "销毁账册", "stakes": "失去职位",
                 "cost": "牺牲盟友", "strategy": "调走守卫", "active_chapters": [1, 3]}
            ],
            "actions": [
                {"id": "A1", "desire_id": "D1", "chapter": 1, "action": "潜入取钥匙",
                 "strategy_before": "潜入", "strategy_after": "潜入", "goal_progress_before": 10, "goal_progress_after": 10, "pressure_before": 20, "pressure_after": 20, "choice_made": "冒险独自潜入", "cost_paid": "门锁撬痕暴露行动路线", "cost_evidence": "守卫发现门锁被动过，立刻记下了门锁上的新划痕", "immediate_result": "钥匙到手", "dramatic_consequence": "守卫开始追查钥匙失窃，主角潜入的时间窗口缩短", "consequence_evidence": "守卫开始追查钥匙失窃，主角潜入的时间窗口缩短", "evidence_quote": "主角把钥匙塞进袖口",
                 "state_before_evidence": "守卫把钥匙挂在腰间", "state_after_evidence": "主角把钥匙塞进袖口",
                 "state_before": {"钥匙": "守卫腰间", "风险": "未暴露"},
                 "state_after": {"钥匙": "主角手中", "风险": "锁被动过，可能暴露"}},
                {"id": "A2", "desire_id": "D2", "chapter": 2, "action": "调走守卫",
                 "strategy_before": "调走守卫", "strategy_after": "调走守卫", "goal_progress_before": 10, "goal_progress_after": 10, "pressure_before": 20, "pressure_after": 20, "choice_made": "调走守卫并承担副手起疑", "cost_paid": "副手开始怀疑调令来源，对手失去副手信任", "cost_evidence": "副手盯着那张调令，没有像往常一样应声退下", "immediate_result": "仓库空档", "dramatic_consequence": "副手开始暗中调查调令来源，对手内部出现裂缝", "consequence_evidence": "副手开始暗中调查调令来源，对手内部出现裂缝", "evidence_quote": "对手命令守卫全部去东门集合",
                 "state_before_evidence": "守卫仍在仓库门口值守", "state_after_evidence": "守卫全部去东门集合",
                 "state_before": {"守卫": "仓库值守", "风险": "行动未被怀疑"},
                 "state_after": {"守卫": "东门集合", "风险": "副手开始怀疑"}}
            ],
            "conflicts": [{"desire_a": "D1", "desire_b": "D2", "collision": "争夺账册",
                           "consequence": "双方摊牌"}]
        }

    def test_valid(self):
        self.assertEqual(validate(self.data()), [])

    def test_evidence_found(self):
        d = self.data()
        manuscript = "守卫把钥匙挂在腰间。主角把钥匙塞进袖口。守卫仍在仓库门口值守。对手命令守卫全部去东门集合。守卫全部去东门集合。钥匙仍在主角手中。账册柜的门被钥匙打开。守卫开始追查钥匙失窃，主角潜入的时间窗口缩短。副手开始暗中调查调令来源，对手内部出现裂缝。主角必须在守卫赶到前找到原始账册。"
        self.assertFalse(any(x["code"] == "EVIDENCE_NOT_FOUND"
                             for x in audit(d, manuscript)["findings"]))

    def test_missing_quote(self):
        d = self.data()
        d["actions"][0]["evidence_quote"] = "这段内容根本没有出现在正文里面"
        report = audit(d, "守卫把钥匙挂在腰间。主角把钥匙塞进袖口。守卫仍在仓库门口值守。对手命令守卫全部去东门集合。守卫全部去东门集合。钥匙仍在主角手中。账册柜的门被钥匙打开。守卫开始追查钥匙失窃，主角潜入的时间窗口缩短。副手开始暗中调查调令来源，对手内部出现裂缝。主角必须在守卫赶到前找到原始账册。")
        self.assertTrue(any(x["code"] == "EVIDENCE_NOT_FOUND" for x in report["findings"]))

    def test_no_agency(self):
        d = self.data()
        d["actions"] = [d["actions"][1]]
        self.assertTrue(any(x["code"] == "DESIRE_WITHOUT_AGENCY"
                            for x in audit(d, "主角把钥匙塞进袖口")[ "findings"]))

    def test_passenger(self):
        d = self.data()
        d["characters"].append({"name": "路人"})
        self.assertTrue(any(x["code"] == "PASSENGER_CHARACTER"
                            for x in audit(d, "主角把钥匙塞进袖口")["findings"]))

    def test_fake_conflict(self):
        d = self.data()
        d["desires"][1]["want"] = "拿到账册"
        d["desires"][1]["stakes"] = "坐牢"
        self.assertTrue(any(x["code"] == "FAKE_CONFLICT"
                            for x in audit(d, "主角把钥匙塞进袖口")["findings"]))

    def test_empty_shell_rejected(self):
        d = {"manuscript": "正文.txt", "characters": [], "desires": [], "actions": [], "conflicts": []}
        self.assertTrue(validate(d))

    def test_top_level_arrays_required(self):
        d = self.data()
        d["actions"] = {}
        self.assertTrue(any("actions 必须是数组" in e for e in validate(d)))

    def test_bool_chapter_rejected(self):
        d = self.data()
        d["actions"][0]["chapter"] = True
        self.assertTrue(any("chapter 必须是正整数" in e for e in validate(d)))

    def test_bool_active_chapter_rejected(self):
        d = self.data()
        d["desires"][0]["active_chapters"] = [True, 3]
        self.assertTrue(any("active_chapters 必须是" in e for e in validate(d)))

    def test_short_evidence_rejected(self):
        d = self.data()
        d["actions"][0]["evidence_quote"] = "钥匙"
        self.assertTrue(any("至少需要 8 个字符" in e for e in validate(d)))

    def test_duplicate_action_id_rejected(self):
        d = self.data()
        d["actions"][1]["id"] = d["actions"][0]["id"]
        self.assertTrue(any("行动 id 重复" in e for e in validate(d)))

    def test_unknown_character_rejected(self):
        d = self.data()
        d["desires"][0]["character"] = "未登记的人"
        self.assertTrue(any("未登记在 characters" in e for e in validate(d)))

    def test_state_must_change(self):
        d = self.data()
        d["actions"][0]["state_after"] = dict(d["actions"][0]["state_before"])
        self.assertTrue(any("状态完全不变" in e for e in validate(d)))

    def test_state_dimensions_must_match(self):
        d = self.data()
        d["actions"][0]["state_after"] = {"持有物": "钥匙到手"}
        self.assertTrue(any("状态维度必须一致" in e for e in validate(d)))

    def test_state_chain_break_detected(self):
        d = self.data()
        d["actions"].append({
            "id": "A3", "desire_id": "D1", "chapter": 3, "strategy_before": "潜入", "strategy_after": "潜入", "action": "用钥匙打开账册柜",
            "immediate_result": "柜门打开", "dramatic_consequence": "账册柜打开后，主角必须在守卫赶到前找到原始账册", "consequence_evidence": "主角必须在守卫赶到前找到原始账册", "evidence_quote": "主角将钥匙插进柜门锁孔",
             "state_before_evidence": "钥匙仍在主角手中", "state_after_evidence": "账册柜的门被钥匙打开",
            "state_before": {"钥匙": "守卫腰间", "风险": "锁被动过，可能暴露"},
            "state_after": {"钥匙": "主角手中", "账册柜": "已打开"}
        })
        report = audit(d, "守卫把钥匙挂在腰间。主角把钥匙塞进袖口。守卫仍在仓库门口值守。对手命令守卫全部去东门集合。守卫全部去东门集合。主角将钥匙插进柜门锁孔。钥匙仍在主角手中。账册柜的门被钥匙打开。守卫开始追查钥匙失窃，主角潜入的时间窗口缩短。副手开始暗中调查调令来源，对手内部出现裂缝。主角必须在守卫赶到前找到原始账册。")
        self.assertTrue(any(x["code"] == "STATE_CHAIN_BREAK" for x in report["findings"]))

    def test_state_chain_unlinked_detected(self):
        d = self.data()
        d["actions"].append({
            "id": "A3", "desire_id": "D1", "chapter": 3, "action": "用钥匙打开账册柜",
            "immediate_result": "柜门打开", "evidence_quote": "主角将钥匙插进柜门锁孔",
             "state_before_evidence": "钥匙仍在主角手中", "state_after_evidence": "账册柜的门被钥匙打开",
            "state_before": {"天气": "下雨"}, "state_after": {"天气": "晴天"}
        })
        report = audit(d, "主角把钥匙塞进袖口。对手命令守卫全部去东门集合。主角将钥匙插进柜门锁孔。")
        self.assertTrue(any(x["code"] == "STATE_CHAIN_UNLINKED" for x in report["findings"]))

    def test_state_chain_continuity(self):
        d = self.data()
        d["actions"].append({
            "id": "A3", "desire_id": "D1", "chapter": 3, "action": "用钥匙打开账册柜",
            "immediate_result": "柜门打开", "evidence_quote": "主角将钥匙插进柜门锁孔",
             "state_before_evidence": "钥匙仍在主角手中", "state_after_evidence": "账册柜的门被钥匙打开",
            "state_before": {"钥匙": "主角手中", "风险": "锁被动过，可能暴露"},
            "state_after": {"钥匙": "主角手中", "账册柜": "已打开"}
        })
        report = audit(d, "主角把钥匙塞进袖口。对手命令守卫全部去东门集合。主角将钥匙插进柜门锁孔。")
        self.assertFalse(any(x["code"] == "STATE_CHAIN_BREAK" for x in report["findings"]))

    def test_dangling_conflict_rejected(self):
        d = self.data()
        d["conflicts"][0]["desire_b"] = "MISSING"
        self.assertTrue(any("引用了不存在的欲望" in e for e in validate(d)))

    def test_state_evidence_not_found(self):
        d = self.data()
        d["actions"][0]["state_before_evidence"] = "正文里根本没有的行动前状态"
        report = audit(d, "主角把钥匙塞进袖口")
        self.assertTrue(any(x["code"] == "STATE_EVIDENCE_NOT_FOUND" for x in report["findings"]))

    def test_state_evidence_identical(self):
        d = self.data()
        d["actions"][0]["state_after_evidence"] = d["actions"][0]["state_before_evidence"]
        self.assertTrue(any("状态证据完全相同" in e for e in validate(d)))
        report = audit(d, "守卫把钥匙挂在腰间。主角把钥匙塞进袖口。")
        self.assertTrue(any(x["code"] == "STATE_EVIDENCE_IDENTICAL" for x in report["findings"]))

    def test_state_evidence_reuse(self):
        d = self.data()
        d["actions"][1]["state_before_evidence"] = d["actions"][0]["state_before_evidence"]
        manuscript = "守卫把钥匙挂在腰间。主角把钥匙塞进袖口。守卫仍在仓库门口值守。对手命令守卫全部去东门集合。守卫全部去东门集合。"
        self.assertTrue(any(x["code"] == "STATE_EVIDENCE_REUSED" for x in audit(d, manuscript)["findings"]))

    def test_consequence_evidence_missing(self):
        d = self.data()
        report = audit(d, "主角把钥匙塞进袖口。")
        self.assertTrue(any(x["code"] == "CONSEQUENCE_EVIDENCE_NOT_FOUND" for x in report["findings"]))

    def test_consequence_evidence_found(self):
        d = self.data()
        manuscript = ("守卫开始追查钥匙失窃，主角潜入的时间窗口缩短。"
                      "副手开始暗中调查调令来源，对手内部出现裂缝。")
        codes = [x["code"] for x in audit(d, manuscript)["findings"]]
        self.assertNotIn("CONSEQUENCE_EVIDENCE_NOT_FOUND", codes)

    def test_consequence_same_as_immediate_result_warned(self):
        d = self.data()
        d["actions"][0]["dramatic_consequence"] = d["actions"][0]["immediate_result"]
        report = audit(d, "守卫开始追查钥匙失窃，主角潜入的时间窗口缩短。")
        self.assertTrue(any(x["code"] == "CONSEQUENCE_EQUALS_RESULT" for x in report["findings"]))


    def test_missing_action_cost_fields_rejected(self):
        d = self.data()
        del d["actions"][0]["cost_paid"]
        self.assertTrue(any("缺少 cost_paid" in e for e in validate(d)))

    def test_cost_evidence_not_found(self):
        d = self.data()
        d["actions"][0]["cost_evidence"] = "这句代价证据根本没有写进正文"
        report = audit(d, "主角把钥匙塞进袖口。")
        self.assertTrue(any(x["code"] == "COST_EVIDENCE_NOT_FOUND" for x in report["findings"]))

    def test_cost_evidence_found(self):
        d = self.data()
        manuscript = "守卫发现门锁被动过，立刻记下了门锁上的新划痕。副手盯着那张调令，没有像往常一样应声退下。"
        codes = [x["code"] for x in audit(d, manuscript)["findings"]]
        self.assertNotIn("COST_EVIDENCE_NOT_FOUND", codes)

    def test_vague_cost_warned(self):
        d = self.data()
        d["actions"][0]["cost_paid"] = "付出代价"
        report = audit(d, "守卫发现门锁被动过，立刻记下了门锁上的新划痕。")
        self.assertTrue(any(x["code"] == "COST_TOO_VAGUE" for x in report["findings"]))

    def test_cost_evidence_reuse_warned(self):
        d = self.data()
        d["actions"][1]["cost_evidence"] = d["actions"][0]["cost_evidence"]
        manuscript = "守卫发现门锁被动过，立刻记下了门锁上的新划痕。"
        report = audit(d, manuscript)
        self.assertTrue(any(x["code"] == "COST_EVIDENCE_REUSED" for x in report["findings"]))


    def test_progress_and_pressure_metrics_valid(self):
        d = self.data()
        a = d["actions"][0]
        a.update({"goal_progress_before": 20, "goal_progress_after": 10,
                  "pressure_before": 70, "pressure_after": 40})
        self.assertEqual(validate(d), [])

    def test_metrics_reject_bool_and_out_of_range(self):
        d = self.data()
        d["actions"][0].update({"goal_progress_before": True, "goal_progress_after": 101,
                                "pressure_before": -1, "pressure_after": 20})
        errors = validate(d)
        self.assertEqual(sum("必须是 0..100 的整数" in e for e in errors), 3)

    def test_progress_change_requires_matching_evidence(self):
        d = self.data()
        d["actions"][0].update({"goal_progress_before": 10, "goal_progress_after": 20})
        report = audit(d, "主角把钥匙塞进袖口")
        self.assertTrue(any(x["code"] == "PROGRESS_EVIDENCE_TOO_SHORT" for x in report["findings"]))

    def test_pressure_change_requires_matching_evidence(self):
        d = self.data()
        d["actions"][0].update({"pressure_before": 10, "pressure_after": 20})
        report = audit(d, "主角把钥匙塞进袖口")
        self.assertTrue(any(x["code"] == "PRESSURE_EVIDENCE_TOO_SHORT" for x in report["findings"]))

    def test_progress_and_pressure_chain_break(self):
        d = self.data()
        d["actions"][0].update({"goal_progress_before": 10, "goal_progress_after": 30,
                                "pressure_before": 20, "pressure_after": 50})
        d["actions"].append({"id":"A3","desire_id":"D1","chapter":3,
            "goal_progress_before":40,"goal_progress_after":20,
            "pressure_before":60,"pressure_after":30})
        codes = [x["code"] for x in audit(d, "主角把钥匙塞进袖口。")["findings"]]
        self.assertIn("PROGRESS_CHAIN_BREAK", codes)
        self.assertIn("PRESSURE_CHAIN_BREAK", codes)

    def test_four_action_goal_stagnation(self):
        d = self.data()
        first = d["actions"][0]
        first.update({"goal_progress_before": 20, "goal_progress_after": 20,
                      "pressure_before": 50, "pressure_after": 50})
        for i in range(3):
            a = copy.deepcopy(first)
            a.update({"id":f"A{10+i}","chapter":i+2})
            d["actions"].append(a)
        codes = [x["code"] for x in audit(d, "主角把钥匙塞进袖口。")["findings"]]
        self.assertIn("GOAL_STAGNATION", codes)
        self.assertIn("PRESSURE_FLATLINE", codes)

    def test_progress_decrease_and_pressure_relief_are_allowed(self):
        d = self.data()
        d["actions"][0].update({"goal_progress_before": 80, "goal_progress_after": 30,
                                "pressure_before": 70, "pressure_after": 20})
        self.assertEqual(validate(d), [])

    def test_metric_evidence_cannot_reuse_action_evidence(self):
        d = self.data()
        a = d["actions"][0]
        a["evidence_quote"] = "主角把钥匙塞进袖口并迅速转身离开"
        a.update({"goal_progress_before": 10, "goal_progress_after": 20,
                  "progress_evidence": a["evidence_quote"]})
        report = audit(d, "主角把钥匙塞进袖口并迅速转身离开")
        self.assertTrue(any(x["code"] == "PROGRESS_EVIDENCE_NOT_INDEPENDENT"
                            for x in report["findings"]))

    def test_metric_evidence_cannot_reuse_consequence_evidence(self):
        d = self.data()
        a = d["actions"][0]
        a.update({"pressure_before": 20, "pressure_after": 30,
                  "pressure_evidence": a["consequence_evidence"]})
        report = audit(d, "守卫开始追查钥匙失窃，主角潜入的时间窗口缩短")
        self.assertTrue(any(x["code"] == "PRESSURE_EVIDENCE_NOT_INDEPENDENT"
                            for x in report["findings"]))

    def test_progress_and_pressure_cannot_share_same_evidence(self):
        d = self.data()
        a = d["actions"][0]
        a.update({"goal_progress_before": 10, "goal_progress_after": 20,
                  "pressure_before": 20, "pressure_after": 30,
                  "progress_evidence": "账册柜门打开，主角终于拿到关键账册",
                  "pressure_evidence": "账册柜门打开，主角终于拿到关键账册"})
        report = audit(d, "账册柜门打开，主角终于拿到关键账册")
        codes = [x["code"] for x in report["findings"]]
        self.assertIn("PRESSURE_EVIDENCE_NOT_INDEPENDENT", codes)

    def test_metric_evidence_reuse_across_actions_warned(self):
        d = self.data()
        quote = "主角在暗门后听见守卫改变巡逻路线，原定窗口彻底关闭"
        d["actions"][0].update({"goal_progress_before": 10, "goal_progress_after": 20,
                                "progress_evidence": quote})
        d["actions"][1].update({"goal_progress_before": 10, "goal_progress_after": 20,
                                "progress_evidence": quote})
        report = audit(d, quote)
        self.assertTrue(any(x["code"] == "METRIC_EVIDENCE_REUSED"
                            for x in report["findings"]))

    def test_metric_evidence_under_12_chars_blocked(self):
        d = self.data()
        d["actions"][0].update({"goal_progress_before": 10, "goal_progress_after": 20,
                                "progress_evidence": "钥匙已经到手"})
        report = audit(d, "钥匙已经到手")
        self.assertTrue(any(x["code"] == "PROGRESS_EVIDENCE_TOO_SHORT"
                            for x in report["findings"]))

    def test_strategy_change_requires_reason_and_evidence(self):
        d = self.data()
        d["actions"][0]["strategy_after"] = "制造假身份转移追查"
        self.assertTrue(any("strategy_change_reason" in e for e in validate(d)))
        self.assertTrue(any("strategy_change_evidence" in e for e in validate(d)))

    def test_strategy_change_evidence_not_found(self):
        d = self.data()
        d["actions"][0].update({"strategy_after":"改走水路","strategy_change_reason":"门锁痕迹暴露路线","strategy_change_evidence":"正文完全没有这段策略变化证据"})
        report = audit(d, "守卫把钥匙挂在腰间。主角把钥匙塞进袖口。")
        self.assertTrue(any(x["code"] == "STRATEGY_CHANGE_EVIDENCE_NOT_FOUND" for x in report["findings"]))

    def test_strategy_chain_break(self):
        d = self.data()
        d["actions"].append({"id":"A3","desire_id":"D1","chapter":3,"action":"改走水路","strategy_before":"正面潜入","strategy_after":"改走水路","choice_made":"放弃正门路线","cost_paid":"耗掉两小时","cost_evidence":"主角在水渠里摸索了整整两个小时","immediate_result":"避开守卫","evidence_quote":"主角从水渠里爬了出来","state_before":{"路线":"正门","风险":"暴露"},"state_after":{"路线":"水渠","风险":"暂时安全"},"state_before_evidence":"主角仍站在仓库正门外","state_after_evidence":"主角从水渠里爬了出来","dramatic_consequence":"守卫封锁了正门，水渠出口成为唯一通道","consequence_evidence":"守卫已经封死仓库正门，水渠出口成了唯一通道"})
        report = audit(d, "守卫把钥匙挂在腰间。主角把钥匙塞进袖口。守卫发现门锁被动过，立刻记下了门锁上的新划痕。主角从水渠里爬了出来。")
        self.assertTrue(any(x["code"] == "STRATEGY_CHAIN_BREAK" for x in report["findings"]))


    def test_four_chapter_desire_gap_warned(self):
        d = self.data()
        d["desires"][0]["active_chapters"] = [1, 8]
        codes = [x for x in audit(d, "主角把钥匙塞进袖口。")["findings"]
                 if x["code"] == "DESIRE_GAP"]
        self.assertTrue(any(x["ref"] == "D1:2-8" for x in codes))

    def test_three_chapter_desire_gap_not_warned(self):
        d = self.data()
        d["desires"][0]["active_chapters"] = [1, 4]
        codes = [x["code"] for x in audit(d, "主角把钥匙塞进袖口。")["findings"]]
        self.assertNotIn("DESIRE_GAP", codes)

    def test_desire_gap_ignores_actions_outside_active_window(self):
        d = self.data()
        d["desires"][0]["active_chapters"] = [3, 8]
        in_window = copy.deepcopy(d["actions"][0])
        in_window.update({"id": "A3", "chapter": 3})
        d["actions"].append(in_window)
        codes = [x for x in audit(d, "主角把钥匙塞进袖口。")["findings"]
                 if x["code"] == "DESIRE_GAP"]
        self.assertTrue(any(x["ref"] == "D1:4-8" for x in codes))

    def test_action_loop_warns_only_when_action_result_and_aftermath_repeat(self):
        d = self.data()
        first = d["actions"][0]
        second = copy.deepcopy(first)
        second.update({"id": "A3", "chapter": 2})
        third = copy.deepcopy(first)
        third.update({"id": "A4", "chapter": 3})
        d["actions"].extend([second, third])
        codes = [x["code"] for x in audit(d, "主角把钥匙塞进袖口。")["findings"]]
        self.assertIn("ACTION_LOOP", codes)
        self.assertIn("REPEATED_RESULT", codes)

    def test_changed_strategy_suppresses_action_loop_warning(self):
        d = self.data()
        retry = copy.deepcopy(d["actions"][0])
        retry.update({"id": "A3", "chapter": 2,
                      "strategy_before": "潜入", "strategy_after": "伪装混入",
                      "action": "改用伪装方式进入仓库"})
        d["actions"].append(retry)
        codes = [x["code"] for x in audit(d, "主角把钥匙塞进袖口。")["findings"]]
        self.assertNotIn("ACTION_LOOP", codes)

    def test_different_consequence_means_not_same_loop(self):
        d = self.data()
        retry = copy.deepcopy(d["actions"][0])
        retry.update({"id": "A3", "chapter": 2,
                      "dramatic_consequence": "守卫封锁了仓库，主角失去原定路线",
                      "consequence_evidence": "守卫封锁了仓库，主角失去原定路线"})
        d["actions"].append(retry)
        codes = [x["code"] for x in audit(
            d, "主角把钥匙塞进袖口。守卫封锁了仓库，主角失去原定路线"
        )["findings"]]
        self.assertNotIn("ACTION_LOOP", codes)

    def test_different_desires_are_not_compared_for_action_loops(self):
        d = self.data()
        other = copy.deepcopy(d["actions"][1])
        other.update({"id": "A3", "chapter": 3,
                      "action": d["actions"][0]["action"],
                      "immediate_result": d["actions"][0]["immediate_result"],
                      "dramatic_consequence": d["actions"][0]["dramatic_consequence"]})
        d["actions"].append(other)
        codes = [x["code"] for x in audit(d, "主角把钥匙塞进袖口。")["findings"]]
        self.assertNotIn("ACTION_LOOP", codes)

if __name__ == "__main__":
    unittest.main()
