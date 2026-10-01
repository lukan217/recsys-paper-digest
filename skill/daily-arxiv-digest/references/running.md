# 运行与状态

所有命令以当前 skill 内 `scripts/arxiv_digest.py` 为 `<脚本>`；`<工作区>` 是本次恢复的仓库根目录，不能依赖另一对话的本地路径。运行目录为 `runtime/runs/YYYYMMDD/`；日报为 `digests/YYYY-MM-DD/README.md`。

## 启动

先选定已安装依赖的 Python 解释器，后续命令始终使用同一路径；不要假定系统 `python` 与环境设置时使用的解释器相同。`check` 会显示 Python、Node 和 KaTeX 搜索路径。

```text
"<Python解释器>" "<脚本>" --workspace "<工作区>" prepare
```

`prepare` 自动检查依赖、release 清单、持久状态和待接续发布；发现以前日期未完成的 publication-manifest 时，先按发布说明恢复，不抓新一批。`check` 和 `status` 仍可单独用于诊断，后者列出待接续运行。任务若固定 release，额外执行 `release --expect-version 3.1.0 --expect-fingerprint "<任务固定的fingerprint>"`；升级代码不自动修改定时任务的固定版本。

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

`materialize` 只对入选论文优先取官方 HTML，失败原因保存在 `html_attempt`，回退已缓存 PDF。筛选与 PDF 解读共用 `screening.txt`，不重复提取全文。PDF 身份以首页边缘的独立 arXiv 完整版本标识为准；请求 URL、文件名、参考文献中的 ID 和标题相似度都不能替代自身标识。标识缺失时保留人工核验/pending；明确版本冲突不能批准。标题数学排版差异不会单独阻止同版本原文。

HTML 和 PDF 路径都须完成视觉核对后才能组装。缓存和审阅绑定 PDF、正文与首页文本的哈希，任一变化或缺失都要重新 materialize、render 和核对；旧筛选决定不自动沿用。已发布运行仍按发布清单恢复审阅证据，不要求重新下载原文。

```text
python "<脚本>" render-pages --manifest "<manifest.json>" --pages "1,4,7"
python "<脚本>" extract-figure --manifest "<manifest.json>" --page 4 --clip "90,80,522,452" --output "<日报目录>/assets/<论文ID>-architecture.png" --caption "实际图名"
python "<脚本>" approve-visual-review --manifest "<manifest.json>" --checked-pages "1,4,7" --note "实际查看后的核对结论"
```

页码从 1 开始，逗号分隔；clip 是 PDF 的左、上、右、下坐标。查看首页、实际引用的关键公式/实验表格及裁图页；页数服从证据位置，不机械凑三页。上例页码仅为示例。批准说明覆盖实际引用的内容；不能只检查图片文件存在。`needs_manual_review` 必须先解决身份、版本或提取质量问题。

`approve-visual-review` 同时接受已验证 HTML 与等待视觉复核的 PDF 路径，页数以当前本地 PDF 为准，并记录原文哈希。页面必须由当前 PDF 渲染，不能沿用旧版本截图。

## 来源覆盖

RSS 按 channel/item 的 `pubDate` 公告日期接续（统一为 UTC）；`lastBuildDate` 只是生成时间，不证明新公告。只有没有遗漏公告日、且覆盖到请求日期的批次才能标记 covered；跨周末仅按 feed 声明跳过日连接。旧状态中同一公告日的 build 时间可按日期继续接续，不改写历史。当前已取批次的 new/cross 全部先保留，再按版本去重；忽略 replace，不用首次提交时间截掉新 cross-list。覆盖修复同样按公告日期核对，不能用刷新后的旧 feed 填补新日期缺口。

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
