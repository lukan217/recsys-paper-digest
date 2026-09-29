# 运行与状态

所有命令以当前 skill 内 `scripts/arxiv_digest.py` 为 `<脚本>`；`<工作区>` 是本次恢复的仓库根目录，不能依赖另一对话的本地路径。运行目录为 `runtime/runs/YYYYMMDD/`；日报为 `digests/YYYY-MM-DD/README.md`。

## 启动

```text
python "<脚本>" release --expect-version 3.0.1 --expect-fingerprint "<任务固定的fingerprint>"
python "<脚本>" check
python "<脚本>" --workspace "<工作区>" status
python "<脚本>" --workspace "<工作区>" prepare
```

依赖见 `scripts/requirements.txt`。PDF 提取优先系统 `pdftotext`，缺失时用 PyMuPDF 文本提取；不导入 pymupdf4llm 或额外布局服务。公式语法使用 Node 与锁定版本的 KaTeX；若运行环境没有，使用 `scripts/package.json` 和 lockfile 安装到工作区的依赖目录，设置 `DIGEST_NODE_MODULES` 指向其 node_modules；也支持 `CODEX_PRIMARY_RUNTIME_NODE_MODULES`。缺少解析器不能宣称公式通过。

`release` 核对源码与 release.json；只允许维护者在修改并验证源码后执行 `release --write`。日常运行不得重写清单以绕过版本不符。

`prepare` 要求已有 schema 3 状态。只在明确首次建立历史时使用 `init-state --new-history`；只有已发布报告可恢复时，用 `init-state --published-index <索引.json>`，索引为 `{"papers":{"完整版本ID":{"title":"...","digest":"digests/日期/README.md"}}}`，可带有从来源核实的 `last_discovery_at` 和 `coverage_gaps`。这只恢复已交付去重，历史排除与覆盖仍为 unknown。不能用旧日报推断已筛选全量候选。

## 日常处理

```text
python "<脚本>" screen --prepared "<运行目录>/prepared.json" --shortlist "<运行目录>/shortlist.json"
python "<脚本>" materialize --prepared "<运行目录>/prepared.json" --shortlist "<运行目录>/selected.json"
python "<脚本>" assemble --prepared "<运行目录>/prepared.json" --selected "<运行目录>/selected.json"
```

`shortlist.json` 为 `{"paper_ids":["完整版本ID"]}`。`screen` 下载当前版本 PDF 并提取首页、按页全文及候选 A/B 片段，输出各论文的 `screening.json` 和 source hash。先查看首页归属和实验部分；片段无匹配不能证明没有 A/B。材料质量不足则补看 PDF 页面或保留 pending。无需对明显不满足门槛者深读方法和转换整篇 HTML。

`materialize` 只对入选论文优先取官方 HTML，回退已缓存 PDF。正文版本、标题、摘要匹配后才能使用；PDF 提取结果须视觉核对后批准。重跑复用同版本原始材料，不复用旧筛选决定。复用检查不通过时重新取原文。

```text
python "<脚本>" render-pages --manifest "<manifest.json>" --pages "1,4,7"
python "<脚本>" extract-figure --manifest "<manifest.json>" --page 4 --clip "90,80,522,452" --output "<日报目录>/assets/<论文ID>-architecture.png" --caption "实际图名"
python "<脚本>" approve-visual-review --manifest "<manifest.json>" --checked-pages "1,4,7" --note "实际查看后的核对结论"
```

页码从 1 开始，逗号分隔；clip 是 PDF 的左、上、右、下坐标。查看首页、实际引用的关键公式/实验表格及裁图页；页数服从证据位置，不机械凑三页。上例页码仅为示例。批准说明覆盖实际引用的内容；不能只检查图片文件存在。`needs_manual_review` 必须先解决身份、版本或提取质量问题。

`approve-visual-review` 同时接受已验证 HTML 与等待视觉复核的 PDF 路径，页数以当前本地 PDF 为准，并记录 PDF 哈希。PDF 标题比对支持换行连字符导致的断词；其他身份不符仍须核查，不能跳过。

## 来源覆盖

RSS 按 `lastBuildDate` 公告批次接续，保留 new/cross，忽略 replace。当天晚些时候运行不因超过六小时而绕过有效批次；跨周末仅按 feed 声明跳过日连接。当前批次的全部条目先保留，再按版本去重，不用首次提交时间截掉新 cross-list。

首次默认 72 小时，之后从 `last_discovery_at` 回退 6 小时。RSS 批次接续无法确认时 API 补查；API `published` 是首次提交时间，coverage 必须为 limited，不能替代公告完整性认证。原始 RSS/API 响应保存到本次 sources。API 不可用时，最近公告页只允许保守证明空窗，不能拼造候选。

状态分别保存发现进度 `last_discovery_at`、完整覆盖进度 `last_covered_at`、已取得的完整当前 RSS 批次 `last_rss_batch` 和 `coverage_gaps`。有限覆盖可以继续发现下一批，但旧缺口一直保留，整体状态为 partial。pending 与完整候选元数据跨窗口重试。

`repair-coverage --gap-id <id> --snapshots <rss.xml...>` 只接受来自官方、已保存的完整 RSS 批次，逐日核对缺口，保存原始证据，并把新发现版本加入 pending。API 或手工拼出的 ID 列表不能清除公告缺口。缺少历史快照就保留缺口，不反复重跑同一 API 冒充补齐。修复后的状态和 `runtime/coverage-repairs/` 必须一同持久保存。

## 回放与维护

```text
python "<脚本>" --workspace "<隔离工作区>" init-state --new-history
python "<脚本>" --workspace "<隔离工作区>" replay --snapshot "<保存的prepared.json>" --run-date YYYYMMDD
python "<脚本>" --workspace "<隔离工作区>" finish --prepared "<回放prepared.json>" --selected "<selected.json>" --digest "<日报路径>" --preview
```

回放只使用保存的候选、原始摘要和同版本原文，不用当前 feed 冒充历史。它能验证相同候选上的筛选与解读，不能证明快照外召回。回放禁止正式 finish 和发布。同日已有 prepared 时恢复该快照；若需独立试验，用新隔离工作区。

源码修改后更新相应测试并运行 `python -m unittest discover -s <Skill目录>/tests -v`。用纯离线 fixture 验证状态接续、有限覆盖、发布中断和来源错误；不需要为维护测试发布真实日报。
