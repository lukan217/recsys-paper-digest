# 发布与断点接续

仓库和分支由任务指定。每次从远端同一 commit 恢复 `runtime/state.json`，检查 `runtime/runs/` 中尚未在 state.completed_runs 完成的 publication-manifest；按日期先接续这些运行，再开始当天 prepare，即使中断发生在前一天。恢复待接续运行的清单及其全部引用文件；当天已有 prepared 时也恢复使用。新环境不能依赖旧绝对路径。状态缺失或 JSON 损坏必须报告，日常任务不能自行 init-state。旧运行与当前状态冲突时报告并协调，不能绕过检查开始新运行。

## 发布协议

1. `finish --preview` 验证当前输入与日报；人工检查事实、图表和完整摘要。更新仓库首页索引。
2. 执行 `publication-manifest --prepared ... --selected ... --digest ...`。它列出 README、图片、SCREENING、prepared、selected、state-before、原始来源快照、解读输入与排除依据的仓库相对路径、字节数和 Git blob SHA。先发布这些文件及 publication-manifest.json，不提前更新正式 state。
3. 优先原生 Git 传输二进制；只有 Connector 时，内存内传递 base64，不经可能截断的 shell 输出中转。可无损或保真压缩，但压缩后必须重新解码和目视检查，再生成清单。每次 create_blob 后比对本地 blob SHA；不一致立即停止。
4. 从刚发布的**精确 commit**读取递归 tree（不能只读 main 的可变 HEAD），保存完整响应并追加 `commit_sha` 为此次读取的 commit。执行 `verify-publication --manifest <清单> --remote-tree <tree.json> --commit <SHA> --output <receipt.json>`。脚本核对远端路径、大小、SHA 和本地文件未变，不能手写 verified receipt。
5. 执行 `finish --receipt <receipt.json>`。它要求输入状态仍与 prepare 一致，更新本地 `runtime/state.json` 和 `run.json`。发布状态为 verified；候选未核实或公告有缺口时整体仍为 partial。
6. 将 state、run 和 receipt 保存回远端，再回读精确 commit 核对字节数与 SHA。这一步确认后才能报告持久接续完成。任务输出分别写明发布、筛选、覆盖和状态保存结果。

两次提交之间中断时，下一次先找该日期的 publication-manifest，读取其产物并重新核验；从保存的 prepared/selected 和 review-evidence.json，执行 `restore-review-evidence --prepared ... --selected ...` 恢复本地校验输入后继续 finish，不重新抓取当日候选或重复生成文章。若 finish 已完成，相同清单会幂等返回既有 run；不同输入不能覆盖同一 run。

保持分支更新为 fast-forward，不使用 force。若准备后远端 state 被其他运行修改，重新读取并协调，不能把旧状态覆盖回去。原生 Git 推送被拒绝或 Connector 更新失败时，保留已有产物和原状态，报告具体未完成阶段。

已发布运行的 `review-evidence.json` 保存原文检查结果、已核查页和图片来源，使用仓库相对路径。恢复命令先核对该证据文件与 publication-manifest 的 SHA，再重建本地 manifest；不需要重新解读或重裁既有图片。所有发布字节仍须重新匹配清单，不能以恢复为由修改旧 receipt。
