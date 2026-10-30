# 搜广推论文速递｜2026-09-28

## 今日概览

- 抓取窗口：2026-09-24T23:04:47.814019+00:00 至 2026-09-28T05:03:38.126486+00:00
- cs.IR 候选：19
- 大厂线上 A/B 论文：5
- 待核实：0（不计为已完成筛选）

### 入选论文概览

| 论文 | 组织 | 方向 | 关键词 |
| --- | --- | --- | --- |
| [Embedding Subspace Partitioning for Dynamic Multi-Objective Retrieval](https://arxiv.org/abs/2609.30601v1) | LinkedIn | 多目标召回 | 多目标检索、嵌入子空间、双编码器、动态权重、GPU 穷举 kNN、线上 A/B |
| [KuaFu: Compressing Long User Behavior into Understanding at Billion Scale](https://arxiv.org/abs/2609.31045v1) | Tencent Inc. | 长行为序列压缩与用户画像 | 用户行为压缩、用户画像、长序列建模、双轴投影、幻觉抑制、生成式推荐 |
| [Retail Product Search: A Practical Approach at Target](https://arxiv.org/abs/2609.31498v1) | Target Corporation | 电商混合商品搜索 | 混合检索、双编码器、难负样本、精度控制、加权交织、线上 A/B |
| [Bootstrapping Conversational Recommendation Agents At Spotify: Synthetic Data Generation and Self-Improvement Loops](https://arxiv.org/abs/2609.30297v1) | Spotify | 对话式推荐与 Agent 规划优化 | 多轮对话合成、对话计划、Agent 规划、方差归因、对比式提示优化、Coding Agent |
| [T-RoPE: Time-Aware Rotary Position Embedding for Sequential Recommendation](https://arxiv.org/abs/2609.30576v1) | Shopify、Massachusetts Institute of Technology、Liquid AI | 时间感知序列生成式推荐 | T-RoPE、序列推荐、旋转位置编码、多尺度时间建模、绝对时间敏感性、线上 A/B |

## 详细解读

# Embedding Subspace Partitioning for Dynamic Multi-Objective Retrieval

## 📄 论文信息

> - 🔗 **论文链接**：[Embedding Subspace Partitioning for Dynamic Multi-Objective Retrieval](https://arxiv.org/abs/2609.30601v1)
> - 👥 **作者**：Shaobo Zhang、Alice Leung、Yunxiang Ren、Ping Liu、Yuchin Juan、Qianqi Shen、Benjamin Le、Jianqiang Shen、Chengming Jiang、Ko-Cheng Wang、Vidya Krishnamurthy、Caleb Johnson、Fedor Borisyuk、Luke Simon、Jingwei Wu、Wenjing Zhang
> - 🏢 **组织**：LinkedIn
> - 🧭 **方向**：多目标召回
> - 🔑 **关键词**：多目标检索、嵌入子空间、双编码器、动态权重、GPU 穷举 kNN、线上 A/B
> - 📝 **摘要**：现代工业推荐系统必须在相互竞争的目标之间进行优化，在语义相关性与参与度、收入等业务指标之间取得平衡。尽管双编码器凭借其效率主导了大规模检索，但它们将这些异质信号压缩进单一静态嵌入空间。这一设计带来根本性限制：模型一旦训练完成，检索器便无法在服务时适应不断变化的目标优先级，除非重新训练。此外，使用多目标损失进行联合优化通常会引发目标间干扰，从而导致次优的权衡。我们提出嵌入子空间分区（Embedding Subspace Partitioning，ESP），这是一种将嵌入分解为任务感知子空间的检索框架，并以各子空间相似度的加权和取代单一点积，其中权重可在服务时调节。对于 Transformer 双编码器，ESP 使用模型原生的序列结束 token 作为分段符，并结合分段感知的注意力掩码和位置编码重置，以保证在单次前向传播中实现子空间隔离。服务阶段通过在一个拼接索引上执行 GPU 加速的穷举 kNN 完成，从而不再需要多头方法所要求的逐目标近似最近邻（ANN）基础设施。我们在一个基于 MS MARCO 构建的开源基准上评估 ESP。单个 ESP 模型能够描绘出广泛的帕累托前沿，并在多种运行点上一致优于强大的多任务基线。在 LinkedIn 的职位匹配平台（每周用户超过 7000 万）中，ESP 支持动态重新配置检索，并显著提升了关键业务指标。

## 论文推荐理由

ESP 不是又一种多任务损失，而是把“训练后不可调”的多目标召回变成服务时旋钮，并用 LinkedIn 生产 A/B 验证的模型—检索系统协同方案。它从输出表示容量解释多目标冲突，用任务子空间保留独立容量，再在一个拼接索引上完成动态加权检索。

## 一句话总结

ESP 将单向量双编码器拆成目标专属子空间，以服务时加权点积统一检索；同一个模型无须重训即可切换业务权衡点，并在 LinkedIn 职位匹配的 7 日线上 A/B 中实现 Revenue +4.01%、Job Application +3.95%、Click Rate +0.92%（§6.3，表 6，均声明 $p<0.05$）。

## 背景痛点

第一阶段召回既要保证职位—求职者匹配和参与度，又要承担收入目标。传统 multi-task single-head 把权衡固化进一条 embedding，业务优先级改变就要重训；multi-head 虽分开表示，却往往需要每目标一套 ANN 索引，基础设施随目标数增长。生产离线结果也显示输出几何存在强干扰：偏向收入时，MTSH 的 in-batch recall 与 offline-kNN recall 相对参与度单目标基线分别下降 28.24% 和 21.19%（§6.2，表 5）。

## 核心洞察

作者认为目标冲突不只是优化器问题，而是共享输出几何的容量问题。若各目标的有效相关性子空间为 $V_i^\delta$，同时近似所有目标的共享表示至少要满足：

```math
d\geq \dim\left(\sum_i V_i^\delta\right).
```

在各目标有效秩均为 $r$、冲突度为 $\epsilon$ 的对称情形，每目标可保留的有效秩至多为 $d/[1+(k-1)\epsilon]$（§3.2，定理 3）。因此 PCGrad 只能缓解梯度冲突，不能消除同一输出向量里的表示竞争；正交分块才给每个目标一块冲突无关的输出容量。这个保证落在输出分区上，共享 encoder trunk 仍会收到多个损失的混合梯度（§4.1）。

## 关键方法

ESP 为每个目标产生 L2 归一化子向量 $e_i$，把它们拼成统一表示，并计算：

```math
S(q,d)=\sum_{i=1}^{k} w_i\langle e_i,e'_i\rangle,
\qquad
\mathcal{L}=\sum_{i=1}^{k}\alpha_i\mathcal{L}_i.
```

训练权重 $\alpha_i$ 决定学习过程，服务权重 $w_i$ 可在请求侧即时改变取舍。Transformer 版本用 EOS 分隔属性与正文，分段注意力掩码限制每个 EOS 只汇聚本段，并在段边界重置 position ID；生产 DNN 版本则在 query/document 共享 trunk 后接 $k$ 个目标投影头（§4.1–4.2）。

![ESP 将语义与实体目标隔离到不同子空间](assets/esp-subspace-separation.png)

图：论文 Figure 1。语义子空间中实体信号仍与内容混杂，实体子空间则把同实体样本聚成簇；原论文没有单独的系统架构图，因此采用这一唯一编号图展示分区效果。

LinkedIn 生产模型使用参与度、收入、匹配度三个子空间。参与度以 30 天的 1.35 亿点击、1200 万申请和 300 万收藏训练 InfoNCE；收入目标蒸馏高精度 L2 ranker 的 `pClick × bid` 软标签并使用 MSE；匹配度由在 2.5 万人工标注上微调的 LLM 生成标签并用 BCE 训练（§6.1）。服务端在一个拼接索引上运行 GPU 穷举 kNN，避免逐目标索引和结果合并，但 IVFPQ 这类依赖整体几何的分区 ANN 不能直接支持动态加权（§7）。

## 实验结论

在 1,359 个 MS MARCO 查询的开源构造集上，同一个 ESP 模型只改实体权重，就能把“语义 NDCG@10、实体 Recall@10”从 $(0.870,0.693)$ 移到 $(0.900,0.999)$；MTSH 每个点都需重训（§5.4，表 3）。实体召回匹配时，ESP 的语义 NDCG 比最佳 MTSH 高 2.5 个百分点，bootstrap $p<0.001$、95% CI 为 $[+1.6,+3.5]$ 个百分点（§5.3，表 2）。

生产离线表 5 中，在相同收入偏向下，MTSH 的 in-batch recall 下降 28.24%，ESP 仅下降 0.54%；但 ESP 的收入 MSE 仍比收入单目标基线高 4.35%，说明分区缓解而非免费消除折中（§6.2）。

## 落地收益

- **应用场景**：LinkedIn 职位匹配第一阶段召回，系统服务 7000 万以上周活用户，DNN-ESP 已部署两年（§1、§6）。
- **对照基线**：论文未披露线上 control 的模型名称，不能用离线 MTSH/JRC 代指；实验固定同一个以 $\alpha=0.99$ 训练的 ESP，只调整收入与参与度服务权重（§6.3）。
- **线上收益**：选定生产点 $w_{d1}=0.3$ 时，Revenue +4.01%、Job Application +3.95%、Click Rate +0.92%；表 6 四个点均声明 $p<0.05$。post-ramp 分析另报 no-fit rate -8.95%，但未单独披露显著性。
- **边界**：A/B 周期为 7 天；流量比例、样本量、随机化单位、置信区间、延迟和资源变化均未报告，因此不外推长期效果或成本收益。

---

# KuaFu: Compressing Long User Behavior into Understanding at Billion Scale

## 📄 论文信息

> - 🔗 **论文链接**：[KuaFu: Compressing Long User Behavior into Understanding at Billion Scale](https://arxiv.org/abs/2609.31045v1)
> - 👥 **作者**：Jiahao Hui、Lin Zhu、Yishen Hu、Jingdong Shu、Zetai Jiang、Xining Ran、Ben Tan、Yeshou Cai、Gong Chen、Haijie Gu、Jie Jiang
> - 🏢 **组织**：Tencent Inc.
> - 🧭 **方向**：长行为序列压缩与用户画像
> - 🔑 **关键词**：用户行为压缩、用户画像、长序列建模、双轴投影、幻觉抑制、生成式推荐
> - 📝 **摘要**：对话式智能体、生成式推荐器和个性化广告系统都建立在同一种能力之上：从原始行为日志中理解每一位用户。当前主流的工业实践是任务特定的：针对每一个用户画像任务，先从完整行为历史中抽取与任务相关的子序列，再在其上训练专用的理解模型。然而，在生产环境中，这条务实路线会遇到两个瓶颈。第一，即使经过筛选，单一任务的序列仍然极长：内容兴趣总结平均需要读取每位用户数百个行为 item，在长尾处则超过一千个；一旦序列化成提示文本，这已经相当于数万个 token。第二，用户画像必须定期刷新。我们每周为十亿用户重新计算画像，总体约需 10 万 QPM；在 GPU 预算固定的情况下，这为每张 GPU 必须维持的吞吐量设定了一个刚性下限。因此，压缩是不可避免的。然而，截断或粗粒度压缩可能在不易察觉的情况下扭曲最终画像，并引入四类幻觉——捏造、遗漏、日期错配和逻辑破坏；由于缺乏直接评估压缩表示本身的方法，这些问题只会以分散的下游业务指标下降表现出来。我们提出 KuaFu，一个以单个行为 item 为最小单元的统一行为压缩层。一个双轴投影器把每个 item 压缩为 2–4 个、宽度为 128–256 的 token——在 token 轴上约压缩 10 倍、在宽度轴上约压缩 20 倍，将每个 item 的缓存从 10 KB 降至 0.5 KB——并结合面向保真度的四阶段训练和分层中间评估协议。在四个生产用户画像任务上，该压缩模型在全部五项核心指标上达到或超过未压缩的单任务生产模型，将单 GPU 吞吐量提高 37%–350%，并节省 190 张 GPU。在公开基准上，KuaFu 在相同压缩率下几乎全面优于已有压缩器，在域外 MRQA 上最高提升 17.7 个 EM 点；在 RecBench 上，4B 模型超过其 8B 对应模型 1.90 分。KuaFu 已在腾讯广告与推荐平台全面运行十个月，使整体 GMV 提升 1.37%。

## 论文推荐理由

KuaFu 的价值不只是压缩比，而是把 item 级可复用缓存、双轴压缩、保真训练和十亿用户画像链路连成一套完整工业方案，并提供按访客随机分流、持续十个月 holdout 的线上证据。

## 一句话总结

KuaFu 将每个行为 item 独立压成少量低维 memory token，经四阶段保真训练生成多类用户画像；它在维持生产画像质量的同时节省 190 张 GPU，并使整套画像升级相对 holdout 的 GMV 提升 1.37%（95% CI $[0.71\%,2.03\%]$，§4.8）。

## 背景痛点

腾讯广告与推荐平台原先按画像任务分别筛选行为子序列、训练专用模型。内容兴趣任务平均读取约 400 个、长尾约 1200 个 item；序列化后达到数万 token。平台又需每周刷新十亿用户画像，总吞吐需求约 100K QPM，直接把历史交给 LLM 无法满足固定 GPU 预算（§1.1–1.2，表 2）。

简单截断会引入捏造、遗漏、日期错配和逻辑破坏。现有流程只能等 CTR、GMV 等末端指标下降再排查，一次 A/B 需一周，根因定位可能要一个月。论文因此同时解决可服务体量、跨用户/任务缓存复用，以及进入业务实验前的中间表示保真评估。

## 核心洞察

第一，压缩单元应是 item 而非整段历史。只要 $z_i=f(x_i)$，同一商品或内容便可跨用户与任务复用，新行为到达时只计算新增 item；缓存随 item 库而不是“用户数 × 任务数”增长（§3.1）。

第二，压缩必须同时发生在 token 数和宽度上。只减少 token 仍留下约 10 KB/item 的 2560 维缓存；压到 2 个 128 维向量后约为 0.5 KB/item（§1.2，表 7）。

第三，压缩质量不能只靠最终推荐指标反推。训练从文本重建推进到压缩问答、压缩器与 decoder 联训，再以四类幻觉惩罚做 RL；课程学习、权重继承、pooled residual 与渐进宽度压缩共同保证保真度，不能把最终收益归给单个模块。

## 关键方法

给定按时间排序的行为序列 $X=(x_1,\ldots,x_n)$ 和任务指令 $q$，KuaFu 在每个 item 后追加 $m$ 个 memory token，取末层状态：

```math
h_i=\mathrm{Enc}_E\left(x_i\oplus[\mathrm{MEM}]_{1:m}\right)\in\mathbb{R}^{m\times d}.
```

双轴 projector 先降宽度，再以 $C\in\mathbb{R}^{k\times m}$ 融合 token，并通过升维与 pooled residual 接入 decoder：

```math
z_i=\mathrm{Up}\left(C\cdot\mathrm{Down}(h_i)\right)+\mathrm{Pool}(h_i).
```

典型配置把 8 个 memory token 合并成 2 个，宽度由 2560 降到 128。论文公式对 $z_i$ 最终维度与图中缓存标注略有歧义；结合图 1，更合理的实现解释是缓存低维结果，注入 decoder 前再升维。

![KuaFu 的 item 级压缩、缓存与多任务画像架构](assets/kuafu-production-architecture.png)

图：论文 Figure 1。商品、内容和广告上下文逐 item 压缩，与动作、强度和任务指令按时间拼接，再由 LLM decoder 输出兴趣与用户属性。

四阶段训练依次为：原文重建预训练；压缩输入问答后训练；compressor、projector、decoder 联训；冻结压缩侧、只更新 decoder 的幻觉感知 DAPO。最终奖励为：

```math
r(y)=b(\mathrm{comp}(y))-\sum_{c=1}^{4}w_c\,\mathbb{1}[y\text{ 命中错误 }c].
```

部署时 item 侧每日压缩新增内容并写入 embedding bank；user 侧每周把十亿用户两年历史替换成缓存表示，生成四类画像并写入在线 feature store。主推荐模型不变，只读取新的画像特征（§4.9，图 5）。

## 实验结论

生产画像离线结果显示，KuaFu 相对未压缩单任务模型的内容兴趣 F1 为 86.5 对 85.9、电商兴趣 F1 为 96.1 对 95.7、行业准确率 82.1 对 81.0、职业准确率 87.6 对 86.7、人生阶段 exact match 78.0 对 76.0（表 2）；这些结果未给置信区间或显著性。

MRQA 上，5 倍域外压缩的 EM 为 50.0，相对 SAC 的 32.3 高 17.7 点；但 51 倍域内 ROUGE-1 F1 为 45.9，略低于 SAC 的 46.37（表 6）。幻觉感知 RL 将捏造率从 33.5% 降到 4.5%、完全正确率从 56.0% 提到 90.0%，代价是 missed detection 从 1.0% 升到 2.5%、missing answer 从 3.0% 升到 5.0%；评测由更强 LLM judge 完成，未报告人工一致性（图 4）。

## 落地收益

- **应用场景**：腾讯广告与推荐平台的上游用户画像链路，为十亿用户生成内容兴趣、电商兴趣、职业/行业和人生阶段特征。
- **对照基线**：control 使用 1 年行为、每月刷新；treatment 使用 KuaFu 的 2 年行为、每周刷新。主推荐模型、训练样本、其他特征和画像资源保持一致。
- **线上收益**：按 unique visitor 随机分流，四周逐级放量后保留 5% holdout 继续观察十个月；整体 GMV +1.37%，95% CI $[0.71\%,2.03\%]$（§4.8）。
- **效率收益**：单 GPU QPM 提升 37%–350%，合计节省 190 张 GPU（§4.9）；硬件型号和测量方差未披露。
- **归因边界**：treatment 同时改变画像方法、历史窗口和刷新频率，因此 1.37% 应归因于整套画像升级，不能解读为压缩器单独的因果收益。

---

# Retail Product Search: A Practical Approach at Target

## 📄 论文信息

> - 🔗 **论文链接**：[Retail Product Search: A Practical Approach at Target](https://arxiv.org/abs/2609.31498v1)
> - 👥 **作者**：Darshan Sonagara、Qujiaheng Zhang、Ankit Singh、Alex Li
> - 🏢 **组织**：Target Corporation
> - 🧭 **方向**：电商混合商品搜索
> - 🔑 **关键词**：混合检索、双编码器、难负样本、精度控制、加权交织、线上 A/B
> - 📝 **摘要**：搜索是电子商务中最重要的功能之一，直接推动顾客参与和业务增长。一个优秀的商品搜索系统必须同时展示相关且具有吸引力的结果。然而，零售搜索面临独特的挑战。用户意图可能从精确匹配一直延伸到开放式探索。搜索系统还必须在保持较低响应时间的同时，平衡相关性、营收和利润等多个目标。传统的基于关键词的方法在处理自然语言或语义查询时往往表现不足。向量搜索有助于缓解这些问题，但它也可能遗漏关键意图信号，或返回精度较低的结果。本文介绍 Target 混合搜索系统的设计，该系统结合了词法搜索与向量搜索。我们描述了数据处理、嵌入训练、最终结果集的精度控制、多通道结果融合——其中比较了多种融合策略并采用加权交织——以及为生产部署保持低延迟而进行的性能优化。我们的方法提升了离线评估指标；在线 A/B 测试表明，相较于仅使用词法搜索，点击率提高了 0.97%，订单转化率提高了 0.98%，访客人均订单金额提高了 1.10%，同时零结果搜索大约减半。该系统现已大规模部署，每天服务数百万顾客。

## 论文推荐理由

这篇文章完整公开了大型零售搜索团队如何把 dense retrieval 从“离线语义更强”推进到可控、可融合、低延迟且能带来转化收益的生产系统：行为标签、难负样本、属性控精、双路融合和服务优化都在同一条证据链中。

## 一句话总结

Target 将行为标签微调的双编码器、属性级精度控制和加权交织接入既有 Solr 通道，在 4 周生产 A/B 中相对 lexical-only baseline 提升 CTR 0.97%、订单转化 0.98%、访客人均订单金额 1.10%，并将零结果搜索约减半（§9.5–9.6，表 5）。

## 背景痛点

零售查询既可能是强约束精确需求，也可能是开放探索。词法检索对品牌、型号和原词匹配精确，却会漏掉同义表达、自然语言、拼写错误及长尾意图；向量检索补足语义召回，却可能忽略品牌、尺码、性别和品类等关键属性，返回“语义相近但商品不对”的候选（§1、§6）。

论文聚焦多阶段搜索中的召回，不直接替换 Solr，而是在严格时延预算下给每次查询新增向量通道，再让后续 ranking 消费两个互补候选集。真正困难因此包括标签去噪、向量控精、异构列表融合与低延迟服务，而不仅是训练 embedding。

## 核心洞察

第一，领域适配比盲目放大模型更重要：人标基准上 e5-large-v2 的 NDCG 只比 e5-small-v2 高 0.0068，但未经领域微调的 pretrained 模型上线后五项指标全部显著负向（§5.1.1、§9.5）。

第二，lexical 与 dense 的价值来自互补。两通道结果重叠较少，依赖共同候选加分的 RRF 不适合；保留各自内部排序、按权重分配曝光位的 interleaving 更稳（§7、§9.5）。

第三，扩召回后必须独立控精。NER 与查询分类器把显式和隐式属性重新施加到向量候选，使 P@1 从 0.890 提到 0.929、P@10 从 0.836 提到 0.885（§9.4，表 4）。

## 关键方法

在线时，search orchestration 同时调用 Solr 与 embedding service；后者把查询编码为 384 维向量，在 AlloyDB/ScaNN 商品索引上做 ANN。商品向量由独立索引链路离线或近实时生成。向量候选先经过 precision control，最后与词法结果在 ranking 层加权交织。

![Target 混合商品搜索的离线索引、双路召回与排序架构](assets/target-hybrid-search-architecture.png)

图：论文 Figure 1。左侧为商品向量索引，中间为 Solr 与 AlloyDB 并行召回和向量精度控制，右侧进入排序服务。

训练数据来自匿名 web/mobile 日志，共约 2000 万 query-product 对，并按类目及 head/torso/tail 频率分层采样。正样本行为分数为：

```math
S=\alpha\cdot\mathrm{Conversion}+\beta\cdot\mathrm{ATC}+\gamma\cdot\mathrm{CTR},
```

其中 $\alpha+\beta+\gamma=1$ 且 $\alpha>\beta>\gamma>0$；只有跨周稳定超过阈值的 pair 才保留。负样本包含批内负例、多次曝光但三类行为全为零的曝光难负例，以及频繁进入 top-$K$ 却不属于正例的相似难负例（§4.1）。

模型是共享权重的 e5-small-v2 双编码器；商品侧拼接 title、brand、item type、category 与 highlights，并用字段 marker 和动态字段遮蔽增强稳健性。先随机负例预训练，再以难负例精调。召回后，NER 强制 gender、size、brand 等显式属性，query classifier 补入 item type/category 等隐式属性，并对敏感类目分层放行（§5–6）。

## 实验结论

数据从 700 万扩到 2000 万后，NDCG@5 从 0.8200 升至 0.8661，MRR 从 0.9473 升至 0.9760；加入难负例后达到 NDCG@1 0.8613、NDCG@5 0.8794、MRR 0.9822（§9.2，表 2）。部署版的字段标记、highlights 和动态字段遮蔽使 NDCG@1/NDCG@5/MRR 达到 0.8622/0.8803/0.9819（§9.3，表 3）。表 2 与表 3 是不同消融，不宜跨表直接比较。

完整精度控制在 P@1/P@3/P@5/P@8/P@10 上为 0.929/0.920/0.904/0.890/0.885，均优于无过滤和只用 NER（§9.4，表 4）。离线评估是在每查询约 200 个固定候选上做排序，未提供完整目录 Recall@K；线上结果才是系统级验证。

## 落地收益

- **应用场景**：Target web/mobile 商品搜索，每日服务数百万次查询。
- **对照基线**：既有 lexical-only 搜索；treatment 增加微调向量通道、precision control，并以 weighted interleaving 融合。
- **线上收益**：4 周 live-traffic A/B 中，部署版 CTR +0.97%、ATC/Visitor +0.89%、Order Conversion +0.98%、Demand/Visitor +1.10%、Relevancy +0.21%，表 5 声明全部 $p<0.05$；零结果率另降约 50%（§9.5–9.6）。
- **系统约束**：e5-small-v2 在 CPU 上满足生产 p99 低于 50 ms，p75/p95 约 25–30 ms（§8.1）；论文未报告端到端延迟增量和资源成本。
- **证据边界**：流量比例、随机化单位、样本量、绝对指标和置信区间均未披露；所有 lift 是相对百分比，不是百分点。

---

# Bootstrapping Conversational Recommendation Agents At Spotify: Synthetic Data Generation and Self-Improvement Loops

## 📄 论文信息

> - 🔗 **论文链接**：[Bootstrapping Conversational Recommendation Agents At Spotify: Synthetic Data Generation and Self-Improvement Loops](https://arxiv.org/abs/2609.30297v1)
> - 👥 **作者**：Enrico Palumbo、Alexandre Tamborrino、Victor Ode、Ben Lacker、Adri\`a Casas Escoda、Jeremy Hopple、Marcus Better、James Leoni、Hugo Galv\~ao、Hugues Bouchard、Mounia Lalmas、Jos\'e Luis Redondo Garc\'ia、Abenezer Abebe、Ann Clifton、Anton Blomberg、Henrik Lindstr\"om、Dani Doro、Christine Doig Cardet
> - 🏢 **组织**：Spotify
> - 🧭 **方向**：对话式推荐与 Agent 规划优化
> - 🔑 **关键词**：多轮对话合成、对话计划、Agent 规划、方差归因、对比式提示优化、Coding Agent
> - 📝 **摘要**：对话式推荐智能体正成为内容发现的一种新范式，使用户能够通过自然语言表达复杂意图（例如，‘推荐一些我没听过的意大利独立音乐人’）。构建这类智能体的一项核心挑战是优化智能体规划——即决定如何选择工具、安排工具顺序并调用工具——尤其是在尚无真实用户交互可用的冷启动环境中。我们提出了一条多轮合成数据生成流水线和一个自改进循环来应对这一挑战。合成数据流水线将单轮提示转换为逼真的多轮对话，从而能够在上线前进行系统化评测。自改进循环把基于方差的对比式优化与通过编程智能体进行的迭代式改进结合起来，自动识别并修复规划和工具使用错误。在一个经过高度人工优化的提示词基础上，我们的方法将质量进一步提升了 8%。该系统已经生产化，并显著加快了 Spotify 对话式推荐智能体上线过程中的迭代周期。线上 A/B 测试证明了其有效性：与此前仅支持会话细化的体验相比，用户收听量增加 14%，周活跃用户数增加 5%，跳过率降低 5%。这项工作为加速工业界对话式推荐智能体的开发提供了一个实用框架。

## 论文推荐理由

这篇论文给出了缺少真实多轮流量时启动对话推荐 Agent 的完整工程闭环：先把单轮请求转成可复用、可归因的多轮测试，再让 Coding Agent 根据执行方差选择性修改提示词和工具定义，最后以约 1500 万用户的生产 A/B 验证新体验。

## 一句话总结

Spotify 用“对话计划—真实 Agent 闭环实现—实例级 Judge”合成多轮评测集，再依据多次采样的成功/失败方差，把不稳定规划交给对比优化、能力缺口交给 Coding Agent 修复，使离线 `pass@1` 相对提高 8%，并支撑多轮聊天体验上线（§3.1–4.3）。

## 背景痛点

单轮搜索或 session refinement 无法充分测试“继续缩小范围”“保持早先约束”“第二个指谁”“从音乐推荐切换意图”等跨轮行为。上线前又没有规模足够大、覆盖足够广的真实多轮流量，因此团队既难建系统化回归集，也难判断失败究竟来自规划、工具、下游服务还是 Judge（§1、§3.1）。

传统人工看失败轨迹、改 prompt、重跑评测的方式，在 LLM 规划具有随机性时信噪比很低。同一请求有时成功、有时失败，若根据单次失败改 prompt，容易把工具超时或 Judge 波动误当成规划问题。

## 核心洞察

第一，把“对话应测试什么”与“Agent 实际如何执行”分开。抽象 dialog plan 固定目标能力和轮次结构，UserLLM 再依据真实 Agent 返回的文本和结构化结果做最小改写，既可版本化测试意图，又不会虚构不存在的播放列表 URI 或工具结果（§3.1.3–3.1.4）。

第二，失败方差本身是诊断信号。多次采样中若至少一次成功，能力已在模型分布内，问题是提高成功计划概率；若所有采样都失败，则需要补充缺失规则或工具知识。论文据此把 reliability failure 与 capability gap 分流（§3.2）。

第三，只有能追溯到工具选择、参数或高层动作的方差才触发改写；工具失败、工具非确定性和 Judge 不一致只记录。这一约束避免自动优化器对所有红灯一律改 prompt。

## 关键方法

合成流水线输入目标能力、单轮 seed 和目标轮数。能力 taxonomy 包含内容细化、指令保持、指代消解、意图切换和分离输入五类，每类绑定实例级 rubric 和少量示例；seed 来自 Spotify 既有单轮流量及用于补齐稀缺意图的合成请求（§3.1，表 1）。

![Spotify 多轮合成对话生成与逐实例评测流程](assets/spotify-synthetic-dialog-pipeline.png)

图：论文 Figure 2。DialogPlanLLM 先生成抽象计划，UserLLM 根据推荐 Agent 的真实回复推进多轮对话，最后由带实例级 rubric 的 Judge 只评价目标轮。

如果 Agent 回复偏离原计划，UserLLM 会最小改写下一句，以继续测试目标能力。训练/验证/测试划分从单轮 seed 继承，避免同源泄漏。需要强调，论文没有用这些合成数据微调对话模型权重；它们用于评测和驱动提示词、few-shot、工具描述与路由规则优化。

自改进环对每个 query 在温度 0.7–1.0 下采样多个计划，分成成功集 $D^+$ 与失败集 $D^-$. mixed 情况先做根因归因：工具选择、参数或动作进入对比优化；全失败进入 Agentic refinement；工具或 Judge 噪声只记录。Coding Agent 对提示资产有写权限，每个随机 mini-batch 为 8，修改后以温度 0 回归，成功才提交分支，最终还需 PR、人工审核和全量测试（§3.2）。

## 实验结论

5 名标注者评审 100 段对话，目标能力确实被测试、对话真实性、改写适配合理性、Judge 与人工一致性的总体通过率分别为 98.0%、93.0%、94.1%、97.0%（§4.1，图 4）。相对最佳的 Intent Shift，Anaphora Resolution、Separate Input、Content Refinement、Instruction Retention 的 `pass@1` 分别低 9.2、13.6、18.2、28.8 个百分点（图 5）。

以两轮为参照，三至七轮的 `pass@1` 变化依次为 -1.1、-0.4、-3.2、-5.7、-11.9 个百分点，五轮以后明显退化（图 6）。在约 1000 个样本上，自改进环相对已经高度人工优化的 prompt 使完整测试集 `pass@1` 相对提高 8%，配对符号检验 $p=0.01$（§4.2）；论文未给绝对分数或各子模块的定量消融。

## 落地收益

- **应用场景**：Spotify 生产对话推荐 Agent，支持跨音乐 session 与信息查询意图的多轮聊天。
- **对照基线**：此前只支持 session refinement 的体验；treatment 是支持多轮、聊天式音乐与信息意图的完整新体验。
- **线上收益**：两周 A/B 覆盖多个市场、多类设备和约 1500 万用户；user listening +14%、weekly active users +5%、skip rate -5%（§4.3）。实验后产品正式上线。
- **归因边界**：treatment 同时扩大产品能力范围，线上收益验证的是完整体验，不能单独归因于合成数据或自改进环；后两者的直接证据是上线前质量和 `pass@1` 改善。
- **未披露项**：分流比例、随机化单位、市场异质性、置信区间、显著性、延迟和计算成本。

---

# T-RoPE: Time-Aware Rotary Position Embedding for Sequential Recommendation

## 📄 论文信息

> - 🔗 **论文链接**：[T-RoPE: Time-Aware Rotary Position Embedding for Sequential Recommendation](https://arxiv.org/abs/2609.30576v1)
> - 👥 **作者**：Yang Liu、Noel Loo、Ali Khanafer、Shuying Sun、Akshay Soni、Zhong Wu、Linjun Yang
> - 🏢 **组织**：Shopify、Massachusetts Institute of Technology、Liquid AI
> - 🧭 **方向**：时间感知序列生成式推荐
> - 🔑 **关键词**：T-RoPE、序列推荐、旋转位置编码、多尺度时间建模、绝对时间敏感性、线上 A/B
> - 📝 **摘要**：大规模推荐系统日益采用大型语言模型背后的序列生成式范式，将 Transformer 以及为文本设计的各种选择——包括旋转位置嵌入（RoPE）——引入推荐。在语言模型中，RoPE 编码 token 索引以进行相对位置推理；但在推荐中，交互索引只记录事件顺序，并不包含经过了多长时间、跨尺度的行为周期或日历相位等信息。我们重新审视这一选择，并提出 T-RoPE，一种面向序列生成式推荐的时间感知 RoPE：它以基于时间戳的角度、可学习的时间系数、多尺度频率库、移位查询对齐和非平稳 key 旋转取代仅依赖索引的旋转。我们证明，标准 RoPE 即使应用于时间戳仍然具有时间平移不变性，无法区分不同的季节性上下文；而 T-RoPE 在保留 RoPE 接口的同时打破了这种不变性。在五个公开基准上，T-RoPE 在每个数据集的每项指标上都取得最佳结果：在稀疏的 PixelRec 数据上，HR@10 相对最强基线提升 78%–130%；在 Amazon Books 上，各项指标提升 8%–12%。在一个包含超过 60 亿次交互的工业级电商数据集上，它相对 HSTU + Time RAB 骨干在所有指标上提升 13%–82%；消融实验表明，最大收益来自多尺度频率（NDCG@50 提升 56%）和非平稳 key（提升 4%）。Shop app 中的线上 A/B 测试显示，转化率提升 0.33%，订单数提升 0.63%。我们还给出了前向和反向算法，其额外成本随序列长度和 head 维度线性增长，使时间感知 RoPE 能够切实用于大规模生成式推荐器。

## 论文推荐理由

T-RoPE 把普通 RoPE 丢掉的真实时间间隔、多尺度周期和日历相位统一放回 Q/K 旋转，并给出 60 亿交互工业数据消融与 Shop app 生产 A/B。它尤其适合已经采用生成式序列推荐、又不想改变 attention 主接口的团队。

## 一句话总结

T-RoPE 以绝对时间戳、多尺度频率、预测时刻对齐和非平稳 key 改造旋转角度，在保留 RoPE 接口的情况下增强时间建模；Shop app 线上 A/B 中 CVR +0.33%（$p=0.037$），订单数 +0.63%（$p=0.094$，仅方向性）。

## 背景痛点

生成式序列推荐把用户历史建模为事件序列并预测下一 item，但语言模型的索引 RoPE 会把相邻位置视为等间隔：昨天和半年前的事件，只要序列偏移相同，就得到同样的位置关系。它既缺少分钟、周、月、季节等多尺度周期，也无法区分“同样相隔七天、但处在不同日历季节”的上下文（§1–2）。

TiSASRec 和 HSTU 的 Time RAB 能表达离散相对时间差，却缺少连续多尺度日历相位；简单把时间戳写入标准 RoPE 仍主要依赖 query/key 的相对相位。论文目标是直接改变 Q/K 几何，同时保留 attention 接口。

## 核心洞察

推荐中的“位置”应是事件发生时间，而不只是序号。将索引 $m$ 换成秒级时间戳 $t_m$ 后，相位可反映真实间隔。但若 query 和 key 仍共享标准旋转几何，attention 只依赖时间差；所有时间戳共同平移一个常数时得分不变，模型仍无法识别季节相位（§4，定理 1）。

T-RoPE 让 key 采用反向旋转，使相位依赖 query 预测时刻与历史 key 时刻之和。只要某个维度满足 $\alpha_d^q+\alpha_d^k\neq 0$，共同时间平移就会改变 attention，从而获得绝对时间敏感性（§4，定理 2）。这是表示能力结论，不保证必然学到所有季节规律；若所有维度退化为 $\alpha_d^q=-\alpha_d^k$，仍会恢复平移不变性。

## 关键方法

输入为按时间排序的事件 $\{(i_m,t_m)\}_{m=1}^{L}$，输出下一 item 分布。T-RoPE 不改变 value 或主干网络，而在每个 head 的二维旋转平面中：直接使用未中心化、未归一化的 Unix 时间戳；为每层每个平面学习独立的 $\alpha_d^q,\alpha_d^k$；将基础尺度 $\beta_d$ 在 $10^2$–$10^8$ 秒间几何铺设。

![T-RoPE 从索引位置到时间戳旋转与查询对齐的几何直觉](assets/t-rope-geometric-intuition.png)

图：论文 Figure 1。索引 RoPE 隐藏真实间隔；时间戳 RoPE 让突发行为聚簇、休眠间隔拉开；shifted query 把查询放在待预测事件时刻。

训练时位置 $m$ 的 query 使用下一事件时间 $t_{m+1}$，key 仍用历史时刻 $t_n$；推理时最终 query 使用当前 session 时间 $t_{\mathrm{now}}$。query 采用 $R(\phi_m^q)$，key 采用 $R(-\phi_n^k)$，最终相位依赖：

```math
-\frac{\alpha_d^q t_{m+1}+\alpha_d^k t_n}{\beta_d}.
```

公开实验使用 SampledSoftmaxLoss、128 个负样本和 0.05 温度（附录 D）；工业和线上损失未单独披露。实现中时间角度以 FP32 计算再转回模型 dtype，每层只增加 query/key 两组系数，额外计算随序列长度和 head 维度线性增长。完整模型仍保留 Time RAB，因为余弦相位本身不保证时间越远权重单调下降（§5.2）。

## 实验结论

HSTU + T-RoPE 在五个公开数据集的 HR@10、HR@50、NDCG@10、NDCG@50、MRR 上全部最优。Amazon Books 相对逐行第二名提升 8.3%–11.1%。摘要所称 PixelRec 的 78%–130% 是相对 TO-RoPE，并非相对表 2 每行最强 baseline；相对 HSTU + Time RAB 的 HR@10 提升为 2.8%、7.1%、25.5%（§5.1，表 2）。

Shop 离线数据含约 1.5 亿用户、480 万 items、超过 60 亿交互。完整 T-RoPE 相对 HSTU + Time RAB，使 Recall@50 从 25.68 到 31.41（+22.3%）、NDCG@50 从 13.81 到 22.94（+66.1%）、MRR 从 12.70 到 23.14（+82.2%）（§5.2，表 3）。多尺度频率、shifted query、non-stationary key 对 NDCG@50 的增量约为 +55.6%、+7.0%、+4.2%；移除 Time RAB 会令 MRR 下降 27.0%。

## 落地收益

- **应用场景**：Shop app 的生产推荐器，以时间感知 Q/K 旋转改造现有序列生成式模型。
- **对照基线**：除不含 T-RoPE 外完全相同的 production control；不能进一步写成表 3 的某一离线行。
- **线上收益**：CVR +0.33%，$p=0.037$，按 5% 阈值显著；Shop orders +0.63%，$p=0.094$，在 5% 阈值下不显著，只能称正向趋势（§5.3，表 4）。
- **证据边界**：实验周期、流量比例、随机单位、样本量、置信区间和线上资源变化均未报告，因此不能把两项都描述为已确认显著收益。
- **工程代价**：接口侵入小，但需要可靠的事件时间戳、推理时当前 session 时间和 FP32 角度计算；生产成本与延迟变化尚未披露。
