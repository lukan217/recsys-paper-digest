# 2026-09-29 来源覆盖与筛选记录

- 首选来源：arXiv `cs.IR` RSS；Feed 批次为 2026-09-29 04:00:04 UTC。
- 覆盖判定：RSS 无法证明与上次成功批次连续，按规则回退到 arXiv API。
- API 覆盖口径：首次提交时间窗口，状态为 `limited`；无法认证该历史窗口的 cross-list 公告完整性。
- 抓取窗口：2026-09-27 23:03:38 UTC 至 2026-09-29 05:03:00 UTC。
- 新候选：24 篇。
- 宽召回并阅读全文：21 篇。
- 最终入选：1 篇。
- 待核实：0 篇。

## 入选证据

- `2609.34383v1`｜Alibaba International Digital Commerce Group｜C2P：当前 v1 PDF 首页五位作者均明确隶属 Alibaba International Digital Commerce Group。第 5.6 节报告 AliExpress 上 7 天、10% live traffic 的线上 A/B；相对生产 Qwen2.5-VL SFT，搜索相关筛选项 +37.2%、筛选使用率 +15.6%、筛选会话 CTR +3.3%，另有卖家发布和商品卡收益。

## 最接近门槛但被排除的候选

- `2609.35031v1`｜PEAR：正文确有随机生产流量 A/B，两个搜索任务的 Main Order/DAU 分别提升 2.7336% 和 3.2957%，但当前 PDF 首页只写匿名 `Global E-Commerce Agentic Search Team`，联系邮箱为 Gmail，未明确标注可核实的大型科技平台归属，因此公司硬门槛不成立。
- `2609.34552v1`｜Kuaishou｜EvoSkillRec：PDF 首页含快手作者，且使用内部工业语料做离线验证；正文明确把生产流量验证列为后续工作，没有线上 A/B。
- `2609.35430v1`｜Brave｜SpeakGR：公司归属可核实，但实验只覆盖 MS MARCO、Natural Questions 与 WikiText 的离线检索和语言漂移指标。
- `2609.35739v1`｜Cohere｜RCP：公司归属可核实，但工作是相关性标注与重排评测的离线研究，没有生产线上 A/B。
- `2609.35184v1`｜PwC China AI Center｜5W1H+Which：正文明确说明尚未开展实验，图示为拟议机制而非已部署系统。

## 解析与验收说明

21 篇宽召回论文优先读取 arXiv 官方 HTML，并以当前版本 PDF 首页及实验页核实机构和线上实验。两篇 HTML 自动完整性检查未通过的论文使用官方 PDF 与 Poppler 手工核查：`2609.35034v1` 为早稻田大学的合成点击 OPE 实验，`2609.35184v1` 为尚未实证的设计稿。未启用会触发非必要遥测的布局组件。

C2P 的 PDF 第 1、4、7 页已人工视觉复核，确认作者机构、Figure 2 架构节点与完整图注、Table 10 和第 5.6 节线上结果均清晰可读。发布图来自当前 v1 PDF，已在压缩后重新解码与目视检查；正文图片使用仓库内相对路径。
