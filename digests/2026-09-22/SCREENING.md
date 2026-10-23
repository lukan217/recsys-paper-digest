# 2026-09-22 来源覆盖与筛选记录

[返回日报](README.md)

## 来源与覆盖边界

- 使用已安装的 `daily-arxiv-digest`；结构检查和 31 项自动测试均通过，本次未修改 Skill。
- 从上次成功状态恢复，抓取窗口为 2026-09-20 23:02:47 UTC 至 2026-09-22 05:01:02 UTC，含 6 小时重叠并按完整版本 ID 去重。
- 优先读取 [arXiv 官方 cs.IR RSS](https://rss.arxiv.org/rss/cs.IR)。当前公告批次为 2026-09-22 04:00:14 UTC，与已记录的上一批次连续，覆盖判定为 `announcement_batch / covered`；未触发 arXiv API 回退。
- 共取得 39 篇新候选；宽召回 9 篇进入官方 HTML/PDF 全文核查，最终入选 4 篇、排除 35 篇、待核实 0 篇。不存在因读取失败而排除的候选。
- PDF 自动布局组件尝试访问微软遥测端点时被拒绝；未放行。正文核查改用 arXiv 官方 HTML、官方 PDF 与本地 Poppler/PyMuPDF 基础能力，不影响来源版本或证据核验。

## 全文核查决定

| 论文 | 平台归属 | 生产 A/B | 决定与原文位置 |
| --- | --- | --- | --- |
| [Beyond Raw Engagement](https://arxiv.org/abs/2609.22747v1) | yes：Netflix，PDF 首页 | yes | 入选。§4.2、图2：11 次首页 row-removal 生产 A/B 作为增量性真值，与离线估计的 $R^2=0.8212$；这是估计器验证，不是产品 lift。 |
| [MuSeR](https://arxiv.org/abs/2609.23677v1) | yes：百度，PDF 首页 | yes | 入选。§III-D、§IV-D、表V：用户 ID 固定分桶、多周、每桶每日千万级；Feed DAU 相对 +0.26%，总会话时长相对 +0.89%，均 $p<0.05$。 |
| [UNIQUE](https://arxiv.org/abs/2609.23718v1) | yes：百度，PDF 首页 | yes | 入选。§4.4、表4：一周生产流量 A/B；总观看时长 +0.96%，总分发量 +1.08%，留存 +0.70%，内部检验 $p<0.05$。 |
| [Explainable Recommendations at Scale](https://arxiv.org/abs/2609.23877v1) | yes：Google，PDF 首页 | yes | 入选。§4.2–4.3、表1：YouTube Music 两周用户分组 A/B；YDD 互动 +22.43%（95% CI [16.93%, 27.93%），发现留存指标 +8.07%（95% CI [0.90%, 15.24%]）。 |
| [Guided SID](https://arxiv.org/abs/2609.22227v1) | yes：Meta，PDF 首页 | no | 排除。表2与附录C的 matched end-to-end A/B 是固定评测切片、每臂 $N=10{,}000$ 的离线召回对照，不是生产用户流量实验。 |
| [Inherit4Rec](https://arxiv.org/abs/2609.23111v1) | yes：工业作者，PDF 首页 | no | 排除。§6、表1–3仅报告 KuaiRand 与工业日志上的离线 GAUC。 |
| [Answer-Oriented Context Construct](https://arxiv.org/abs/2609.23354v1) | yes：百度，PDF 首页 | no | 排除。§VIII、表II是自动/人工检索与答案质量评估，未说明生产用户随机分桶或业务指标。 |
| [Structured Semantic Supervision](https://arxiv.org/abs/2609.23646v1) | 有工业作者 | no | 排除。全文仅报告 LLM 标注与商品检索离线实验。 |
| [GradCIR](https://arxiv.org/abs/2609.24152v1) | yes：Walmart，PDF 首页 | no | 排除。系统已服务真实视觉搜索流量，但论文只给离线 NDCG/Recall 和部署事实，未报告生产 A/B。 |

## 其余 30 篇的摘要阶段筛选

其余工作分别属于公开基准或离线检索/推荐实验（如 ECP-Bench、SciFact/BEIR 混合检索、时间检索、RAG 压缩与 Agentic Retrieval）、观察性搜索审计、法律/医疗/灾害抽取等非搜广推主题，或没有大型平台生产流量 A/B。逐篇状态和理由已保存在本次运行的 `selected.json`；没有把“摘要未提公司或 A/B”作为单独排除依据。

## 入选证据的使用边界

四篇均以论文作者报告为证据，并未取得平台内部实验数据。Netflix 的 $R^2$ 衡量离线估计与移除实验真值的一致性；MuSeR 与 UNIQUE 报告的是相对变化，但置信区间或完整分桶细节并不齐全；YouTube Music 的 4.1% New Nominator Views 和 74% Uniqueness Rate 是构成/占比，不是相对提升。日报按这些原始口径陈述，不跨论文合并、不将离线指标改写为线上收益。
