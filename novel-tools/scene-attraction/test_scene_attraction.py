# -*- coding: utf-8 -*-
import unittest
from scene_attraction import audit_text, split_chapters, split_scenes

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

    def test_no_fake_literary_score(self):
        report = audit_text("第一章\n\n他坐在窗边。")
        self.assertNotIn("score", report)
        self.assertEqual(report["mode"], "heuristic_screening_not_literary_scoring")
        self.assertEqual(report["version"], "1.1.0")

if __name__ == "__main__":
    unittest.main()
