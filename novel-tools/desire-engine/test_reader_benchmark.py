import tempfile
import unittest
from pathlib import Path
from reader_benchmark import load_inputs, build_report


class ReaderBenchmarkTests(unittest.TestCase):
    def write(self, root, name, content):
        path = Path(root) / name
        path.write_text(content, encoding="utf-8")
        return path

    def test_blind_pair_aggregation(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = self.write(tmp, "key.csv",
                "blind_id,condition,pair_id\nX7,A,p1\nM2,B,p1\n")
            header = "blind_id,rater_id,continue_score,desire_clarity,scene_momentum,payoff,emotion,character_interest,repeat_drag,evidence\n"
            ratings = self.write(tmp, "ratings.csv", header +
                "X7,r1,5,6,5,4,5,6,7,reader saw no clear choice\n"
                "M2,r1,8,8,8,7,8,8,3,choice creates immediate consequence\n"
                "X7,r2,6,6,5,5,5,6,6,stakes remain abstract\n"
                "M2,r2,7,8,7,7,7,8,4,scene changes the relationship\n")
            rows = load_inputs(ratings, key)
            report = build_report(rows)
            pair = report["paired_comparison"]
            self.assertTrue(pair["available"])
            self.assertEqual(pair["complete_pair_reader_units"], 2)
            self.assertEqual(pair["dimensions"]["continue_score"]["right_wins"], 2)
            self.assertEqual(report["conditions"]["B"]["n_readers"], 2)

    def test_rejects_score_outside_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = self.write(tmp, "key.csv", "blind_id,condition,pair_id\nX,A,p1\n")
            ratings = self.write(tmp, "ratings.csv",
                "blind_id,rater_id,continue_score,desire_clarity,scene_momentum,payoff,emotion,character_interest,repeat_drag,evidence\n"
                "X,r1,11,6,5,4,5,6,7,reason\n")
            with self.assertRaises(ValueError):
                load_inputs(ratings, key)

    def test_rejects_missing_reader_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = self.write(tmp, "key.csv", "blind_id,condition,pair_id\nX,A,p1\n")
            ratings = self.write(tmp, "ratings.csv",
                "blind_id,rater_id,continue_score,desire_clarity,scene_momentum,payoff,emotion,character_interest,repeat_drag,evidence\n"
                "X,r1,5,6,5,4,5,6,7,\n")
            with self.assertRaises(ValueError):
                load_inputs(ratings, key)

    def test_duplicate_rating_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = self.write(tmp, "key.csv", "blind_id,condition,pair_id\nX,A,p1\n")
            line = "X,r1,5,6,5,4,5,6,7,reason\n"
            ratings = self.write(tmp, "ratings.csv",
                "blind_id,rater_id,continue_score,desire_clarity,scene_momentum,payoff,emotion,character_interest,repeat_drag,evidence\n" + line + line)
            with self.assertRaises(ValueError):
                load_inputs(ratings, key)


if __name__ == "__main__":
    unittest.main()
