# -*- coding: utf-8 -*-
import unittest

from information_atoms import information_reinterpretation_support, information_semantic_reinterpretation_candidates
from scene_attraction import audit_text, markdown_report
from semantic_support import semantic_pair_match, semantic_pair_match_many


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
            scene("CH001_SC001", "维修记录的时间对不上。\n\n值班员提到了失窃的量子密钥备份。"),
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



    def test_cross_expression_time_clue_is_found_without_shared_keywords(self):
        scenes = [
            {
                "scene_id": "CH001_SC001",
                "characters": 300,
                "_body_for_compare": "墙上的钟表慢了七分钟。守夜人反复看了一眼表盘。设备编号 BK-17。",
            },
            {
                "scene_id": "CH001_SC002",
                "characters": 300,
                "_body_for_compare": "走廊里只剩风声。灯光闪了两次。",
            },
            {
                "scene_id": "CH001_SC003",
                "characters": 300,
                "_body_for_compare": "调查员终于发现，监控时间其实被人为修改过。设备编号 BK-17。",
                "state_delta_fingerprint": {"entries": [{
                    "dimension": "information",
                    "quote": "调查员终于发现，监控时间其实被人为修改过。",
                }]},
            },
        ]
        found = information_semantic_reinterpretation_candidates(scenes)
        self.assertTrue(found)
        self.assertEqual(found[0]["left"], "CH001_SC001")
        self.assertEqual(found[0]["right"], "CH001_SC003")
        self.assertIn("time_discrepancy", found[0]["semantic_support_matches"][0]["shared_concepts"])
        self.assertEqual(found[0]["status"], "REVIEW")

    def test_unrelated_earlier_sentence_is_not_semantic_candidate(self):
        scenes = [
            {
                "scene_id": "CH001_SC001",
                "characters": 300,
                "_body_for_compare": "院子里的桂花开了，空气里都是香气。",
            },
            {
                "scene_id": "CH001_SC002",
                "characters": 300,
                "_body_for_compare": "调查员终于发现，监控时间其实被人为修改过。",
                "state_delta_fingerprint": {"entries": [{
                    "dimension": "information",
                    "quote": "调查员终于发现，监控时间其实被人为修改过。",
                }]},
            },
        ]
        self.assertEqual(information_semantic_reinterpretation_candidates(scenes), [])

    def test_semantic_candidate_never_uses_scene_after_reveal(self):
        scenes = [
            {
                "scene_id": "CH001_SC001", "characters": 300,
                "_body_for_compare": "值班员在纸上写下普通巡逻路线。",
            },
            {
                "scene_id": "CH001_SC002", "characters": 300,
                "_body_for_compare": "调查员终于发现，监控时间其实被人为修改过。",
                "state_delta_fingerprint": {"entries": [{
                    "dimension": "information",
                    "quote": "调查员终于发现，监控时间其实被人为修改过。",
                }]},
            },
            {
                "scene_id": "CH001_SC003", "characters": 300,
                "_body_for_compare": "墙上的钟表慢了七分钟。",
            },
        ]
        self.assertEqual(information_semantic_reinterpretation_candidates(scenes), [])

    def test_audit_report_exposes_semantic_candidate_count_and_markdown(self):
        first = "墙上的钟表慢了七分钟。设备编号 BK-17。" + ("守夜人反复看了一眼表盘。" * 30)
        second = "调查员终于发现，监控时间其实被人为修改过。设备编号 BK-17。" + ("他重新核对监控记录。" * 30)
        report = audit_text("第一章\n\n" + first + "\n\n***\n\n" + second)
        self.assertIn("information_semantic_reinterpretation_candidates", report["summary"])
        self.assertGreaterEqual(report["summary"]["information_semantic_reinterpretation_candidates"], 0)
        self.assertIn("跨表达语义关联", markdown_report(report))


    def test_local_embedding_backend_can_match_cross_expression_sentences(self):
        class FakeEncoder:
            def encode(self, texts, normalize_embeddings=True):
                return [[1.0, 0.0] for _ in texts]
        result = semantic_pair_match(
            "旧钟表每天慢七分钟", "监控系统的时间被人为调整",
            encoder=FakeEncoder(), threshold=0.58
        )
        self.assertTrue(result["matched"])
        self.assertEqual(result["backend"], "sentence_transformers_local")
        self.assertEqual(result["similarity"], 1.0)

    def test_local_embedding_threshold_rejects_unrelated_sentences(self):
        class FakeEncoder:
            def encode(self, texts, normalize_embeddings=True):
                return [[1.0, 0.0], [0.0, 1.0]]
        result = semantic_pair_match(
            "旧钟表每天慢七分钟", "院子里的桂花开了",
            encoder=FakeEncoder(), threshold=0.58
        )
        self.assertFalse(result["matched"])
        self.assertEqual(result["similarity"], 0.0)


    def test_generic_clock_or_record_mentions_do_not_bridge_semantically(self):
        generic_record = semantic_pair_match("档案放在桌上", "另一份记录放在柜子里")
        generic_clock = semantic_pair_match("墙上挂着一只钟表", "监控室里有一台摄像机")
        self.assertFalse(generic_record["matched"])
        self.assertFalse(generic_clock["matched"])



    def test_semantic_batch_encodes_unique_sentences_in_one_call(self):
        class CountingEncoder:
            def __init__(self):
                self.calls = []
            def encode(self, texts, normalize_embeddings=True):
                self.calls.append(list(texts))
                return [[1.0, 0.0] for _ in texts]
        encoder = CountingEncoder()
        results = semantic_pair_match_many(
            ["旧钟表每天慢七分钟", "监控记录被人为修改", "旧钟表每天慢七分钟"],
            "时间线索其实遭到人为修改",
            encoder=encoder,
            threshold=0.58,
        )
        self.assertEqual(len(encoder.calls), 1)
        self.assertEqual(len(encoder.calls[0]), 3)
        self.assertEqual(len(results), 3)
        self.assertTrue(all(item["matched"] for item in results))



if __name__ == "__main__":
    unittest.main()
