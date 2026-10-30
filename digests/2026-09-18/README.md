# 搜广推论文速递｜2026-09-18

## 今日概览

- 抓取窗口：2026-09-16T23:04:10.359989+00:00 至 2026-09-18T05:06:32.918749+00:00
- cs.IR 候选：13
- 大厂线上 A/B 论文：1

### 入选论文概览

| 论文 | 组织 | 方向 | 关键词 |
| --- | --- | --- | --- |
| [Reasoning Quality Matters: Combating Reasoning Collapse in LLM-based Embedding Learning](https://arxiv.org/abs/2609.20563v1) | 淘宝（阿里巴巴）、武汉大学、上海交通大学 | 电商搜索向量召回 | LLM Embedding、推理增强检索、参考模型引导、双奖励强化学习、GRPO |

## 详细解读

# Reasoning Quality Matters: Combating Reasoning Collapse in LLM-based Embedding Learning

## 📄 论文信息

> - 🔗 **论文链接**：[Reasoning Quality Matters: Combating Reasoning Collapse in LLM-based Embedding Learning](https://arxiv.org/abs/2609.20563v1)
> - 👥 **作者**：Zihan Gong、Xiaohan Ye、Jiangchao Yao、Jinsong Lan、Xiaoyong Zhu、Xu Chen
> - 🏢 **组织**：淘宝（阿里巴巴）、武汉大学、上海交通大学
> - 🧭 **方向**：电商搜索向量召回
> - 🔑 **关键词**：LLM Embedding、推理增强检索、参考模型引导、双奖励强化学习、GRPO
> - 📝 **摘要**：大型语言模型（LLM）近来展现出为检索生成上下文丰富的文本嵌入的强大潜力。大多数现有方法要么将嵌入学习视为被动的特征提取，要么通过遵循指令来利用 LLM 的推理能力，以更好地优化嵌入。然而，针对嵌入目标的专门化可能会抑制有用推理的生成，或产生与检索无关的文本。我们将这两种退化形式称为推理坍塌。为解决这一问题，我们提出 CoFree（Collapse-Free Reasoning Embedding，无坍塌推理嵌入），这是一个两阶段框架，在保持推理质量的同时，逐步将 LLM 推理整合进查询和文档的嵌入优化。第一阶段，CoFree 采用参考引导的监督微调，以恢复推理能力，并保留基础嵌入模型的表征能力。第二阶段，我们引入双重奖励——面向嵌入的奖励和面向推理的奖励——以确保强化学习中的细粒度相关性推理朝向嵌入目标。这种端点耦合的优化将嵌入学习从静态对齐转变为由高质量推理引导的检索搜索过程。大量实验验证了 CoFree 的有效性：在 MTEB 和 BRIGHT 的 22 个数据集上，CoFree-4B 相比 Qwen3-Embedding-4B 的 nDCG@10 平均绝对提升 2.8 个点。真实检索系统中的线上实验进一步显示出一致的增益。代码、RTED 数据集和模型检查点将公开发布。

## 论文推荐理由

CoFree 的价值不只在于给 embedding 模型接上“推理链”，而在于把推理能否保留、推理是否真正帮助区分正负文档、最终向量是否仍然可靠这三个问题拆开监督，并给出已在电商搜索召回上线的完整答案。

## 一句话总结

针对 LLM embedding 专门化后不会生成有效推理或只会生成流畅却无助检索的文字这一“推理坍塌”，CoFree 先用参考模型引导的 SFT 恢复生成能力并守住原向量空间，再以 embedding margin 与 relevance margin 双奖励做 GRPO，最终在 22 个离线数据集上超过 Qwen3-Embedding-4B，并在电商搜索新增召回通道中取得订单和 GMV 增长。

## 背景痛点

LLM-based embedding 希望在压缩成单个向量之前，先显式分析查询或文档的意图、概念与关系。但生成和向量化的优化方向天然有张力：语言建模鼓励模型展开 token 级文本，向量检索则要求把语义压缩到一个判别性表示。当模型长期只按 embedding 目标训练时，作者观察到两类失败。第一类是 generation collapse，模型生成重复、退化或近乎不可读的文本；第二类是 semantic collapse，文本表面流畅，却没有增加与相关文档的可分辨信息。

已有 reasoning embedding 往往把生成文本拼回输入，再靠最终检索目标间接优化。问题是，只看最终向量好不好，无法判断推理文本本身是否命中检索相关性；只用语言级 RL，又可能让向量空间漂移。CoFree 因此把训练拆成“先恢复、再增强”两步，分别处理生成能力丢失和检索语义无效，并持续用冻结参考模型约束表示空间。

## 核心洞察

论文的关键判断是：推理质量不能由最终 embedding 指标单独代理。一个向量可能偶然把正样本排在负样本之前，但生成文本仍是模板化噪声；反过来，一段读起来合理的解释也可能同时提高正、负文档得分，不能真正扩大相关性间隔。因此作者为终点和路径提供两套信号：embedding-oriented reward 检查最终向量的正负相似度 margin，reasoning-oriented reward 让独立 relevance model 检查加入推理后的正负相关性 margin。

另一个容易忽略的洞察是“恢复能力”本身会破坏已有 embedding 能力。CoFree 不从通用生成模型重新训练，而是从成熟 embedding backbone 出发，用冻结副本作为锚点。SFT 阶段的参考引导损失、RL 阶段的 embedding MSE，分别约束两个阶段不要为了会说、会探索而丢掉原先可用的向量几何结构。论文用受控消融支持了这些设计；将其解释为任意模型都必然适用则超出了现有证据。

## 关键方法

下图从左上到左下展示两阶段训练，再在右侧展开 reasoning reward 的正负文档打分方式；读图重点是冻结参考模型在两个阶段都充当向量锚点，而双奖励只在第二阶段驱动策略生成更有检索价值的推理。

![CoFree 通过参考引导 SFT 与双奖励强化学习逐步恢复并增强推理型向量召回](assets/2609.20563v1-architecture.png)

第一阶段是 Reasoning Restoration Learning。输入是指令与查询/文档文本，模型生成对应 reasoning text，并取结束 token 的最后一层隐状态作为 embedding。训练同时包含语言建模损失、带难负例和 batch 内负例的对比损失，以及参考引导损失。整体目标为：

```math
\mathcal{L}_{\mathrm{SFT}} = \mathcal{L}_{\mathrm{LM}} + \mu \mathcal{L}_{\mathrm{CL}} + \gamma \mathcal{L}_{\mathrm{RG}}
```

$\mathcal{L}_{\mathrm{LM}}$ 让模型重新学会生成教师构造的推理文本，$\mathcal{L}_{\mathrm{CL}}$ 让正文档在 reasoning-conditioned embedding 中靠近查询、负文档与其他查询远离。$\mathcal{L}_{\mathrm{RG}}$ 则把“原文加推理”后的向量拉回冻结 backbone 对原始文本产生的向量，避免恢复生成时灾难性遗忘原先的表示能力。

SFT 的监督数据来自 RTED。作者从约 700 万原始实例中过滤得到约 360 万条训练实例，每条包含一个查询、一个正文档和两个难负例。Qwen3-Reranker 先过滤弱正例、挖掘并清洗难负例，Qwen3-235B-A22B 再分别为查询与文档生成语义扩展文本；最后用固定 Qwen3-Embedding-4B 检查加入推理后的正例相似度不能跌到原值的 90% 以下。这一步不是 CoFree 模型本身的训练目标，却决定了 SFT 学到的是“尽量不伤检索”的推理，而不是任意长解释。

第二阶段是 Reasoning Augmentation RL。对每个三元组 $(q,d^{+},d^{-})$，当前策略为查询采样一组 reasoning candidates，并为正负文档生成推理。embedding reward 直接取向量余弦相似度的正负差：

```math
\mathcal{R}_{\mathrm{emb}}(q,r_q^i) = \phi^i(q,d^{+}) - \phi^i(q,d^{-})
```

reasoning reward 则把“原文 + 推理”送入 Qwen3-Reranker-4B，取正负相关性分数差：

```math
\mathcal{R}_{\mathrm{reason}}(q,r_q^i) = s(q \oplus r_q^i,d^{+} \oplus r_{d^{+}}) - s(q \oplus r_q^i,d^{-} \oplus r_{d^{-}})
```

使用 margin 而非单个正例得分很重要：一段泛化套话若让正负文档同时涨分，奖励不会增加，从机制上抑制 reward hacking。GRPO 在同组采样轨迹之间估计相对优势，无需额外 value network；同时引入 embedding-space MSE，将策略向量约束到 SFT 后冻结副本。最终目标把双奖励与 MSE 合在一起：

```math
\mathcal{L}_{\mathrm{RL}} = \mathcal{L}_{\mathrm{GRPO}}(\lambda \mathcal{R}_{\mathrm{emb}}, \mathcal{R}_{\mathrm{reason}}) + \eta \mathcal{L}_{\mathrm{MSE}}
```

推理时，模型先为查询和文档生成推理文本，再把原文与推理拼接编码为向量。线上部署没有替换全部召回，而是将 CoFree 作为现有 Qwen3 系 embedding 方法之外的新增召回通道；这降低了切换风险，也意味着公布的 A/B 收益是“增加 CoFree 通道”的系统级效果，并非对单一旧模型等容量替换的纯模型增益。

## 实验结论

在 MTEB English v2 的 10 个检索数据集与 BRIGHT 的 12 个推理密集数据集上，CoFree-4B 的总体 nDCG@10 为 40.8，比初始化 backbone Qwen3-Embedding-4B 的 38.0 高 2.8 个绝对点；MTEB 从 64.1 提升到 66.4，BRIGHT 从 16.3 提升到 19.4。CoFree-1.5B 总体为 34.6，高于同规模最强外部基线 31.4，也显著高于 Search-R3-Small 的 25.8 与 UME-R1-2B 的 22.1。一个边界是 CoFree-4B 在 BRIGHT-Code 从 backbone 的 11.5 降至 9.9，说明增益并非所有领域一致。

同数据受控比较中，4B 的普通 contrastive fine-tuning 得分为 32.6，CoFree-SFT 已到 39.9，完整 RL 后为 40.8；去掉 SFT 的 reference guidance 会从 39.9 降到 37.1。RL 消融中，移除 embedding reward、reasoning reward 或 embedding MSE 分别让完整配置下降 0.4、0.5、0.7 点，表明终点判别、路径语义和向量稳定三类约束都有独立贡献。

推理质量分析进一步区分“会生成”和“生成有用”。SFT 后三种 judge 判定的退化率都从约 100% 降到 4% 以下，4-gram 重复率从 99.37% 降到 3.32%。固定六种 encoder 时，CoFree 生成的推理相对原始输入均提升总体 nDCG@10，幅度为 1.75–2.94 点；而 UME-R1 的推理在五种 encoder 上反而降低指标。CoFree-1.5B 的 reranker 平均判别准确率从 SFT 后的 51.30% 升至完整 RL 的 64.00%，去掉 reasoning reward 后仅为 50.90%，直接支持双奖励确实在改善检索相关推理，而不仅是文字流畅度。

## 落地收益

落地场景：电商搜索系统的向量召回，CoFree 已作为额外召回通道全量服务数亿用户。

对比 baseline：线上既有、基于 Qwen3 embedding 的其他召回方法；论文未披露实验周期、流量比例与显著性检验。

线上实验收益：CTR 绝对提升 0.02 个点，CVR 绝对提升 0.12 个点，订单量相对提升 13.56%，GMV 相对提升 8.15%；各 Top-10 商品类目结果一致改善，系统自 2026 年 1 月起全量部署。
