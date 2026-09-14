---
name: daily-arxiv-digest
description: 从 arXiv cs.IR 新论文中筛选大型互联网或科技平台作者且具有已核实生产线上 A/B 的搜索、广告、推荐工作，生成面向算法工程师的中文日报。适用于每日运行或补跑。
---

# 每日搜广推论文解读

1. 按 [运行说明](references/running.md) 检查环境并执行 `prepare`。日常增量默认读取官方 cs.IR RSS；RSS 不可用、无法覆盖请求窗口或请求跨度超过 30 小时时才查询 API。API 也失败时，官方最近提交页只能保守证明空窗口，不能生成候选。流程按完整版本 ID 与历史状态去重。
2. 按 [选题规则](references/selection-policy.md) 用标题和摘要做宽召回，把相关及边界论文的完整版本 ID 写入本次运行目录的 `shortlist.json`，再执行 `materialize` 获取官方 HTML 或 PDF 正文与证据材料。
3. 逐篇核对 PDF 首页、作者机构和实验正文。只有大型互联网或科技平台归属与真实生产线上 A/B 都核实为 `yes` 的论文才写入 `selected.json`；在 `selection-notes.md` 记录保留、排除和待核实项及证据位置。读取失败不能代替排除结论。
4. 对每篇入选论文先只读取精确标题和 arXiv 原始摘要，独立翻译摘要并写入 `reviews/<完整版本ID>.json`；随后阅读正文，按 [单篇解读指南](references/paper-review-guide.md) 写 `reviews/<完整版本ID>.md` 并从当前版本 PDF 裁取关键图。元数据与正文分开维护，信息卡由程序组装。
5. 多篇论文一篇一个工作单元，按宿主容量分批并行；不支持时串行。主智能体负责逐项对照原摘要、复核方法与实验数字、检查图片清晰度，并执行 `assemble`。程序会分别校验论文元数据、正文结构、Markdown 数学公式和图片引用。
6. 检查生成的日报后执行 `finish`。只有 `run.json` 为 `success` 才算完成；结构校验不能替代事实核对。空窗口也写入新的空列表并完成汇总，不复用旧选择文件。
