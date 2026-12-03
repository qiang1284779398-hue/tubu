import unittest
from desire_engine import validate, audit

class T(unittest.TestCase):
    def data(self):
        return {"manuscript":"主角把钥匙塞进袖口。对手命令守卫全部去东门集合。",
        "characters":[{"name":"主角"},{"name":"对手"}],
        "desires":[
        {"id":"D1","character":"主角","want":"拿到账册","stakes":"坐牢","cost":"暴露秘密","strategy":"潜入","active_chapters":[1,3]},
        {"id":"D2","character":"对手","want":"销毁账册","stakes":"失去职位","cost":"牺牲盟友","strategy":"调走守卫","active_chapters":[1,3]}],
        "actions":[
        {"id":"A1","desire_id":"D1","chapter":1,"action":"潜入取钥匙","immediate_result":"钥匙到手","evidence_quote":"主角把钥匙塞进袖口"},
        {"id":"A2","desire_id":"D2","chapter":2,"action":"调走守卫","immediate_result":"仓库空档","evidence_quote":"对手命令守卫全部去东门集合"}],
        "conflicts":[{"desire_a":"D1","desire_b":"D2","collision":"争夺账册","consequence":"双方摊牌"}]}
    def test_valid(self): self.assertEqual(validate(self.data()),[])
    def test_evidence(self): self.assertFalse(any(x["code"]=="EVIDENCE_NOT_FOUND" for x in audit(self.data(),self.data()["manuscript"])["findings"]))
    def test_missing_quote(self):
        d=self.data(); d["actions"][0]["evidence_quote"]="不存在"
        self.assertTrue(any(x["code"]=="EVIDENCE_NOT_FOUND" for x in audit(d,d["manuscript"])["findings"]))
    def test_no_agency(self):
        d=self.data(); d["actions"]=[d["actions"][1]]
        self.assertTrue(any(x["code"]=="DESIRE_WITHOUT_AGENCY" for x in audit(d,d["manuscript"])["findings"]))
    def test_passenger(self):
        d=self.data(); d["characters"].append({"name":"路人"})
        self.assertTrue(any(x["code"]=="PASSENGER_CHARACTER" for x in audit(d,d["manuscript"])["findings"]))
    def test_fake_conflict(self):
        d=self.data(); d["desires"][1]["want"]="拿到账册"; d["desires"][1]["stakes"]="坐牢"
        self.assertTrue(any(x["code"]=="FAKE_CONFLICT" for x in audit(d,d["manuscript"])["findings"]))

if __name__=="__main__": unittest.main()
