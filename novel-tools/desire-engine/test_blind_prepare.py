import csv
import tempfile
import unittest
from pathlib import Path
from blind_prepare import prepare, read_manifest


class BlindPrepareTests(unittest.TestCase):
    def test_prepares_blind_files_and_separate_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "old.txt").write_text("old prose", encoding="utf-8")
            (root / "new.txt").write_text("new prose", encoding="utf-8")
            manifest = root / "manifest.csv"
            with manifest.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(["sample_id", "condition", "pair_id", "manuscript_path"])
                w.writerow(["sample_old", "baseline", "same_task_01", str(root / "old.txt")])
                w.writerow(["sample_new", "challenger", "same_task_01", str(root / "new.txt")])
            out, key = root / "blind", root / "secret-key.csv"
            self.assertEqual(prepare(manifest, out, key), 2)
            files = list(out.iterdir())
            self.assertEqual(len(files), 2)
            self.assertEqual({p.read_text(encoding="utf-8") for p in files}, {"old prose", "new prose"})
            rows = list(csv.DictReader(key.open(encoding="utf-8")))
            self.assertEqual(len(rows), 2)
            self.assertEqual({r["condition"] for r in rows}, {"baseline", "challenger"})
            self.assertTrue(all(r["blind_id"] in r["blinded_filename"] for r in rows))

    def test_rejects_unpaired_condition(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_text("a", encoding="utf-8")
            manifest = root / "manifest.csv"
            with manifest.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(["sample_id", "condition", "pair_id", "manuscript_path"])
                w.writerow(["a", "baseline", "pair1", str(root / "a.txt")])
            with self.assertRaises(ValueError):
                read_manifest(manifest)

    def test_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_text("a", encoding="utf-8")
            (root / "b.txt").write_text("b", encoding="utf-8")
            manifest = root / "manifest.csv"
            with manifest.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(["sample_id", "condition", "pair_id", "manuscript_path"])
                w.writerow(["a", "A", "p1", str(root / "a.txt")])
                w.writerow(["b", "B", "p1", str(root / "b.txt")])
            out = root / "blind"
            out.mkdir()
            with self.assertRaises(ValueError):
                prepare(manifest, out, root / "key.csv")


if __name__ == "__main__":
    unittest.main()
