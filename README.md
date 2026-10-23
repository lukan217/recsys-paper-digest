# Recsys Paper Digest

搜广推与推荐系统工业论文的中文深度解读，重点关注：

- 大型互联网/科技平台作者
- 已核实的生产线上 A/B 实验
- 方法原理、系统架构与工程收益
- 原论文关键架构图

## 日报与周报

每日检查，有符合标准的新内容才出刊；零入选日只保存筛选记录。

- [2026-10-23｜日报（2 篇）](digests/2026-10-23/README.md) · [来源覆盖与筛选记录](digests/2026-10-23/SCREENING.md)
- [2026-10-22｜日报（1 篇）](digests/2026-10-22/README.md) · [来源覆盖与筛选记录](digests/2026-10-22/SCREENING.md)
- [2026-10-21｜日报（3 篇）](digests/2026-10-21/README.md) · [来源覆盖与筛选记录](digests/2026-10-21/SCREENING.md)
- [2026-10-20｜日报（3 篇）](digests/2026-10-20/README.md) · [来源覆盖与筛选记录](digests/2026-10-20/SCREENING.md)
- [2026-10-16｜日报（1 篇）](digests/2026-10-16/README.md) · [来源覆盖与筛选记录](digests/2026-10-16/SCREENING.md)
- [2026-10-15｜日报（1 篇）](digests/2026-10-15/README.md) · [来源覆盖与筛选记录](digests/2026-10-15/SCREENING.md)
- [2026-10-06｜日报（1 篇）](digests/2026-10-06/README.md) · [来源覆盖与筛选记录](digests/2026-10-06/SCREENING.md)
- [2026-10-02｜日报（1 篇）](digests/2026-10-02/README.md) · [来源覆盖与筛选记录](digests/2026-10-02/SCREENING.md)
- [2026-10-01｜日报（1 篇）](digests/2026-10-01/README.md) · [来源覆盖与筛选记录](digests/2026-10-01/SCREENING.md)
- [2026-09-30｜日报（3 篇）](digests/2026-09-30/README.md) · [来源覆盖与筛选记录](digests/2026-09-30/SCREENING.md)
- [2026-09-29｜日报（1 篇）](digests/2026-09-29/README.md) · [来源覆盖与筛选记录](digests/2026-09-29/SCREENING.md)
- [2026-09-28｜日报（5 篇）](digests/2026-09-28/README.md) · [来源覆盖与筛选记录](digests/2026-09-28/SCREENING.md)
- [2026-09-25｜日报（4 篇）](digests/2026-09-25/README.md) · [来源覆盖与筛选记录](digests/2026-09-25/SCREENING.md)
- [2026-09-23｜日报（1 篇）](digests/2026-09-23/README.md) · [来源覆盖与筛选记录](digests/2026-09-23/SCREENING.md)
- [2026-09-22｜日报（4 篇）](digests/2026-09-22/README.md) · [来源覆盖与筛选记录](digests/2026-09-22/SCREENING.md)
- [2026-09-21｜日报（2 篇）](digests/2026-09-21/README.md) · [来源覆盖与筛选记录](digests/2026-09-21/SCREENING.md)
- [2026-09-18｜日报（1 篇）](digests/2026-09-18/README.md)
- [2026-09-17｜日报（3 篇）](digests/2026-09-17/README.md)
- [2026-09-16｜日报（1 篇）](digests/2026-09-16/README.md)
- [2026-09-15｜日报（3 篇）](digests/2026-09-15/README.md)
- [2026-09-14｜日报（4 篇）](digests/2026-09-14/README.md)
- [2026-09-07—2026-09-13｜周报（4 篇）](digests/2026-09-13/README.md)
- [2026-08-31—2026-09-06｜周报](digests/2026-09-06/README.md)
- [2026-08-24—2026-08-30｜周报](digests/2026-08-30/README.md)

## Skill

生成这些报告所用的完整 Codex Skill 已保存在 [`skill/daily-arxiv-digest/`](skill/daily-arxiv-digest/SKILL.md)。

- [`SKILL.md`](skill/daily-arxiv-digest/SKILL.md)：主流程与验收要求
- [`references/`](skill/daily-arxiv-digest/references/)：运行说明、选题规则和单篇解读规范
- [`scripts/`](skill/daily-arxiv-digest/scripts/)：采集、审阅、编排与持久化；`arxiv_digest.py` 提供运行入口，`publication.py` 负责阶段保存和最终提交
- [`tests/`](skill/daily-arxiv-digest/tests/)：来源、筛选、阅读产物与发布接续的回归测试

依赖安装与具体命令见 [`references/running.md`](skill/daily-arxiv-digest/references/running.md)。

## 入选标准

论文需同时满足“大型平台作者”和“已核实生产线上 A/B”。仅有离线实验、模拟实验或未核实机构归属的工作不会进入详细解读。



