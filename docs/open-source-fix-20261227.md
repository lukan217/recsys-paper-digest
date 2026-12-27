# 开源前修复与验收

2026-12-27 · 私库修复分支 `fix/open-source-preflight` · 基线 `origin/main 3555089` · 代码提交 `8950db1` · Skill 3.6.0

**原仓库继续私有。** 读者版已在工作树旁的 `../public-export` 建成独立本地 Git 仓库，只有一个无父提交 `a48501d94f5d2aa603fb50324cd327f55bebc3e9`。未配置远端，未创建 GitHub 仓库，未改可见性、设置、主分支或定时任务。旧库 PR #1 的历史身份风险仍然存在，不能把修复分支或原库直接转为公开。

## 发布边界

| 保存在何处 | 保留内容 | 用途 |
| --- | --- | --- |
| 私有工作目录 | PDF、逐页文本、首页、含绝对路径及邮箱的提取缓存 | 入选和排除前核验原文，核对页码与哈希 |
| 私有运行仓库 | `runtime/state.json`、批次、判定、引用位置和哈希、审阅记录、重试队列、内部成刊 | 接续日更、避免重复交付、保留原始运行收据 |
| 独立读者库 | 62 期共 193 篇解读、首页、Skill 和测试、MIT 许可证、CI 和 Git 基础文件 | 读者查看解读和对应版本原文，可复用生成工具 |

### P0-2 日更不上传论文提取文本

- `skill/daily-arxiv-digest/scripts/` 下的 `publication.py` 和 `edition.py` 取消收集原始文本和判定引用的本地文件。`state_store.py` 使用同一套路径规则约束 checkpoint 和完整清单，显式传参也不能加入论文缓存。判定、草稿、筛选页和审阅说明出现邮箱时拒绝提交，保留原始输入供修正。`retention.py` 按已保留的来源和清单保护文件，无需恢复论文原文。
- 12/25 的 19 篇共 38 份文本已从分支树移出，私有本地副本在 `../preflight-checks-20261227/private-20261225/`，原库历史仍有原始版本。原清单 42 项中有 22 项直接引用这些文本，已移除，另 16 份只随 checkpoint 保存。现有清单 20 项，哈希从 `f8eaf6bc` 更新为 `d19f2746`。`run.json` 同步更新，累计状态仅有该轮及 3 篇交付的 4 处清单哈希变化。
- 11/17 筛选页去掉署名邮箱。11/17、18、23 的运行目录早已滚动归档，原完成记录继续指向原始发布清单。9/16 的索引也保留最初迁移时的来源哈希。四处读者文件修订均在 `runtime/migrations/2026-12-27-private-evidence.json` 记录前后 Git blob，未伪造或重跑旧轮。
- 调度若跟随私库 main，合入后才加载 3.6.0。若固定版本，需由维护者另行更新约束。日常的 capture、status、prepare、checkpoint 和 publish 命令不变。若在另一台机器从未完成的 checkpoint 接续，按保存的 shortlist 重新 screen，核对来源哈希，有差异就重新审阅。已完成轮丢失回执可直接验证，无需原文缓存。读者版更新须单独导出，不会随私库日更自动上线。

### P0-1 独立导出

`scripts/export_public.py` 从同一个本地 HEAD 读取已交付版本和允许导出的文件。去掉整段摘要译文 186 处，用原文 PDF 链接替代剩余 193 张论文图片。9/6 周报的 7 篇原本就没有独立摘要卡。未导出任何运行目录、内部报告、筛选页、PDF、裁图或历史引用。授权选择按保守边界处理，MIT 仅适用于本项目自有代码及使用说明，不覆盖第三方论文图文。

## P1 修复

