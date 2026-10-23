# 保存结果与发布

`<发布脚本>` 为 `scripts/publication.py`。从远端同一 commit 恢复状态与输入；原生 Git 和 Connector 共用计划生成及回读校验。

## 固定命令

```text
python "<发布脚本>" --workspace "<工作区>" checkpoint --batch "<batch.json>"
python "<发布脚本>" --workspace "<工作区>" checkpoint --prepared "<prepared.json>"
python "<发布脚本>" --workspace "<工作区>" publish --prepared "<prepared.json>"
```

Git 默认使用 origin/main，可用 `--remote`、`--branch` 指定目标。checkpoint 保存公告或运行输入，不推进筛选状态；prepared checkpoint 包含已有 shortlist、selected、草稿及引用的筛选文本，不上传 PDF 缓存。

首页保持 `## 日报与周报` 索引区。新增入口从已经 assemble 的日报标题取论文主题，并附日期、篇数；索引区外的介绍、复用说明和既有历史入口均保留。

`runtime/` 是当前流程的持久存储，包含去重状态、公告快照、待核实项和断点，并非可整体删除的缓存。发布目录与状态存储拆分前，应保持它可从远端恢复。

`publish` 校验本轮结果，生成新状态，再用一次最终提交保存运行记录、筛选记录和状态；有日报时一并保存正文、图片及首页索引。零入选只保存运行结果，不创建 `digests/<日期>/`，不更新首页。筛选记录始终保存在运行目录的 `SCREENING.md`。

最终提交经精确远端 tree 回读确认后才报告 `state_saved=true` 并通知用户。图像保持二进制原字节。提交失败不表示已交付；提交成功但回读中断时，恢复同一运行并重复 `publish`，识别已保存的结果，无需再次解读或另发一期日报。

状态在 prepare 后发生冲突时停止并协调，不能覆盖其他运行。早期中断由 prepared checkpoint 接续，缺失的本地原文缓存按需重建。旧 release 的未完成运行用原 release 恢复；历史已完成记录无需迁移。

## 仅有 GitHub Connector 时

读取当前分支 commit，从该精确 commit 取得完整递归 tree、`runtime/state.json` 和首页 `README.md`。tree 文件追加 `commit_sha`，保留原响应字段：

```text
python "<发布脚本>" --workspace "<工作区>" plan --phase checkpoint --batch "<batch.json>" --base-commit "<SHA>" --remote-tree "<tree.json>" --output "<plan.json>"
python "<发布脚本>" --workspace "<工作区>" plan --phase complete --prepared "<prepared.json>" --base-commit "<SHA>" --remote-tree "<tree.json>" --remote-state "<state.json>" --remote-readme "<远端README.md>" --output "<plan.json>"
```

prepared checkpoint 同样提供 `--prepared` 与精确 `--remote-state`。有日报时从完整远端 README 生成索引，保留其他日报、周报和说明。`complete` 计划已包含最终状态，不再分 artifacts/state 两次提交。

用 [Connector 执行函数](connector-publish.js) 在 code mode 传输 `plan.files`：分块读取 base64，逐 blob 比对 SHA，创建 tree/commit，以 `expected_sha` 约束分支更新，再从该 commit 读取 tree 并执行 `verify`。Windows PowerShell 配置 `shell: "powershell"`；Bash 使用默认值。不要打印或手工复制整段 base64。分支冲突时读新 HEAD 并重新生成计划，不强推。

## 通知

仅发布结果 `new_delivery=true` 时发送阅读概览和日报链接；`already_complete=true` 表示恢复已完成运行，不重复交付。正常零入选默认静默，任务必须回复时仅一句。来源获取失败、覆盖不足和需要处理的未决问题按实际范围说明，不报“今日无论文”。已知历史缺口继续保存在记录中，有变化或需要处理时再提示；相同挂起原因不每日重复通知。

