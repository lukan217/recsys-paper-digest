# 发布与断点接续

`<发布脚本>` 为本 skill 的 `scripts/publication.py`。每次从远端同一 commit 恢复状态与输入；写入只包含当前阶段的明确文件，分支使用 fast-forward。原生 Git 与 Connector 共用计划生成和核验代码。

## 固定命令

```text
python "<发布脚本>" --workspace "<工作区>" checkpoint --batch "<batch.json>"
python "<发布脚本>" --workspace "<工作区>" checkpoint --prepared "<prepared.json>"
python "<发布脚本>" --workspace "<工作区>" publish --prepared "<prepared.json>"
```

Git 默认使用 origin/main，可用 `--remote`、`--branch` 指定任务目标。checkpoint 保存公告或运行输入，不推进筛选状态。prepared checkpoint 同时保存已有 shortlist、selected、草稿和引用的筛选文本；不上传 PDF 缓存。可在完成筛选、写稿等阶段重复执行。

`publish` 自动完成：验证日报与输入、更新首页索引 → 发布产物和 publication-manifest → 从精确远端 commit 核验字节 → 生成 receipt 并 finish → 发布 state/run/receipt → 回读确认。只有最后一步完成才报告 `state_saved=true`。图像保持二进制原字节，不经过可能截断的文本输出。

产物提交后中断，恢复清单及其引用文件，再运行同一 `publish`；它从 review-evidence 恢复已完成审阅，不重新解读或裁图。finish 后、状态提交前中断，同一命令继续状态提交。早于发布的中断由 prepared checkpoint 恢复已有决定与草稿；缺失的本地原文缓存按需重建。

状态在 prepare 后发生冲突时停止发布并协调，不能覆盖其他运行。已开始 publication-manifest 的运行直接使用 publish，不再 checkpoint。不同 release 的运行用其原始 release 接续，不能混合校验标准。

## 仅有 GitHub Connector 时

先读取当前分支 commit，再从该精确 commit 取得完整递归 tree、`runtime/state.json` 和首页 `README.md`。tree 文件追加 `commit_sha`，其余字段保留原响应。生成计划：

```text
python "<发布脚本>" --workspace "<工作区>" plan --phase checkpoint --batch "<batch.json>" --base-commit "<SHA>" --remote-tree "<tree.json>" --output "<plan.json>"
python "<发布脚本>" --workspace "<工作区>" plan --phase artifacts --prepared "<prepared.json>" --base-commit "<SHA>" --remote-tree "<tree.json>" --remote-state "<state.json>" --remote-readme "<远端README.md>" --output "<plan.json>"
```

新产物的索引从该 commit 的完整 README 生成，保留既有日报、周报和说明；不依赖临时工作区是否已有首页。

prepared checkpoint 同样提供 `--prepared` 与精确 `--remote-state`。`plan.files` 已包含路径、大小、Git blob SHA 和 base64 字节。使用 [Connector 执行函数](connector-publish.js) 在 code mode 传输：分块读取计划，逐 blob 比对 SHA，创建 tree/commit、fast-forward 更新分支，从新 commit 读取 tree，最后调用 `verify`。不要在对话中打印或手工复制整段 base64。

artifacts 核验会自动生成 receipt 并执行 finish。随后以刚核验的 commit/tree 和该 commit 的远端 state 生成 `--phase state` 计划，用同一函数传输并确认。若产物已在远端，artifacts 计划自动恢复审阅；若本地 state 已完成该运行，直接进入 state 阶段。冲突后读取新 HEAD 重新生成计划，不强推或修改旧 receipt。

最终分别报告发布结果、待核实数、本轮公告覆盖、历史缺口和状态是否持久保存。历史缺口单独列出，不将一次正常新日报标成故障；也不能因新日报成功抹去缺口。
