# -*- coding: utf-8 -*-
import unittest
from information_atoms import information_fact_atoms, information_atom_delta_candidates


def scene(scene_id, quote):
    return {
        "scene_id": scene_id,
        "characters": 400,
        "state_delta_fingerprint": {
            "entries": [{"dimension": "information", "quote": quote}]
        }
    }


class InformationAtomTests(unittest.TestCase):
    def test_extracts_subject_relation_and_value_spans(self):
        atoms = information_fact_atoms("调查员查明维修记录来自旧档案室。")
        self.assertTrue(any(
            a["subject_span"] == "维修记录"
            and a["relation"] == "source"
            and a["value_span"] == "旧档案室"
            for a in atoms
        ))

    def test_new_value_for_same_subject_and_relation_is_candidate(self):
        left = scene("CH001_SC001", "调查员查明维修记录来自旧档案室。")
        middle = {"scene_id": "CH001_SC002", "characters": 400, "state_delta_fingerprint": {"entries": []}}
        right = scene("CH001_SC003", "调查组证实维修记录来自地下档案柜。")
        found = information_atom_delta_candidates([left, middle, right])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["relation"], "source")
        self.assertEqual(found[0]["flag"], "POSSIBLE_INFORMATION_ATOM_DELTA")

    def test_same_value_rephrasing_is_not_new_value(self):
        left = scene("CH001_SC001", "调查员查明维修记录来自旧档案室。")
        middle = {"scene_id": "CH001_SC002", "characters": 400, "state_delta_fingerprint": {"entries": []}}
        right = scene("CH001_SC003", "调查组证实维修记录源于旧档案室。")
        self.assertEqual(information_atom_delta_candidates([left, middle, right]), [])

    def test_shared_relation_without_same_subject_is_not_candidate(self):
        left = scene("CH001_SC001", "调查员查明维修记录来自旧档案室。")
        middle = {"scene_id": "CH001_SC002", "characters": 400, "state_delta_fingerprint": {"entries": []}}
        right = scene("CH001_SC003", "调查组证实货运清单来自地下档案柜。")
        self.assertEqual(information_atom_delta_candidates([left, middle, right]), [])

    def test_short_scenes_are_ignored(self):
        left = scene("CH001_SC001", "调查员查明维修记录来自旧档案室。")
        right = scene("CH001_SC003", "调查组证实维修记录来自地下档案柜。")
        left["characters"] = right["characters"] = 120
        middle = {"scene_id": "CH001_SC002", "characters": 400, "state_delta_fingerprint": {"entries": []}}
        self.assertEqual(information_atom_delta_candidates([left, middle, right]), [])


if __name__ == "__main__":
    unittest.main()
