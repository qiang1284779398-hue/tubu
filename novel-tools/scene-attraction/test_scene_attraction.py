# -*- coding: utf-8 -*-
import unittest
from scene_attraction import audit_text, split_chapters, split_scenes, split_scenes_detailed, tokenize, overlap_metrics, backend_info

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
        report = audit_text("第一章\\n\\n罗青推开门，调查账本。")
        self.assertIn("analysis_backend", report)

    def test_chinese_tokenizer_returns_useful_terms(self):
        tokens = tokenize("罗青走进古董市场，调查一份交易账本。")
        self.assertTrue(tokens)
        self.assertTrue(any("古董" in token or "市场" in token or "调查" in token
                            for token in tokens))

    def test_similarity_metrics_are_bounded(self):
        metrics = overlap_metrics(
            "罗青在古董市场调查账本，发现交易记录。",
            "罗青调查市场账本，找到了交易记录。"
        )
        for key in ("token_jaccard", "weighted_jaccard",
                    "sequence_similarity", "combined_similarity"):
            self.assertGreaterEqual(metrics[key], 0.0)
            self.assertLessEqual(metrics[key], 1.0)

    def test_no_fake_literary_score(self):
        report = audit_text("第一章\n\n他坐在窗边。")
        self.assertNotIn("score", report)
        self.assertEqual(report["mode"], "heuristic_screening_not_literary_scoring")
        self.assertEqual(report["version"], "1.3.0")

if __name__ == "__main__":
    unittest.main()
