# 运行说明

`<Skill目录>` 使用当前 Skill 的绝对路径，`<Skill脚本>` 为其中的 `scripts/arxiv_digest.py`；`<工作区>` 使用保存运行数据的仓库根目录绝对路径；`<运行目录>` 使用 `prepare` 返回的 `prepared.json` 所在目录。路径包含空格时保留引号。

```text
python "<Skill脚本>" --workspace "<工作区>" check
python "<Skill脚本>" --workspace "<工作区>" prepare
python "<Skill脚本>" materialize --prepared "<运行目录>/prepared.json" --shortlist "<运行目录>/shortlist.json"
python "<Skill脚本>" extract-figure --manifest "<manifest.json>" --page 4 --clip "90,80,522,452" --output "<日报目录>/assets/<日期>/<论文ID>-architecture.png" --caption "实际图名"
python "<Skill脚本>" assemble --prepared "<运行目录>/prepared.json" --selected "<运行目录>/selected.json"
python "<Skill脚本>" --workspace "<工作区>" finish --prepared "<运行目录>/prepared.json" --selected "<运行目录>/selected.json" --digest "<assemble 返回的日报路径>"
```

`check` 只检查依赖，不检查报告。优先使用已满足依赖的项目 Python 环境；缺少依赖时参考 `scripts/requirements.txt`。`extract-figure` 的页码从 1 开始，`--clip` 是 PDF 页面坐标中的 `左,上,右,下`；应先渲染并查看整页，再确定裁剪范围。命令会把图片来源写入论文 manifest。

每篇入选论文需要两个同名输入：`reviews/<完整版本ID>.json` 保存机构、细分方向、关键词和原摘要翻译，`reviews/<完整版本ID>.md` 只保存七节正文。`assemble` 从 `prepared.json` 取得精确标题、版本链接和作者，在日报开头生成含标题链接、组织、方向和关键词的概览表，并渲染统一信息卡，再分别校验元数据、正文结构、数学公式和图片。`finish` 还会核对日报是否对应当前输入和入选顺序，再推进状态水位。

`prepare` 优先读取 `https://rss.arxiv.org/rss/cs.IR`。RSS 提供当前公告批次的版本 ID、标题、作者、摘要、分类和公告类型；日常流程保留 `new` 与 `cross`，忽略修订。Feed 构建时间须在执行前 6 小时内，且窗口至多覆盖当前单批次（24 小时）或已保存的 `last_rss_batch` 与新批次连续；跨周末仅按 Feed 明确声明的跳过日桥接。有 6 小时重叠造成的 30 小时多几分钟不再直接跳过 RSS。旧批次、未知缺口或空 Feed 不自动证明无新论文，转入 API。只有已知批次且整个窗口均为声明跳过日才可确认空批次。

首次默认回看 72 小时；之后从上次成功窗口末尾回退 6 小时。首次运行、历史补跑、`--primary-only` 或 RSS 无法完整覆盖窗口时使用 API。API 分页请求至少间隔 3 秒，并按完整版本 ID 去重。RSS 的 `published` 表示公告时间；API 的 `published` 表示首次提交时间，因此报告中的窗口含义以 `prepared.json` 记录的数据源为准。当前没有任意历史日期参数，指定日期补跑需要先扩展窗口接口，不能用当前窗口冒充历史日期。当天已存在 `prepared.json` 时拒绝覆盖；继续使用既有快照，重新抓取使用新的隔离工作区。历史回跑使用保存的同日候选和相同版本原文，不拿当前 Feed 冒充历史公告。

历史公告批次与 `published` 自然日并不等价，特别是 cross-list 论文。重跑公告批次时应先取得该公告页的完整论文 ID，再通过 API 的 `id_list` 获取元数据，或使用由同一 API 保存且覆盖该批次的原始快照。历史批次执行 `finish` 只登记筛选与日报，不会把已有成功水位倒退。

重跑同一完整版本时，`materialize` 会复用运行目录中版本一致且正文、首页证据均完整的材料；材料缺失、版本不一致或状态不可用时重新获取。复用材料不等于复用筛选决定或单篇解读，后两者仍按当前规则重新核对。

API 端点都失败时，脚本只在官方最近提交页能够证明最新批次严格早于窗口起始日期时回退为空批次。最近提交页不含完整摘要和精确提交时间，不能用来拼造候选；无法证明为空时保持失败，待数据源恢复后重试。

## PDF 视觉复核

PDF 回退的 `awaiting_visual_review` 不可直接汇总。先渲染首页、关键方法页和核心实验页（至少 3 页，短论文全部页面）；`--pages` 只接受逗号分隔的页码，不使用范围写法。页码按实际论文选择，以下仅为示例：

```text
python "<Skill脚本>" render-pages --manifest "<manifest.json>" --pages "1,4,7"
python "<Skill脚本>" approve-visual-review --manifest "<manifest.json>" --checked-pages "1,4,7" --note "实际查看图片后填写核对结论，涵盖方法、公式和关键实验表格"
```

必须实际查看渲染图片后才记录通过，不能只检查文件存在。`needs_manual_review` 不能直接批准：先解决版本、正文完整性或转换质量问题。HTML 正文通过自动校验时可直接阅读，但企业归属仍需核对 PDF 首页；发现公式或表格异常时也应渲染对应页核对。

## 维护校验

修改脚本后运行 `python -m unittest discover -s "<Skill目录>/tests" -v`。结构、筛选规则或 CLI 改动需同步更新本 Skill 及相应测试；无需为了验证 Skill 修改而抓取一次实时日报或推进实际运行状态。

## 状态、试跑与版本

任务宿主负责在启动前恢复持久化状态，成功后保存状态；无状态时明确报告首次运行，不从旧文章猜测已筛选列表。启动记录实际 skill 来源及 commit，脚本记录自身 SHA-256；本地安装版与 GitHub 副本不一致时不默默混用。

`finish` 要求全部候选都有 decisions；pending 不写入 screened_versions，而随原元数据进入 pending_versions 并在下次 prepare 合并重试。已知候选可完成交付但存在 pending 时 run 状态为 partial。API 兜底在 coverage 中标记 submission_window/limited，不能声称完整公告覆盖；这轮尚未实现历史 cross-list 公告补齐。历史快照回放也只能证明保存候选上的行为。

候选修改与历史对照使用独立工作区，执行 `finish --preview` 写 preview-run.json：只验证、不写 state.json、不声称已发布。GitHub 上传及远端哈希检查仍由任务 prompt 管理；未获批准不推送、不更新定时任务，不把本地校验等同发布成功。

图片必须真实可解码；assemble/finish 会按最终日报目录解析图片相对路径，并核对实际文件与 manifest 一致。搬移历史材料时，应在隔离副本中同步调整 manifest 的本地路径，不能改原始证据。完整快照、候选改动和验证报告一起保存，便于人工批准后再发布。
