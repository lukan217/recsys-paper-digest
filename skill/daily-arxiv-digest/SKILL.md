---
name: daily-arxiv-digest
description: 从 arXiv cs.IR 公告中筛选大型科技平台作者且已核实生产线上 A/B 的搜索、广告、推荐论文，生成中文日报；支持定时运行、断点接续和历史快照回放。
---

# 每日搜广推论文解读

1. 按 [运行说明](references/running.md) 校验 release、依赖和持久状态。定时任务必须从指定持久源恢复 `runtime/state.json`，不得从对话记忆或临时目录猜测进度。缺失、损坏或版本不符时明确报告。
2. 执行 `prepare`：优先读取官方 cs.IR RSS，保留公告快照并按完整版本 ID 去重。按 [选题规则](references/selection-policy.md) 用标题摘要宽召回，执行 `screen` 提取机构及实验材料；先核硬门槛，确定不满足一项即可停止。读取失败保留 pending。
3. 将全部候选的结论写入 `selected.json`，仅对入选项执行 `materialize` 和深入解读。按 [解读指南](references/paper-review-guide.md) 保存忠实摘要翻译和正文，核对关键数字、公式与原图；区分作者证据与解读者推断。
4. 执行 `assemble`，检查读者能否理解方法增量与证据边界。章节标题是默认骨架，不是质量代理；程序校验不能代替事实核对。多篇可按宿主容量分批并行，统一复核。
5. 试跑和历史回放使用 `finish --preview`。正式发布按 [发布与接续](references/publishing.md) 核对远端字节后，以 receipt 执行 `finish`，再保存并回读持久状态。分别报告发布、候选处理、公告覆盖三种状态；覆盖缺口不得随成功发布消失。空结果也按本次输入完成流程。
