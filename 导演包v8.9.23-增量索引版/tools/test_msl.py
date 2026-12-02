#!/usr/bin/env python3
import importlib.util,tempfile,hashlib,json
from pathlib import Path
p=Path(__file__).resolve().parent/"machine_signal.py";s=importlib.util.spec_from_file_location("msl",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def ck(x,n):
 print(("PASS " if x else "FAIL ")+n)
 if not x:raise SystemExit(1)
t="人物说：“收到。”他核对回单。随后签字。"
a=m.measure(t,1);ck(a==m.measure(t,1),"重复测量确定性");ck(a["metrics"]["quoted_span_count"]==1,"成对引号统计")
with tempfile.TemporaryDirectory() as td:
 root=Path(td);v=root/"chapters"/"vol01";v.mkdir(parents=True)
 for n in range(1,21):(v/("ch%04d.md"%n)).write_text(("正文句子。对方核对并签字。\n\n"*8),encoding="utf-8")
 before=hashlib.sha256((v/"ch0020.md").read_bytes()).hexdigest()
 for n in range(1,21):m.update(root,n)
 data=json.loads((root/"scan_index"/"msl"/"chapters.json").read_text())
 ck(len(data)==20 and before==hashlib.sha256((v/"ch0020.md").read_bytes()).hexdigest(),"逐章记录且正文只读")
 ck(len(list((root/"scan_index"/"msl").glob("cycle_*.md")))==1,"20章周期报告自动生成")
 ck(data["6"]["relative_to_prior"]["status"]=="ready","第6章起具备5章历史参照")
print("MSL_TEST_PASS")
