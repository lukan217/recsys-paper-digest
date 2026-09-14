# 运行说明

从仓库根目录运行以下命令；`<工作区>` 使用仓库根目录绝对路径，`<运行目录>` 使用 `prepare` 返回的 `prepared.json` 所在目录。独立迁移 Skill 时，用其 `scripts/arxiv_digest.py` 绝对路径替换命令中的脚本路径。路径包含空格时保留引号。

```text
python .agents/skills/daily-arxiv-digest/scripts/arxiv_digest.py --workspace "<工作区>" check
python .agents/skills/daily-arxiv-digest/scripts/arxiv_digest.py --workspace "<工作区>" prepare
python .agents/skills/daily-arxiv-digest/scripts/arxiv_digest.py materialize --prepared "<运行目录>/prepared.json" --shortlist "<运行目录>/shortlist.json"
python .agents/skills/daily-arxiv-digest/scripts/arxiv_digest.py extract-figure --manifest "<manifest.json>" --page 4 --clip "90,80,522,452" --output "<日报目录>/assets/<日期>/<论文ID>-architecture.png" --caption "实际图名"
python .agents/skills/daily-arxiv-digest/scripts/arxiv_digest.py assemble --prepared "<运行目录>/prepared.json" --selected "<运行目录>/selected.json"
python .agents/skills/daily-arxiv-digest/scripts/arxiv_digest.py --workspace "<工作区>" finish --prepared "<运行目录>/prepared.json" --selected "<运行目录>/selected.json" --digest "<assemble 返回的日报路径>"
```

`check` 只检查依赖，不检查报告。优先使用已满足依赖的项目 Python 环境（本仓库为 `.venv/Scripts/python.exe`）；缺少依赖时参考 `scripts/requirements.txt`。`extract-figure` 的页码从 1 开始，`--clip` 是 PDF 页面坐标中的 `左,上,右,下`；应先渲染并查看整页，再确定裁剪范围。命令会把图片来源写入论文 manifest。

每篇入选论文需要两个同名输入：`reviews/<完整版本ID>.json` 保存机构、细分方向、关键词和原摘要翻译，`reviews/<完整版本ID>.md` 只保存八节正文。`assemble` 从 `prepared.json` 取得精确标题、版本链接和作者，渲染统一信息卡，再分别校验元数据、正文结构、数学公式和图片。`finish` 还会核对日报是否对应当前输入和入选顺序，再推进状态水位。

`prepare` 优先读取 `https://rss.arxiv.org/rss/cs.IR`。RSS 提供当前公告批次的版本 ID、标题、作者、摘要、分类和公告类型；日常流程保留 `new` 与 `cross`，忽略修订。请求跨度不超过 30 小时、Feed 构建时间覆盖窗口时直接使用 RSS；空 Feed 仅在窗口全部属于 Feed 声明的跳过日期时直接确认为空，否则转入 API。

首次默认回看 72 小时；之后从上次成功窗口末尾回退 6 小时。首次运行、历史补跑、`--primary-only` 或 RSS 无法完整覆盖窗口时使用 API。API 分页请求至少间隔 3 秒，并按完整版本 ID 去重。RSS 的 `published` 表示公告时间；API 的 `published` 表示首次提交时间，因此报告中的窗口含义以 `prepared.json` 记录的数据源为准。当前没有任意历史日期参数，指定日期补跑需要先扩展窗口接口，不能用当前窗口冒充历史日期。当天多次 `prepare` 共用日期目录，会覆盖 `prepared.json`；已有运行待继续时复用该 prepared，明确要求重新抓取时才重新 prepare，并重新生成其余产物。

历史公告批次与 `published` 自然日并不等价，特别是 cross-list 论文。重跑公告批次时应先取得该公告页的完整论文 ID，再通过 API 的 `id_list` 获取元数据，或使用由同一 API 保存且覆盖该批次的原始快照。历史批次执行 `finish` 只登记筛选与日报，不会把已有成功水位倒退。

重跑同一完整版本时，`materialize` 会复用运行目录中版本一致且正文、首页证据均完整的材料；材料缺失、版本不一致或状态不可用时重新获取。复用材料不等于复用筛选决定或单篇解读，后两者仍按当前规则重新核对。

API 端点都失败时，脚本只在官方最近提交页能够证明最新批次严格早于窗口起始日期时回退为空批次。最近提交页不含完整摘要和精确提交时间，不能用来拼造候选；无法证明为空时保持失败，待数据源恢复后重试。

## PDF 视觉复核

PDF 回退的 `awaiting_visual_review` 不可直接汇总。先渲染首页、关键方法页和核心实验页（至少 3 页，短论文全部页面）；`--pages` 只接受逗号分隔的页码，不使用范围写法。页码按实际论文选择，以下仅为示例：

```text
python .agents/skills/daily-arxiv-digest/scripts/arxiv_digest.py render-pages --manifest "<manifest.json>" --pages "1,4,7"
python .agents/skills/daily-arxiv-digest/scripts/arxiv_digest.py approve-visual-review --manifest "<manifest.json>" --checked-pages "1,4,7" --note "实际查看图片后填写核对结论，涵盖方法、公式和关键实验表格"
```

必须实际查看渲染图片后才记录通过，不能只检查文件存在。`needs_manual_review` 不能直接批准：先解决版本、正文完整性或转换质量问题。HTML 正文通过自动校验时可直接阅读，但企业归属仍需核对 PDF 首页；发现公式或表格异常时也应渲染对应页核对。

## 维护校验

修改脚本后，从仓库根目录运行 `python -m unittest discover -s tests -v`。结构、筛选规则或 CLI 改动需同步更新本 Skill 及相应测试；无需为了验证 Skill 修改而抓取一次实时日报或推进实际运行状态。
