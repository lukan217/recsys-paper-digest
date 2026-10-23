# 2026-09-21 来源覆盖与筛选记录

[返回日报](README.md)

## 来源与覆盖边界

- 使用已安装 daily-arxiv-digest；脚本与 GitHub 提交 `4b8bea9c1eba82ce7a670a1310b909e959697ec9` 一致，31 项测试通过。本次未修改 Skill。
- 从上次成功状态恢复，窗口为 2026-09-17 23:06:32 UTC 至 2026-09-21 05:02:47 UTC（北京时间 9 月 18 日 07:06 至 9 月 21 日 13:02）。窗口含 6 小时重叠，并按完整版本 ID 去重。
- 先读取 [官方 cs.IR RSS](https://rss.arxiv.org/rss/cs.IR)，Feed 构建时间为 2026-09-21 04:00:44 UTC。由于旧状态未保存可用于认证连续性的 RSS 批次，跨周末连续覆盖尚未证实；不能据此认定完整公告覆盖。
- 补查 [官方 arXiv API](https://export.arxiv.org/api/query?search_query=cat%3Acs.IR&start=0&max_results=100&sortBy=submittedDate&sortOrder=descending)。合并当前 RSS 的 new/cross 与 API 首次提交时间窗口结果，得到 8 篇未处理候选，全部读取当前版本官方 HTML 与 PDF。
- 来源覆盖标记为 `submission_window / limited`：API 首次提交日期不能认证历史 cross-list 公告完整性。以下筛选结论仅针对取得的 8 篇，不声称覆盖所有历史公告。
- 最终：入选 2 篇、排除 6 篇、待核实 0 篇。不存在因读取失败而排除的候选。

## 逐篇决定

| 论文 | 平台归属 | 生产 A/B | 决定与原文位置 |
| --- | --- | --- | --- |
| [Hybrid GPU–CPU Retrieval](https://arxiv.org/abs/2609.21281v1) | yes：Meta，PDF 首页 | yes | 入选。§6.1、§6.4、表2：9天、账号持久分桶、约1:1，对比旧CPU-only配置；GSRR相对+2.01%，保守95%CI[+1.71%,+2.32%]。系统多组件处理，不拆分归因，不将独立通道实验涨幅相加。 |
| [EvoPilot / Verify, Don't Trust](https://arxiv.org/abs/2609.21257v1) | yes：Meta，PDF 首页 | yes | 入选。§5.5、表6：7天随机账号实验，固定checkpoint与其余系统、启用interaction head，美国/加拿大VDD切片GSRR相对+0.66%。只验证下游模型改动，不证明Agent优于人工；数值CI/p值及保留的guardrails未报告。 |
| [ADAPT](https://arxiv.org/abs/2609.21308v1) | yes：阿里淘天，PDF 首页 | no | 排除。§4、附录A只给出AuctionNet-dense/sparse基准与消融；Conversions、Score并非生产A/B。 |
| [MAGIC](https://arxiv.org/abs/2609.21018v1) | no：香港理工大学、南方科技大学 | no | 排除。PDF首页；§5、附录B/C为ViDoRe离线检索和压缩评测，未报告生产A/B。 |
| [Predictable Failure in Multi-Hop Retrieval](https://arxiv.org/abs/2609.22056v1) | no：个人作者，未列合格平台 | no | 排除。PDF首页；§6–7为MuSiQue、2Wiki、HoVer离线评测和置信度校准。 |
| [AutoRecLab](https://arxiv.org/abs/2609.21863v1) | no：Siegen、Göttingen大学 | no | 排除。PDF首页；§3.1报告本地实验代码生成的九次运行，不是生产用户流量实验。 |
| [News Recommendation Engineers访谈](https://arxiv.org/abs/2609.21547v1) | no：高校/学术机构 | no | 排除。PDF首页；§3–4是九家新闻机构15次半结构访谈；被访机构使用现网推荐不等于本研究做了A/B。 |
| [APCL](https://arxiv.org/abs/2609.21475v1) | no：香港科技大学 | no | 排除。题名页/官方HTML作者区；§4为两个时尚推荐数据集的离线实验。 |

## 入选证据的使用边界

两篇均以论文作者报告为证据，不代表取得内部实验数据。Hybrid 的 DCG@20 是模型评分相关性，不是独立人工相关性标签；GSRR 是实质互动代理，不等于直接报告长期留存提升。EvoPilot 的37天活动、9轮完整操作样本、回放保护测试、7天模型线上A/B是不同证据层次，不合并为Agent因果收益。

