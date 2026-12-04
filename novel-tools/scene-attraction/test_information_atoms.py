# -*- coding: utf-8 -*-
import unittest
from information_atoms import (information_fact_atoms, information_atom_delta_candidates, information_atom_coverage, information_reinterpretation_candidates)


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

    def test_information_coverage_marks_same_value_as_covered(self):
        left = scene("CH001_SC001", "调查员查明维修记录来自旧档案室。")
        right = scene("CH001_SC002", "调查组证实维修记录源于旧档案室。")
        rows = information_atom_coverage([left, right])
        later = [x for x in rows if x["scene_id"] == "CH001_SC002" and x["relation"] == "source"]
        self.assertEqual(len(later), 1)
        self.assertEqual(later[0]["coverage_status"], "COVERED")
        self.assertEqual(later[0]["coverage_ratio"], 1.0)

    def test_information_coverage_marks_added_scope_as_partial(self):
        left = scene("CH001_SC001", "调查员查明维修记录来自旧档案室。")
        right = scene("CH001_SC002", "调查组证实维修记录来自旧档案室北侧隔间。")
        rows = information_atom_coverage([left, right])
        later = [x for x in rows if x["scene_id"] == "CH001_SC002" and x["relation"] == "source"]
        self.assertEqual(len(later), 1)
        self.assertEqual(later[0]["coverage_status"], "PARTIAL")
        self.assertGreater(later[0]["coverage_ratio"], 0.25)
        self.assertLess(later[0]["coverage_ratio"], 0.72)

    def test_information_coverage_marks_new_value_as_new(self):
        left = scene("CH001_SC001", "调查员查明维修记录来自旧档案室。")
        right = scene("CH001_SC002", "调查组证实维修记录来自地下档案柜。")
        rows = information_atom_coverage([left, right])
        later = [x for x in rows if x["scene_id"] == "CH001_SC002" and x["relation"] == "source"]
        self.assertEqual(len(later), 1)
        self.assertEqual(later[0]["coverage_status"], "NEW")

    def test_information_coverage_does_not_match_different_subjects(self):
        left = scene("CH001_SC001", "调查员查明维修记录来自旧档案室。")
        right = scene("CH001_SC002", "调查组证实货运清单来自地下档案柜。")
        rows = information_atom_coverage([left, right])
        later = [x for x in rows if x["scene_id"] == "CH001_SC002" and x["relation"] == "source"]
        self.assertEqual(len(later), 1)
        self.assertEqual(later[0]["coverage_status"], "NEW")
        self.assertEqual(later[0]["prior_scene_ids"], [])

    def test_actor_relation_is_extracted(self):
        atoms = information_fact_atoms("门锁更换由周某实施。")
        self.assertTrue(any(
            a["relation"] == "actor" and a["value_span"] == "周某"
            for a in atoms
        ))


    def test_cause_relation_is_classified_as_new_cause_candidate(self):
        rows = information_atom_coverage([scene("A", "调查员查明事故因为制动系统失灵。")])
        cause = next(x for x in rows if x["relation"] == "cause")
        self.assertEqual(cause["information_value_type"], "new_cause_candidate")

    def test_actor_and_identity_relations_are_new_identity_candidates(self):
        rows = information_atom_coverage([scene("A", "门锁更换由周某实施。调查员确认门禁卡对应林岚。")])
        types = {x["relation"]: x["information_value_type"] for x in rows}
        self.assertEqual(types.get("actor"), "new_identity_candidate")
        self.assertEqual(types.get("identity"), "new_identity_candidate")

    def test_explicit_scope_expansion_is_classified_separately(self):
        rows = information_atom_coverage([scene("A", "调查员查明维修记录来自全市各区档案室。")])
        source = next(x for x in rows if x["relation"] == "source")
        self.assertEqual(source["information_value_type"], "scope_expansion_candidate")

    def test_unmatched_subject_is_new_object_candidate(self):
        rows = information_atom_coverage([scene("A", "调查员查明货运清单来自地下档案柜。")])
        source = next(x for x in rows if x["relation"] == "source")
        self.assertEqual(source["information_value_type"], "new_object_candidate")
        self.assertEqual(source["value_type_basis"], "no_lexical_subject_match_in_prior_atoms")


    def test_known_subject_with_new_source_is_attribute_candidate(self):
        left = scene("A", "调查员查明维修记录来自旧档案室。")
        right = scene("B", "调查员查明维修记录来自地下档案柜。")
        rows = information_atom_coverage([left, right])
        later = next(x for x in rows if x["scene_id"] == "B" and x["relation"] == "source")
        self.assertEqual(later["information_value_type"], "new_attribute_candidate")

    def test_unknown_relation_does_not_promote_new_noun_to_high_value(self):
        atom = {"subject_span": "陌生物件", "relation": "other",
                "value_span": "蓝色", "quote": "陌生物件呈现蓝色"}
        from information_atoms import information_value_type
        self.assertEqual(
            information_value_type(atom, []),
            ("new_object_candidate", "no_lexical_subject_match_in_prior_atoms")
        )

    def test_explicit_reframing_of_same_information_is_candidate(self):
        left = scene("A", "调查员查明维修记录来自旧档案室。")
        right = scene("B", "调查员查明维修记录其实来自地下档案柜。")
        found = information_reinterpretation_candidates([left, right])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["flag"], "POSSIBLE_INFORMATION_REINTERPRETATION")
        self.assertEqual(found[0]["left"], "A")
        self.assertEqual(found[0]["right"], "B")

    def test_new_information_without_reframing_cue_is_not_candidate(self):
        left = scene("A", "调查员查明维修记录来自旧档案室。")
        right = scene("B", "调查员查明维修记录来自地下档案柜。")
        self.assertEqual(information_reinterpretation_candidates([left, right]), [])

    def test_reframing_cue_on_unrelated_subject_is_not_candidate(self):
        left = scene("A", "调查员查明维修记录来自旧档案室。")
        right = scene("B", "调查员查明货运清单其实来自地下档案柜。")
        self.assertEqual(information_reinterpretation_candidates([left, right]), [])

    def test_explicit_not_but_instead_reframing_is_candidate(self):
        left = scene("A", "调查员查明维修记录来自旧档案室。")
        right = scene("B", "调查员查明维修记录并非来自旧档案室而是来自地下档案柜。")
        found = information_reinterpretation_candidates([left, right])
        self.assertTrue(found)
        self.assertEqual(found[0]["relation"], "source")

    def test_reinterpretation_does_not_link_without_prior_scene(self):
        right = scene("B", "调查员查明维修记录其实来自地下档案柜。")
        self.assertEqual(information_reinterpretation_candidates([right]), [])
    def test_short_scenes_are_ignored(self):
        left = scene("CH001_SC001", "调查员查明维修记录来自旧档案室。")
        right = scene("CH001_SC003", "调查组证实维修记录来自地下档案柜。")
        left["characters"] = right["characters"] = 120
        middle = {"scene_id": "CH001_SC002", "characters": 400, "state_delta_fingerprint": {"entries": []}}
        self.assertEqual(information_atom_delta_candidates([left, middle, right]), [])


if __name__ == "__main__":
    unittest.main()
