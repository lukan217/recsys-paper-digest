---
name: daily-arxiv-digest
description: 从 arXiv cs.IR 公告中筛选大型科技平台作者且已核实生产线上 A/B 的搜索、广告、推荐论文，生成中文日报；支持定时运行、断点接续和历史快照回放。
---

# 每日搜广推论文解读

1. 按 [运行说明](references/running.md) 校验固定 release，从任务指定仓库恢复状态。先 `capture` 并 `checkpoint` 保存当天公告，再用 `status` 找出未完成运行，按日期接续。没有未完成运行才执行离线 `prepare` 并保存快照。
2. 按 [选题规则](references/selection-policy.md) 用标题摘要宽召回，执行 `screen` 核验作者机构与生产 A/B，完成 `selected.json`。用 `screening-audit` 给出的最多 3 篇摘要排除样本复核边界，读取失败保留 pending。保存本阶段 checkpoint。
3. 只对入选项 `materialize`，按 [解读指南](references/paper-review-guide.md) 写阅读概览、完整摘要翻译与方法解读，核对数字、公式和原图。多篇可分批并行，统一事实复核。
4. `assemble` 后检查读者能否理解方法增量与证据边界。试跑和历史回放用 `finish --preview`；正式交付使用 [发布命令](references/publishing.md)，自动更新索引、核验产物并保存状态。报告本轮发布、筛选、公告覆盖及历史缺口；空结果也完成本轮流程。

历史 API 补查使用独立 `backfill`；纠正误排或回收试跑发现使用 `enqueue`。它们向下一轮提供候选，不修改已发布结论，也不能证明公告缺口已补齐。
