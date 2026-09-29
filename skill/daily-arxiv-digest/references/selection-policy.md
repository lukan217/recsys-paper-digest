# 选题范围

从本次抓取窗口内带 `cs.IR` 分类、尚未处理的论文版本，以及此前保留的待核实版本中筛选，cross-list 也可进入宽召回：

- 搜索：查询理解、召回、稀疏/稠密/生成式检索、排序、相关性、索引和向量检索等
- 推荐：召回、粗排、精排、序列建模、多目标建模、特征交叉、用户/物品建模、CTR/CVR/CTCVR、push推荐等
- 广告：广告召回/排序、CTR/CVR、出价、拍卖、预算分配、投放优化和 uplift。
- 大模型在搜广推中的应用：LLM、Agent、生成式搜索/推荐等，须直接涉及检索、排序、推荐或广告任务。

标题摘要阶段宁可多召回边界论文，不要在这里判断工业价值。按论文解决的任务判断，不按关键词排除：通用 RAG/QA、Agent、文档理解、Text-to-SQL 和垂直应用，只有在明显不涉及上述任务时才排除。

摘要没有提及 A/B 或公司不等于不符合硬门槛。与检索/排序相关的库、Agent 证据恢复、RAG 索引等边界论文先进入宽召回；只在任务明确不相关时作摘要级排除。材料不可用时记 pending，不用旧日报的排除结论代替此次核对。

先从当前版本 PDF 首页和实验部分核验。以下两项必须同时满足才入选；已充分核实一项不满足即可停止，不必继续深读方法，另一项记未检查而非 no：

- **大型互联网/科技平台作者**：PDF 首页至少一位作者明确隶属于具有大规模线上产品或基础设施的成熟互联网、电商、内容或广告平台公司，例如 Google、Meta、Microsoft、Amazon、ByteDance、Alibaba、Tencent、Kuaishou、Meituan、Baidu、Netflix、Spotify、Huawei、Xiaohongshu。公司研究院可计入。仅有初创公司、咨询公司、传统金融/保险企业、政府单位、非营利机构、大学、独立研究者或模糊企业邮箱不计入；不要仅凭公司名称、融资情况或作者履历猜测。未列举但明显同等级的公司可计入，并在筛选记录中说明规模依据。
- **线上 A/B**：正文明确描述生产流量上的 control/treatment 或 A/B/online experiment，并报告线上业务指标变化。离线 AUC、CTR/CVR 指标名、公开工业数据集、simulation 和 online inference 都不算线上 A/B。
- 对两项证据分别记录 `yes`（核实）、`no`（已检查但未找到符合定义的报告）或 `unclear`（无法判断）及原文位置。只有两项均为 `yes` 才入选；任一项为 `no` 或 `unclear` 都不进入日报。可读材料不足导致的 `unclear` 需先补查或保留待核实状态，不能当作已完成筛选。

最终 `selected.json` 使用以下结构；`large_tech_company` 与 `online_ab` 必须都是 `yes`，`company`、`company_evidence` 和 `online_ab_evidence` 必须有实质内容：

文件必须包含 `decisions`，以完整版本 ID 为键，覆盖全部候选。每项含 `status`（selected/excluded/pending）、`stage`（abstract/fulltext）和具体 `reason`。selected 与 paper_ids 完全对应，stage 为 fulltext。pending 保留原候选元数据跨窗口重试。

排除也要有可检查的依据：
- 摘要级排除只允许 `gate: "off_topic"`，理由指向任务不相关；不凭摘要缺少机构或 A/B 排除。
- 机构/实验排除使用 `gate: "company"` 或 `"online_ab"`，`read_status: "available"`，并记录 `source: {"path":"papers/完整版本ID/screening.txt","locator":"第5节实验及结论","sha256":"实际来源文件的SHA-256"}`。path 相对本次运行目录，哈希由 screen 输出。机构证据通常使用 first-page.txt。
- 只有首页可读时可用 `read_status: "partial"` 做机构排除；不能据不完整实验正文判断没有 A/B。`unavailable` 一律 pending，除非另有可读的充分排除证据并据该来源记录。

同一版本仍无法获取正文时允许继续 pending，并记录原因；不得为了获得 success 把它改成 excluded。

在证据记录中写清生产变更（替换/新增通道/组合改造）、baseline、周期、流量或随机单位、指标单位、显著性、资源变化，以及对应章节/表号。未披露项显式标记，不因此自动排除已核实 A/B 的工作，但应降低结论强度。证据需能追溯到本次读取的原文，不是二次摘要。

```json
{
  "paper_ids": ["2608.00001v1"],
  "decisions": {
    "2608.00001v1": {
      "status": "selected",
      "stage": "fulltext",
      "reason": "已核实 PDF 首页机构和生产线上 A/B，见下方 evidence"
    }
  },
  "evidence": {
    "2608.00001v1": {
      "large_tech_company": "yes",
      "company": "Example Technology",
      "company_evidence": "PDF 首页作者机构明确标注 Example Technology",
      "online_ab": "yes",
      "online_ab_evidence": "实验正文报告生产流量随机分桶、周期及业务指标变化"
    }
  }
}
```