1. **断点和缺源提醒。** 保存当天公告后运行 `status`。从 `unfinished_runs` 找待续轮次，用 `previous_workday_missing` 检查上个北京时间工作日，用 `source_warning` 看缺失批次、空源或缺失的 RSS 文件。提醒本身不写状态，不做节假日推断，需要对照公告核实。
2. **历史筛选页。** 用原提交的输入和现有状态投影规则重新生成 11/18、11/23 的说明。前者累计 6 篇待核实，其中自动 1、人工 5，后者累计 6 篇全人工。两期都标明连续失败 4 次后转人工，未重新发布。
3. **阅读入口。** 9/16 的损坏 PNG 改为 [PCap 原文第 3 页图 1](https://arxiv.org/pdf/2609.16452v1#page=3)，下载该版本 PDF 核对过图号。首页补入 3 期早期周报。9/24 旧空页不进入读者版。
4. **许可和忽略规则。** 新增 `LICENSE` 和 README 复用说明，`.gitignore` 排除实验、本地论文缓存、临时计划和回读文件。保留必要的 `review-evidence.json`，读者版额外忽略整个 `runtime/`。
5. **CI。** 同 PR 新提交取消上一轮，每个作业限 10 分钟，checkout 禁用凭据留存，维持 `contents: read`。三个 Action 的 v7 标签都和历史成功运行 `51841830719` 的下载日志核对一致，已固定到完整提交 SHA。

## 验收

| 实测 | 结果 |
| --- | --- |
| Windows，Python 3.11.14，Node 22.20.0，KaTeX 0.16.22 | 私库工作树 162/162 通过，读者仓库全新本地克隆 162/162 通过，双方 release 指纹同为 `4c2da22ab860d11b3959c2d6a72fc36f366a59dcffccba959543dead563ad9a6` |
| 修复前后 | 原代码跑 5 个针对性用例，出现 11 个失败子断言和 1 个缺少提醒函数的错误。修复后 5/5 通过。首次全量测试发现 Windows 夹具缺 LF 规则，复测确认 20 个文件都是换行差异。补齐和项目相同的属性后重跑通过 |
| 私库状态 | 已筛选 1,720，已交付 193，完成 64 轮，待人工 9，自动 0，缺口 10。把四处新清单哈希替回旧值后，与基线完整 JSON 相等。清单 20/20 文件及 4 处读者文件更正的前后哈希均相符 |
| 恢复与重试 | 用修复提交树离线回读 12/25 的 23 个计划文件，得到 `already_complete=true`、`new_delivery=false`，无原文也能恢复 3 份审阅记录。隔离目录模拟 12/28 新增 1 条合成候选和临时失败，计划保留全部 9 条人工记录及 10 个缺口，另有 1 条自动重试。未提交该计划，未修改日更状态 |
| 状态提醒 | 用 12/25 快照模拟 12/28 缺批次会提示 RSS 缺失，模拟 12/29 同时提示 12/28 未完成。注入合成批次后正确识别已准备但未完成的 12/28 轮次 |
| 读者文件 | 私库首页与成刊 308 个本地链接目标存在，193 张剩余 PNG 全量解码成功。导出 103 个文件，读者首页和正文 78 个本地链接目标存在，原文版本号与 193 条交付记录相符。12 项忽略规则正反例均通过 |
| 历史和隐私 | 读者库只有本地 main，1 个根提交、73 个 tree 和 103 个 blob，共 177 个对象，均可达。无远端、无 alternates。与 PR #1 的 107 个历史提交、私库提交及 2,669 个历史论文提取对象均无交集。旧头 `a0863c5` 查询失败。全对象扫描未命中旧邮箱、实名或私有提交指针，地址样式只命中测试中的 `example.invalid`，提交身份为 GitHub noreply |

在私库根目录复核。下列命令假定 Python 已安装 `scripts/requirements.txt` 所列依赖，Node 使用锁定的 KaTeX。实测在独立依赖目录设置了 `DIGEST_NODE_MODULES`。

```powershell
$skill = 'skill/daily-arxiv-digest'
python -B "$skill/scripts/arxiv_digest.py" release
python -B "$skill/scripts/arxiv_digest.py" status
python -B -m unittest discover -s "$skill/tests" -v
git diff --check 3555089..HEAD
git -C ../public-export fsck --full --strict
git -C ../public-export rev-list --all --parents
git -C ../public-export cat-file --batch-all-objects --batch-check | Measure-Object
git -C ../public-export remote
git -C ../public-export cat-file -e 'a0863c5^{commit}'
```

最后一条应返回非零。测试使用本地裸仓库验证 Git 提交与回读，也验证了 Connector 计划。没有向真实日更端发送计划、重跑积压论文或触发外部 fork PR。托管 Linux、Windows 作业的运行状态以 GitHub Actions 为准。

## 仍需 Owner 决定

- **公开发布。** 确认读者版范围及 MIT 许可后，为它新建独立空仓库。先核对 `../public-export` 的单根和 noreply 身份，给这个目录单独绑定新远端，只推该库 main。核实服务端取不到原私库旧 SHA，检查 PR 审批设置，再决定何时改为公开。不要 fork、镜像或复制原库的 `.git`。后续在私库根目录执行 `python skill/daily-arxiv-digest/scripts/export_public.py ../next-reader`，使用不存在的目标目录，复核差异后仅同步读者文件。当前没有创建或推送读者远端。
- **私库合入。** 先看修复分支的两平台检查，再决定合入时间。若日更已推进，先对照最新运行和迁移记录，避免旧状态覆盖新数据。本次没有开 PR，也没有动定时任务。
- **人工队列与缺口。** 先核验 `2611.08228v1`、`2611.10681v1` 的 PDF 身份。另 7 篇精确版本连续 404，等对应版本可取后再明确 enqueue。10 条历史缺口含重叠区间，只有拿到相应官方 RSS 快照才做修复，API 补查和节假日说明均不能替代原始文件。
