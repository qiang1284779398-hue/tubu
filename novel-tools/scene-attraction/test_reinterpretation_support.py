# -*- coding: utf-8 -*-
import unittest

from information_atoms import information_reinterpretation_support
from scene_attraction import audit_text


def scene(scene_id, body):
    return {"scene_id": scene_id, "_body_for_compare": body}


def candidate(later_value="失窃的量子密钥备份", subject_overlap=None):
    return {
        "left": "CH001_SC001",
        "right": "CH001_SC003",
        "later_value": later_value,
        "subject_overlap": subject_overlap or ["维修记录"],
        "status": "REVIEW",
    }


class ReinterpretationSupportTests(unittest.TestCase):
    def test_long_earlier_anchor_is_found(self):
        scenes = [
            scene("CH001_SC001", "维修记录来自旧档案室。值班员曾提到失窃的量子密钥备份。"),
            scene("CH001_SC002", "雨水落在空站台。"),
            scene("CH001_SC003", "维修记录其实来自失窃的量子密钥备份。"),
        ]
        result = information_reinterpretation_support(scenes, [candidate()])[0]
        self.assertEqual(result["retroactive_support_status"], "EARLY_ANCHOR_FOUND")
        self.assertIn("失窃的量子密钥备份", result["supporting_anchor_spans"])
        self.assertEqual(result["supporting_scene_ids"], ["CH001_SC001"])

    def test_no_earlier_anchor_is_not_an_error_verdict(self):
        scenes = [
            scene("CH001_SC001", "维修记录来自旧档案室。罗青检查了普通纸箱。"),
            scene("CH001_SC002", "保安在走廊巡逻。"),
            scene("CH001_SC003", "维修记录其实来自失窃的量子密钥备份。"),
        ]
        result = information_reinterpretation_support(scenes, [candidate()])[0]
        self.assertEqual(result["retroactive_support_status"], "NO_EARLY_ANCHOR_DETECTED")
        self.assertEqual(result["status"], "REVIEW")
        self.assertIn("not_proof_of_invalid_twist", result["support_check_limitation"])

    def test_person_or_place_label_alone_is_not_support(self):
        scenes = [
            scene("CH001_SC001", "罗青在北岸仓库门口等候。"),
            scene("CH001_SC002", "空荡的走廊没有人。"),
            scene("CH001_SC003", "维修记录其实来自北岸仓库。"),
        ]
        result = information_reinterpretation_support(
            scenes, [candidate("北岸仓库", ["维修记录"])]
        )[0]
        self.assertIn(result["retroactive_support_status"], {
            "NO_EARLY_ANCHOR_DETECTED", "INSUFFICIENT_EVIDENCE"
        })
        self.assertNotEqual(result["retroactive_support_status"], "EARLY_ANCHOR_FOUND")

    def test_single_generic_overlap_is_not_support(self):
        scenes = [
            scene("CH001_SC001", "维修记录和档案记录都放在桌上。"),
            scene("CH001_SC002", "保安走过大厅。"),
            scene("CH001_SC003", "维修记录其实来自档案信息。"),
        ]
        result = information_reinterpretation_support(
            scenes, [candidate("记录信息", ["维修记录"])]
        )[0]
        self.assertNotEqual(result["retroactive_support_status"], "EARLY_ANCHOR_FOUND")

    def test_search_never_uses_scenes_after_reveal(self):
        scenes = [
            scene("CH001_SC001", "维修记录来自旧档案室。"),
            scene("CH001_SC002", "保安检查门锁。"),
            scene("CH001_SC003", "维修记录其实来自失窃的量子密钥备份。"),
            scene("CH001_SC004", "这里首次出现失窃的量子密钥备份。"),
        ]
        result = information_reinterpretation_support(scenes, [candidate()])[0]
        self.assertEqual(result["retroactive_support_status"], "NO_EARLY_ANCHOR_DETECTED")
        self.assertNotIn("CH001_SC004", result["supporting_scene_ids"])

    def test_generic_nouns_do_not_count_as_clue_support(self):
        scenes = [
            scene("CH001_SC001", "调查员把调查档案记录放在桌面上。"),
            scene("CH001_SC002", "走廊的灯熄灭了。"),
            scene("CH001_SC003", "维修记录其实来自调查档案记录。"),
        ]
        result = information_reinterpretation_support(
            scenes, [candidate("调查档案记录", ["维修记录"])]
        )[0]
        self.assertNotEqual(result["retroactive_support_status"], "EARLY_ANCHOR_FOUND")

    def test_role_title_is_not_a_distinctive_identity_clue(self):
        scenes = [
            scene("CH001_SC001", "罗青主任在门口等候。"),
            scene("CH001_SC002", "办公室里没有其他人。"),
            scene("CH001_SC003", "维修记录其实来自罗青主任。"),
        ]
        result = information_reinterpretation_support(
            scenes, [candidate("罗青主任", ["维修记录"])]
        )[0]
        self.assertNotEqual(result["retroactive_support_status"], "EARLY_ANCHOR_FOUND")

    def test_audit_report_includes_support_status_and_counts(self):
        first = (
            "调查员查明维修记录来自旧档案室。"
            "值班员曾提到失窃的量子密钥备份。" +
            ("他继续核对档案封存手续和交接清单。" * 20)
        )
        second = (
            "调查员查明维修记录其实来自失窃的量子密钥备份。"
            + ("他再次核对档案封存手续和交接清单。" * 20)
        )
        report = audit_text("第一章\n\n" + first + "\n\n***\n\n" + second)
        self.assertIn("information_reinterpretation_early_anchor_found", report["summary"])
        self.assertTrue(report["information_reinterpretation_candidates"])
        self.assertIn(
            "retroactive_support_status",
            report["information_reinterpretation_candidates"][0]
        )


    def test_anchor_near_time_or_record_anomaly_gets_directional_support(self):
        scenes = [
            scene("CH001_SC001", "维修记录的时间对不上。值班员曾提到失窃的量子密钥备份。"),
            scene("CH001_SC002", "雨水落在空站台。"),
            scene("CH001_SC003", "维修记录其实来自失窃的量子密钥备份。"),
        ]
        result = information_reinterpretation_support(scenes, [candidate()])[0]
        self.assertEqual(result["retroactive_support_status"], "EARLY_ANCHOR_FOUND")
        self.assertEqual(result["directional_support_status"], "DIRECTIONAL_CUE_FOUND")
        self.assertIn("时间对不上", result["directional_cue_spans"])

    def test_plain_repeated_anchor_without_anomaly_is_anchor_only(self):
        scenes = [
            scene("CH001_SC001", "值班员提到了失窃的量子密钥备份，随后离开。"),
            scene("CH001_SC002", "雨水落在空站台。"),
            scene("CH001_SC003", "维修记录其实来自失窃的量子密钥备份。"),
        ]
        result = information_reinterpretation_support(scenes, [candidate()])[0]
        self.assertEqual(result["retroactive_support_status"], "EARLY_ANCHOR_FOUND")
        self.assertEqual(result["directional_support_status"], "ANCHOR_ONLY_NO_DIRECTION")

    def test_directional_cue_far_from_anchor_does_not_count(self):
        scenes = [
            scene("CH001_SC001", "时间对不上。" + ("普通环境描写。" * 45)
                  + "值班员曾提到失窃的量子密钥备份。"),
            scene("CH001_SC002", "雨水落在空站台。"),
            scene("CH001_SC003", "维修记录其实来自失窃的量子密钥备份。"),
        ]
        result = information_reinterpretation_support(scenes, [candidate()])[0]
        self.assertEqual(result["retroactive_support_status"], "EARLY_ANCHOR_FOUND")
        self.assertEqual(result["directional_support_status"], "ANCHOR_ONLY_NO_DIRECTION")

    def test_directional_cue_in_adjacent_paragraph_counts(self):
        scenes = [
            scene("CH001_SC001", "维修记录的时间对不上。\\n\\n值班员提到了失窃的量子密钥备份。"),
            scene("CH001_SC002", "雨水落在空站台。"),
            scene("CH001_SC003", "维修记录其实来自失窃的量子密钥备份。"),
        ]
        result = information_reinterpretation_support(scenes, [candidate()])[0]
        self.assertEqual(result["directional_support_status"], "DIRECTIONAL_CUE_FOUND")

    def test_person_or_place_only_does_not_create_directional_support(self):
        scenes = [
            scene("CH001_SC001", "罗青主任在北岸仓库门口等候。"),
            scene("CH001_SC002", "空荡的走廊没有人。"),
            scene("CH001_SC003", "维修记录其实来自北岸仓库。"),
        ]
        result = information_reinterpretation_support(
            scenes, [candidate("北岸仓库", ["维修记录"])]
        )[0]
        self.assertIn(result["directional_support_status"], {
            "NO_ANCHOR_OR_DIRECTION", "INSUFFICIENT_EVIDENCE", "ANCHOR_ONLY_NO_DIRECTION"
        })
        self.assertNotEqual(result["directional_support_status"], "DIRECTIONAL_CUE_FOUND")

    def test_later_scene_cue_cannot_backfill_directional_support(self):
        scenes = [
            scene("CH001_SC001", "值班员曾提到失窃的量子密钥备份。"),
            scene("CH001_SC002", "保安检查门锁。"),
            scene("CH001_SC003", "维修记录其实来自失窃的量子密钥备份。"),
            scene("CH001_SC004", "时间对不上，记录明显被篡改。"),
        ]
        result = information_reinterpretation_support(scenes, [candidate()])[0]
        self.assertEqual(result["directional_support_status"], "ANCHOR_ONLY_NO_DIRECTION")
        self.assertNotIn("CH001_SC004", result["supporting_scene_ids"])



if __name__ == "__main__":
    unittest.main()
