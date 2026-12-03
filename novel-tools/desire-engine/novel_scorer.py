#!/usr/bin/env python3
"""Novel Scorer 2.0: evidence-oriented Chinese prose diagnostics."""
from __future__ import annotations
import argparse, json, re, statistics
from collections import Counter
from pathlib import Path
try:
    import regex as rx
except ImportError:
    rx = re
try:
    import jieba
except ImportError:
    jieba = None
VERSION = "2.0.0"
HEADING = rx.compile(r"(?m)^\s*(第[〇零一二三四五六七八九十百千万\d]+章[^\n]*|序章[^\n]*|楔子[^\n]*|终章[^\n]*|尾声[^\n]*)\s*$")
SPLIT = re.compile(r"(?<=[。！？!?；;])\s*")
TOKEN = re.compile(r"[\u4e00-\u9fff]+|[A-Za-z]+|\d+")
STOP = set("的 了 着 是 我 你 他 她 它 我们 你们 他们 一个 一种 这 那 而 又 就 都 也 还 把 被 让 向 从 在 对 与 和 及 或 但 如果 因为 所以 然后 已经 正在".split())
def clean(s): return re.sub(r"\s+", "", s)
def split_chapters(text):
    ms=list(HEADING.finditer(text))
    if not ms: return [{"index":1,"title":"全文","text":text}]
    out=[]
    if text[:ms[0].start()].strip(): out.append({"index":1,"title":"前置文本","text":text[:ms[0].start()]})
    for i,m in enumerate(ms):
        end=ms[i+1].start() if i+1<len(ms) else len(text)
        out.append({"index":len(out)+1,"title":m.group(1).strip(),"text":text[m.end():end]})
    return out
def tokenize(text):
    words=jieba.lcut(text) if jieba else TOKEN.findall(text)
    return [w.strip() for w in words if len(w.strip())>1 and w.strip() not in STOP]
def features(ch):
    text=ch["text"]; paras=[p.strip() for p in re.split(r"\n\s*\n",text) if len(clean(p))>=20]
    sents=[s.strip() for s in SPLIT.split(text) if len(clean(s))>=8]
    toks=tokenize(text); counts=Counter(toks); chars=len(clean(text))
    dialogue=sum(len(clean(x)) for x in re.findall(r"[“「『](.*?)[”」』]",text,re.S))
    return {"title":ch["title"],"characters":chars,"paragraphs":len(paras),"sentences":len(sents),
      "avg_sentence_chars":round(statistics.mean([len(clean(s)) for s in sents]),1) if sents else 0,
      "dialogue_ratio":round(dialogue/chars,3) if chars else 0,
      "unique_token_ratio":round(len(set(toks))/len(toks),3) if toks else 0,
      "high_frequency_terms":[{"term":w,"count":n} for w,n in counts.most_common(12) if n>=8],
      "_tokens":toks}
def jaccard(a,b): return len(a&b)/len(a|b) if a|b else 0.0
def base_report(text):
    fs=[features(c) for c in split_chapters(text)]; findings=[]
    for i,f in enumerate(fs):
        if f["characters"]<500: findings.append({"level":"INFO","code":"SHORT_CHAPTER","chapter":f["title"],"message":f"本章仅 {f['characters']} 个去空白字符，检查场景是否充分展开。"})
        if f["avg_sentence_chars"]>65: findings.append({"level":"WARN","code":"LONG_SENTENCES","chapter":f["title"],"message":"平均句长偏高，抽查是否连续解释或复句堆叠。"})
        if f["unique_token_ratio"] and f["unique_token_ratio"]<.22 and len(f["_tokens"])>100: findings.append({"level":"WARN","code":"LOW_LEXICAL_VARIETY","chapter":f["title"],"message":"词汇多样性偏低，可能是术语集中，也可能存在表达重复。"})
        for w,n in f["high_frequency_terms"][:5]: findings.append({"level":"INFO","code":"FREQUENT_TERM","chapter":f["title"],"message":f"词语“{w}”出现 {n} 次，供抽查。"})
        if i:
            overlap=jaccard(set(fs[i-1]["_tokens"]),set(f["_tokens"]))
            if overlap>=.38 and len(fs[i-1]["_tokens"])>=30 and len(f["_tokens"])>=30:
                findings.append({"level":"WARN","code":"CHAPTER_LEXICAL_OVERLAP","chapter":f["title"],"message":f"与上一章词汇集合重叠率 {overlap:.2f}，核对是否复述。"})
    chapters=[{k:v for k,v in f.items() if not k.startswith("_")} for f in fs]
    return {"version":VERSION,"mode":"base","chapter_count":len(fs),"total_characters":sum(f["characters"] for f in fs),
      "chapters":chapters,"findings":findings,"limitations":["词频、词汇重叠和句长只是文本信号，不等于注水或文学质量。",
      "程序不判断人物动机、因果、情绪有效性或读者是否想继续读。","需结合 ULF、Desire Engine 和独立盲读；不得把告警数量当成小说分数。"]}
