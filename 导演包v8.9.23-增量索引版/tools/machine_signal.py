#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MSL: deterministic read-only chapter measurements; standard library only."""
import argparse,hashlib,json,math,re,statistics,unicodedata
from pathlib import Path
def dist(v):
 v=sorted(float(x) for x in v)
 if not v:return dict(count=0,median=None,p25=None,p75=None,min=None,max=None,mad=None)
 def q(p):
  x=(len(v)-1)*p;a=int(x);b=math.ceil(x);return v[a] if a==b else v[a]*(b-x)+v[b]*(x-a)
 md=statistics.median(v)
 return dict(count=len(v),median=round(md,3),p25=round(q(.25),3),p75=round(q(.75),3),min=round(v[0],3),max=round(v[-1],3),mad=round(statistics.median(abs(x-md) for x in v),3))
def length(s):return sum(not c.isspace() and not unicodedata.category(c).startswith("P") for c in s)
def measure(text,n):
 text=text.replace("\ufeff","").replace("\r\n","\n").replace("\r","\n")
 ss=[x.strip() for x in re.split(r"[。！？!?；;.…]+",text) if x.strip()]
 pp=[x.strip() for x in re.split(r"\n\s*\n+",text.strip()) if x.strip()]
 spans=[]
 for a,b in (("“","”"),("‘","’"),("「","」"),("『","』"),('"','"')):
  pat=re.escape(a)+r".*?"+re.escape(b) if a!=b else r'"[^"\n]*"'
  spans += [(x.start(),x.end()) for x in re.finditer(pat,text,re.S)]
 ns=sum(not c.isspace() for c in text); qc=sum(not c.isspace() for x,y in spans for c in text[x+1:y-1])
 pc=sum(unicodedata.category(c).startswith("P") for c in text)
 uq=sum((text.count(a)%2 if a==b else abs(text.count(a)-text.count(b))) for a,b in (("“","”"),("‘","’"),("「","」"),("『","』"),('"','"')))
 met=dict(nonspace_chars=ns,cjk_chars=sum("\u3400"<=c<="\u9fff" or "\uf900"<=c<="\ufaff" for c in text),line_count=sum(bool(x.strip()) for x in text.splitlines()),sentence_count=len(ss),paragraph_count=len(pp),sentence_length=dist([length(x) for x in ss]),paragraph_length=dist([length(x) for x in pp]),quoted_span_count=len(spans),quoted_text_share=round(qc/max(1,ns),4),unmatched_quote_count=uq,punctuation_count=pc,punctuation_share=round(pc/max(1,ns),4))
 limits=[]
 if ns<200:limits.append("文本少于200个非空白字符")
 if len(ss)<5:limits.append("句子样本少于5")
 if len(pp)<3:limits.append("段落样本少于3")
 if uq:limits.append("存在未配对引号")
 return dict(schema_version="1.0.0",chapter=n,source_sha256=hashlib.sha256(text.encode()).hexdigest(),metrics=met,limitations=limits)
def update(root,n):
 root=Path(root); paths=sorted((root/"chapters").glob("vol*/ch%04d.md"%n))
 if len(paths)!=1:raise ValueError("已发布章不存在或跨卷重复")
 p=paths[0]; row=measure(p.read_text(encoding="utf-8"),n); d=root/"scan_index"/"msl";d.mkdir(parents=True,exist_ok=True); f=d/"chapters.json"
 try:data=json.loads(f.read_text(encoding="utf-8"))
 except Exception:data={}
 data[str(n)]=row
 prev=[data[k] for k in sorted(data,key=int) if int(k)<n][-20:]
 cmp={"prior_n":len(prev),"status":"ready" if len(prev)>=5 else "insufficient_prior","fields":{}}
 if len(prev)>=5:
  for k in ("nonspace_chars","paragraph_count","quoted_text_share","punctuation_share","paragraph_length"):
   vals=[x["metrics"][k] if k!="paragraph_length" else x["metrics"][k]["median"] for x in prev]; vals=[float(x) for x in vals if x is not None]
   cur=row["metrics"][k] if k!="paragraph_length" else row["metrics"][k]["median"]
   if vals and cur is not None:
    md=statistics.median(vals);cmp["fields"][k]={"current":cur,"prior_median":md,"prior_MAD":statistics.median(abs(x-md) for x in vals),"delta":cur-md,"percent":(cur-md)/md*100 if md else None}
 row["relative_to_prior"]=cmp;data[str(n)]=row
 f.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 ordered=[data[k] for k in sorted(data,key=int)]
 if len(ordered)>=20 and len(ordered)%20==0:
  cyc=ordered[-20:]; fields=("nonspace_chars","cjk_chars","line_count","sentence_count","paragraph_count","quoted_span_count","quoted_text_share","unmatched_quote_count","punctuation_count","punctuation_share")
  summary={k:dist([x["metrics"][k] for x in cyc]) for k in fields}
  summary["sentence_length_median"]=dist([x["metrics"]["sentence_length"]["median"] for x in cyc])
  summary["paragraph_length_median"]=dist([x["metrics"]["paragraph_length"]["median"] for x in cyc])
  report=["# MSL 20章周期测量报告","","- 仅原始统计；无质量分、阈值、警报或改稿指令。","","| 指标 | count | median | p25 | p75 | min | max |","|---|---:|---:|---:|---:|---:|---:|"]
  for k,v in summary.items():report.append("| %s | %s | %s | %s | %s | %s | %s |"%(k,v["count"],v["median"],v["p25"],v["p75"],v["min"],v["max"]))
  (d/("cycle_%04d-%04d.md"%(cyc[0]["chapter"],cyc[-1]["chapter"]))).write_text("\n".join(report)+"\n",encoding="utf-8")
 return row
def main():
 a=argparse.ArgumentParser();a.add_argument("--root",required=True);a.add_argument("--chapter",type=int,required=True);x=a.parse_args();r=update(x.root,x.chapter);print("MSL_MEASURED｜第%d章｜非空白字符%d｜句%d｜段%d｜只测量不裁决"%(x.chapter,r["metrics"]["nonspace_chars"],r["metrics"]["sentence_count"],r["metrics"]["paragraph_count"]))
if __name__=="__main__":main()
