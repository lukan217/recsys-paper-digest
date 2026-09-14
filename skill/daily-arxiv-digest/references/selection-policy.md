# 选题范围

只从本次抓取窗口内带 `cs.IR` 分类、尚未处理的论文版本中筛选，cross-list 也可进入宽召回：

- 搜索：查询理解、召回、稀疏/稠密/生成式检索、排序、相关性、索引和向量检索等
- 推荐：召回、粗排、精排、序列建模、多目标建模、特征交叉、用户/物品建模、CTR/CVR/CTCVR、push推荐等
- 广告：广告召回/排序、CTR/CVR、出价、拍卖、预算分配、投放优化和 uplift。
- 大模型在搜广推中的应用：LLM、Agent、生成式搜索/推荐等，须直接涉及检索、排序、推荐或广告任务。

标题摘要阶段宁可多召回边界论文，不要在这里判断工业价值。按论文解决的任务判断，不按关键词排除：通用 RAG/QA、Agent、文档理解、Text-to-SQL 和垂直应用，只有在明显不涉及上述任务时才排除。

正文就绪后再做最终筛选。以下两个条件必须同时满足：

- **大型互联网/科技平台作者**：PDF 首页至少一位作者明确隶属于具有大规模线上产品或基础设施的成熟互联网、电商、内容或广告平台公司，例如 Google、Meta、Microsoft、Amazon、ByteDance、Alibaba、Tencent、Kuaishou、Meituan、Baidu、Netflix、Spotify、Huawei、Xiaohongshu。公司研究院可计入。仅有初创公司、咨询公司、传统金融/保险企业、政府单位、非营利机构、大学、独立研究者或模糊企业邮箱不计入；不要仅凭公司名称、融资情况或作者履历猜测。未列举但明显同等级的公司可计入，并在筛选记录中说明规模依据。
- **线上 A/B**：正文明确描述生产流量上的 control/treatment 或 A/B/online experiment，并报告线上业务指标变化。离线 AUC、CTR/CVR 指标名、公开工业数据集、simulation 和 online inference 都不算线上 A/B。
- 对两项证据分别记录 `yes`（核实）、`no`（已检查但未找到符合定义的报告）或 `unclear`（无法判断）及原文位置。只有两项均为 `yes` 才入选；任一项为 `no` 或 `unclear` 都不进入日报。可读材料不足导致的 `unclear` 需先补查或保留待核实状态，不能当作已完成筛选。

最终 `selected.json` 使用以下结构；`large_tech_company` 与 `online_ab` 必须都是 `yes`，`company`、`company_evidence` 和 `online_ab_evidence` 必须有实质内容：

```json
{
  "paper_ids": ["2608.00001v1"],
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