def add_semantic(report,text,model_name,threshold):
    try:
        from sentence_transformers import SentenceTransformer
        import numpy as np
    except ImportError as e: raise RuntimeError("缺少深度语义依赖，请安装 requirements-semantic.txt") from e
    model=SentenceTransformer(model_name); snippets=[]
    for ch in split_chapters(text):
        for p in re.split(r"\n\s*\n",ch["text"]):
            p=p.strip()
            if len(clean(p))>=45: snippets.append((ch["title"],p[:600]))
    pairs=[]
    if len(snippets)>=2:
        emb=model.encode([x[1] for x in snippets],normalize_embeddings=True,show_progress_bar=False)
        for i in range(len(snippets)):
            for j in range(i+1,len(snippets)):
                if snippets[i][0]==snippets[j][0]: continue
                score=float(np.dot(emb[i],emb[j]))
                if score>=threshold: pairs.append({"similarity":round(score,4),"chapter_a":snippets[i][0],"chapter_b":snippets[j][0],"excerpt_a":snippets[i][1][:180],"excerpt_b":snippets[j][1][:180]})
    pairs.sort(key=lambda x:x["similarity"],reverse=True); report["semantic_pairs"]=pairs[:100]; report["mode"]="semantic"
    for p in pairs[:100]: report["findings"].append({"level":"REVIEW","code":"SEMANTIC_PARAGRAPH_SIMILARITY","chapter":p["chapter_b"],"message":f"与 {p['chapter_a']} 存在语义相似段落（{p['similarity']:.3f}），请核对是否必要回顾。"})
def to_md(r):
    out=[f"# Novel Scorer {r['version']} 报告","",f"- 模式：{r['mode']}",f"- 章节数：{r['chapter_count']}",f"- 去空白字符：{r['total_characters']}","","## 章节特征","","|章节|字符|段落|句子|平均句长|对话比例|词汇多样性|","|---|---:|---:|---:|---:|---:|---:|"]
    for c in r["chapters"]: out.append(f"|{c['title']}|{c['characters']}|{c['paragraphs']}|{c['sentences']}|{c['avg_sentence_chars']}|{c['dialogue_ratio']}|{c['unique_token_ratio']}|")
    out += ["","## 风险信号",""]
    for f in r["findings"]: out.append(f"- **[{f['level']}] {f['code']} / {f['chapter']}**：{f['message']}")
    if not r["findings"]: out.append("未触发当前阈值。")
    if r.get("semantic_pairs"):
        out += ["","## 语义相似候选",""]
        for p in r["semantic_pairs"][:30]: out += [f"### {p['chapter_a']} ↔ {p['chapter_b']}（{p['similarity']:.3f}）",f"- A：{p['excerpt_a']}",f"- B：{p['excerpt_b']}",""]
    out += ["","## 边界",""]+["- "+x for x in r["limitations"]]
    return "\n".join(out)+"\n"
def main():
    ap=argparse.ArgumentParser(description="Novel Scorer 2.0 — diagnostics, not a literary score")
    ap.add_argument("manuscript",type=Path); ap.add_argument("--json-out",type=Path,default=Path("novel-score.json")); ap.add_argument("--md-out",type=Path,default=Path("novel-score.md"))
    ap.add_argument("--semantic",action="store_true"); ap.add_argument("--model",default="BAAI/bge-small-zh-v1.5"); ap.add_argument("--threshold",type=float,default=.82)
    a=ap.parse_args(); text=a.manuscript.read_text(encoding="utf-8-sig"); report=base_report(text)
    if a.semantic: add_semantic(report,text,a.model,a.threshold)
    a.json_out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8"); a.md_out.write_text(to_md(report),encoding="utf-8")
    print(f"Novel Scorer {VERSION}: {report['chapter_count']} chapters, {len(report['findings'])} findings")
if __name__=="__main__": main()
