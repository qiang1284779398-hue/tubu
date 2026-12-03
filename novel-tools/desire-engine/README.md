# Novel Scorer 2.0 + Desire Engine

本目录包含三套工具：Desire Engine 负责欲望/行动链结构审计；reader_benchmark.py 与 blind_prepare.py 负责真实读者盲测；novel_scorer.py 负责正文文本诊断，不输出小说总分。

## 安装
基础模式：

```bash
python -m pip install -r requirements.txt
```

深度语义模式（本地模型，首次需下载模型文件）：

```bash
python -m pip install -r requirements-semantic.txt
```

默认模型 BAAI/bge-small-zh-v1.5；无付费 API。模型下载后可本地缓存复用。模型体积和内存开销较大，手机端建议使用基础模式。

## 使用
基础扫描：

```bash
python novel_scorer.py 小说正文.txt --json-out report.json --md-out report.md
```

语义扫描：

```bash
python novel_scorer.py 小说正文.txt --semantic --model BAAI/bge-small-zh-v1.5 --threshold 0.82
```

分析章节字符数、段落/句子数量、平均句长、对话比例、词汇多样性、高频词、相邻章节词汇重叠；可选跨章节语义相似段落候选，附两边正文摘录供人工复核。

## 边界
词频、句长、对话比例和相似度都是筛查信号。高相似可能是必要回顾、固定术语或刻意复现；低相似也不代表剧情新鲜。语义模型不判断重复是否有害，不判断人物魅力、因果或读者情绪。不得把告警数量相加成总分。新阈值必须用已知好/坏样本校准，再用未参与调参的盲测集复验。

## 建议流程
1. Desire Engine 检查欲望行动链登记。
2. Novel Scorer 检查正文文本特征和重复候选。
3. ULF 继续负责事实、因果、时间、知识来源、感知和连续性。
4. blind_prepare.py + reader_benchmark.py 做独立读者 A/B 盲测。
