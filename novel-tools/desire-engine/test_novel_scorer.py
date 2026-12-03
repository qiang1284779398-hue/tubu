import unittest
from novel_scorer import base_report, split_chapters
class Tests(unittest.TestCase):
 def test_split(self): self.assertEqual(len(split_chapters("第1章\n"+"正文。"*80+"\n第2章\n"+"正文。"*80)),2)
 def test_features(self):
  r=base_report("第1章\n"+("他走进房间，看见桌上放着一封信。她没有说话。"*80))
  self.assertEqual(r["chapter_count"],1); self.assertIn("dialogue_ratio",r["chapters"][0]); self.assertTrue(r["limitations"])
 def test_no_fake_score(self):
  r=base_report("正文内容。"); self.assertNotIn("score",r); self.assertNotIn("overall_score",r)
if __name__=="__main__": unittest.main()
