# 搜广推论文速递｜2026-09-17

## 今日概览

- 抓取窗口：2026-09-15T23:00:28.390454+00:00 至 2026-09-17T05:04:10.359989+00:00
- cs.IR 候选：11
- 大厂线上 A/B 论文：3

### 入选论文概览

| 论文 | 组织 | 方向 | 关键词 |
| --- | --- | --- | --- |
| [One-Step Retrieval Framework for Real-Time Sponsored Search Ads Using Hierarchical Text Representations](https://arxiv.org/abs/2609.18296v1) | Tencent | 搜索广告召回与生成式检索 | 生成式广告召回、层级文本表示、动态约束解码、DPO、一阶段检索 |
| [Single-Token Expected-Value Scoring for Cold-Start Candidate Ranking](https://arxiv.org/abs/2609.18188v1) | Indeed, Inc. | 招聘搜索与候选人排序 | 单 token 打分、期望分数、序数回归、冷启动排序、小语言模型 |
| [LIGE-GR: A Smooth Leap from Ranking to Generative Recommendation in the LLM Era](https://arxiv.org/abs/2609.18148v1) | Meta Platforms, Inc. | 短视频推荐精排与列表级生成 | 列表级推荐、上下文感知排序、价值模型、序列解码、生成式推荐 |

## 详细解读

# One-Step Retrieval Framework for Real-Time Sponsored Search Ads Using Hierarchical Text Representations

## 📄 论文信息

> - 🔗 **论文链接**：[One-Step Retrieval Framework for Real-Time Sponsored Search Ads Using Hierarchical Text Representations](https://arxiv.org/abs/2609.18296v1)
> - 👥 **作者**：Tongtong Liu、Renyu Zhang、Jiayu Ding、Hongchao Guo、Xintao Yang、He Wei、Zhaoyu Li、Haiyang Wu
> - 🏢 **组织**：Tencent
> - 🧭 **方向**：搜索广告召回与生成式检索
> - 🔑 **关键词**：生成式广告召回、层级文本表示、动态约束解码、DPO、一阶段检索
> - 📝 **摘要**：传统召回系统通常采用多阶段级联架构，各模块独立优化，导致目标不一致，并可能过早淘汰高潜力候选。近期基于大语言模型的生成方法提供了端到端方案，但它们使用离散语义标识符来召回广告；这些标识符不是基础大模型原生学习的，因此模型必须在监督微调期间记忆大量标识符到广告的映射，进而面临对未见广告泛化有限、维护和更新成本高等问题。标识符与广告的一对一映射还会造成低效解码。此外，这些方法依赖较小的奖励模型（例如预估点击率）衡量相关性和排序质量，限制了大语言模型全面评估广告商业价值的能力。为解决这些问题，我们提出统一的生成—判别—排序实时召回框架 ANGLE。ANGLE 使用大语言模型生成的层级文本表示，其中商业意图提供高层概括，广告摘要提供细粒度细节。ANGLE 还将召回、相关性判断和排序直接集成到单个大语言模型中，利用大模型的完整能力对广告进行准确、高效的排序。我们已将 ANGLE 应用于真实搜索场景，使消费提升 1.81%，商品交易总额提升 2.16%。我们还将 ANGLE 与七个基线进行了离线评测，ANGLE 在命中率、广告覆盖率等关键指标上均优于所有基线。

## 论文推荐理由

ANGLE 展示了生成式召回如何摆脱难维护的离散 SID，把广告文本表示、召回、相关性和商业价值对齐接入真实低延迟搜索广告链路。

## 一句话总结

ANGLE 先为广告生成“商业意图—广告摘要”层级文本地址，再用 Hunyuan-1B 根据查询生成这些地址并通过约束 beam search 查倒排索引，同时以 SFT、判别任务和 DPO 注入相关性及商业价值，最终把生成候选直接送入排序队列。

## 背景痛点

传统搜索广告依次经过召回、相关性、预排序和排序，每层目标不同，前层漏掉的高价值广告无法被后层恢复。SID 式生成召回虽然减少级联，但基础 LLM 不理解随机离散码，需要记住海量 SID—广告映射；新广告上线时还要维护编码与模型记忆。用小型 pCTR 模型做生成奖励，又难覆盖 GMV、消费等综合商业价值。

## 核心洞察

作者用可读文本取代离散 SID：较粗的 commercial intent 表示广告服务类别，较细的 abstract 标识品牌或核心服务。多个广告可以共享同一文本对，因此一次生成可以通过倒排索引召回一组广告；新广告只需生成文本表示并更新小时级索引，不必给 LLM 增加全新随机 ID。这里的关键不是“让 LLM 直接生成广告”，而是让它生成可泛化、可检索的层级键。

## 关键方法

整体链路如下：离线为广告构造层级文本及倒排索引；在线根据查询生成合法文本对并召回广告，随后进入现有排序模块。

![ANGLE 的生成式广告召回、索引和排序整体架构](assets/2609.18296v1-architecture.png)

广告侧，大模型基于标题、落地页和业务类目，受约束生成 commercial intent，同时自由生成更具体的 abstract。查询侧的 GDR-LLM 先通过 SFT 学习查询到文本对的映射，并增加判别分类目标；DPO 使用线上商业价值构造偏好对，让生成次序不仅相关，还倾向高价值广告。动态约束 beam search 只允许扩展索引中存在的前缀，防止无效输出。在线使用 Hunyuan-1B、beam size 64，意图和摘要分别限制为 3、4 个 token；论文报告生成文本对在 90 ms 内，附录披露 FP8 L40 集群与端到端 60 ms 目标，但两处口径所对应的阶段并不完全相同，应分别理解。

## 实验结论

离线约 22 万广告候选上，ANGLE-1B 的 HR@1/5/10 和 ACR 均优于稀疏、语义、传统生成与其他 LLM 基线。线上表 3 还显示第二个匿名场景 QBS 的增益更大，但论文摘要聚焦 WTS。正文 Online Result 有一处把消费写成 1.18%，而摘要、贡献列表和表 3 一致写为 1.81%；本报告以表格和多数位置一致的 1.81% 为准，并保留这一排版冲突。

## 落地收益

落地场景：腾讯真实搜索广告系统，ANGLE 作为排序队列的生成式召回补充。

对比 baseline：原多阶段搜索广告召回链路及其现网排序队列。

线上实验收益：5 天、20% 流量 A/B 中，WTS 的 consumption +1.81%、GMV +2.16%、clicks +1.50%、conversions +1.44%、exposure +2.49%；QBS 对应为 +6.57%、+5.01%、+6.11%、+0.72%、+7.82%。

---

# Single-Token Expected-Value Scoring for Cold-Start Candidate Ranking

## 📄 论文信息

> - 🔗 **论文链接**：[Single-Token Expected-Value Scoring for Cold-Start Candidate Ranking](https://arxiv.org/abs/2609.18188v1)
> - 👥 **作者**：Qihang Wang、Jinwei Tan、Mengyuan Shi、Mayank Sharma、Shuai Zhao、Fuxian Li、Ryan Yan、Alexander P. Kreuzer、Mohit Jain、Dheeraj Toshniwal、Manoj Seethamsetty
> - 🏢 **组织**：Indeed, Inc.
> - 🧭 **方向**：招聘搜索与候选人排序
> - 🔑 **关键词**：单 token 打分、期望分数、序数回归、冷启动排序、小语言模型
> - 📝 **摘要**：AI 辅助人才搜寻简化了候选人审核流程，减轻了招聘人员人工筛选的行政负担。然而，将语言模型部署为生产排序器仍然困难：零样本大语言模型可能产生不稳定、非确定性的分数且排序准确性较低；传统深度神经排序器则需要数百万条交互日志，而低流量、细分的人才搜寻平台无法产生如此规模的数据。实际可用的是几十万条有序相关性标签——按排序器训练标准仍然很少，但预训练语言模型已经编码了任务依赖的通用世界知识，因此这些标签足以进行适配。本文提出单 token 期望值打分：把候选人与职位的相关性建模为等级 token {1,…,5} 上的序数分类，并将首 token 概率分布的期望作为相关性分数。由于分数来自一次解码而非开放式生成，它是模型 logits 的确定性函数，无需解析输出，并可低延迟服务。为仅依靠这些监督学习异构招聘条件之间的非线性交互，我们使用混合序数回归损失微调小语言模型：均方误差项保留等级距离，交叉熵项强化类别边界。我们从求职者相关性和雇主相关性两个维度，以 NDCG@10 和低相关率评估。离线实验中，微调模型优于启发式基线和零样本大语言模型；端到端模拟呈现同方向且幅度更大的结果，求职者 NDCG@10 提升 54.2%，低相关率下降 46.7%；在线实验则使雇主低相关率降低 27.3%，雇主保留率提高 7.07%。

## 论文推荐理由

这篇论文提供了一个很实用的 LLM 排序原语：只取首 token 的等级概率期望，兼顾确定性、序数信息、低延迟和冷启动数据效率。

## 一句话总结

Indeed 将候选人—职位匹配转为 1 至 5 级的单 token 分类，用首 token 概率期望形成连续排序分数，再以 MSE 与交叉熵混合损失微调小模型，在不依赖百万级行为日志的情况下替换手工加权启发式排序器。

## 背景痛点

招聘匹配同时包含技能、资历、地点、偏好等异构条件。旧系统逐项调用 LLM 判断后用手调权重求和，难学习条件间非线性关系；开放式 LLM 打分又有格式解析、随机性和多 token 解码成本。低流量 sourcing 产品没有足够行为日志从零训练深度排序器，但已有几十万条 1—5 级人工/业务相关性标签。

## 核心洞察

如果模型第一步只在五个等级 token 间分配概率，那么分数可定义为概率加权期望。它既比 argmax 等级细腻，又是 logits 的确定性函数；一次解码即可结束。混合损失中，MSE 让把 1 误判为 5 比误判为 2 付出更大代价，交叉熵则维持清晰等级边界。论文的真正贡献是这一打分接口及生产化路径，而不是提出新的大模型架构。

## 关键方法

线上链路从特征获取、文本渲染、prompt 组装开始，模型返回五个等级 token 的概率，再计算期望并重排。

![Indeed 单 token 期望值排序器的线上服务架构](assets/2609.18188v1-architecture.png)

系统可路由到自托管 Qwen3-8B 加 LoRA，或 API 微调模型。若五个等级概率为 $p_1,\ldots,p_5$，排序分数就是 $\sum_{k=1}^{5} k p_k$。生产版本采用 MSE 权重 0.6、交叉熵权重 0.4；模型输入由统一 text renderer 生成，以减少训练—服务偏差。工程侧通过并发打分、特征拉取重叠、FP8、连续 batching 和 prefix caching 控制延迟，并用评分可用率、可用分数率和阶段延迟做监控。

## 实验结论

离线实验显示微调 SLM 整体优于启发式和零样本 LLM。模拟中的 +54.2% 求职者 NDCG@10 很大程度来自旧基线只优化雇主侧，论文对此有明确限定，不能把该幅度直接理解为通用 ranker 代际优势。线上按雇主而非账号随机，避免同一雇主多个账号落入不同实验组；置信区间显示除 apply rate 下界为 0 外，其余核心相关性与 keep 指标均明确正向。

## 落地收益

落地场景：Indeed 低流量人才搜寻产品中的候选人—职位相关性排序。

对比 baseline：逐条件 LLM 判断后按手工权重聚合的生产 heuristic。

线上实验收益：Employer high-relevance +5.17%、low-relevance -27.31%，Jobseeker high-relevance +33.79%、low-relevance -19.73%，apply rate +5.68%，keep rate +7.07%；论文同时给出各项 95% 置信区间。

---

# LIGE-GR: A Smooth Leap from Ranking to Generative Recommendation in the LLM Era

## 📄 论文信息

> - 🔗 **论文链接**：[LIGE-GR: A Smooth Leap from Ranking to Generative Recommendation in the LLM Era](https://arxiv.org/abs/2609.18148v1)
> - 👥 **作者**：Venkat Srinivas、Chenzhang He、Sam Woodmansee、Shawn Lian、Wenjie Hu、Renjie Jiang、Ziheng Huang、Xinyuan Zhang、Zhihao Zheng、Zhuoran Yu、Rui Li、Lei Yuan、Ziwei Li、Jimmy Jia、Mert Terzihan、Ekrem Kocaguneli、Yiming Liao、Zhichen Zhao、Yue Yin、Yue Weng、Wanlin Ma、Xufeng Cai、Weimiao Wu、Yezhou Huang、Du Zhang、Yukun Ding、Aaron Johnston、Yueming Wang、Zhaojie Gong、Yuting Zhang、Serena Li、Adithya Ganesh、Boying Liu、Haichuan Yang、Xialu Li、Matt Ma、Qunshu Zhang、John Joshua Miller、Praveen Rathinavelu、Cheng Huang、Aadhar Sachdeva、Josh Karns、Andres Aaron Gutierrez、Neil Agarwal、Gustas Pladis、Vladimir Batygin、Gopal Ray、Aditya Priyadarshi、Shantanu Patil、Zhe Wang、Penny Pan、Yiping Han、Arun Singh、Guangdeng Liao、Bi Xue、Xinyao Hu、Yang Song、Yisong Song、Meihong Wang、Haotian Wu、Deepak Agarwal、Ji Liu
> - 🏢 **组织**：Meta Platforms, Inc.
> - 🧭 **方向**：短视频推荐精排与列表级生成
> - 🔑 **关键词**：列表级推荐、上下文感知排序、价值模型、序列解码、生成式推荐
> - 📝 **摘要**：大语言模型取得的显著成功为下一代推荐系统提供了重要启发。从结构上看，推荐与语言生成具有相似性：二者都旨在产生一个有序序列，以优化用户体验。然而，如何准确吸收大语言模型范式的精髓并将其融入成熟工业推荐系统，仍是开放问题。这里存在两个挑战：第一，如何把大语言模型范式中的序列级生成与优化引入推荐尚不明确；第二，真实推荐系统是围绕具体产品、业务约束、服务基础设施和组织职责经过多年定制迭代的成熟系统，整体替换往往技术风险高且会造成组织扰动。本文提出 LIGE-GR，一个列表级生成与评估推荐框架，将传统基于逐物品推荐的排序系统升级为生成式推荐范式。LIGE-GR 不从头重建整个推荐栈，而是把现有点式推荐系统推广成列表级生成系统，使成熟推荐系统能在保留现有模型、价值函数和服务基础设施兼容性的同时获得列表级优化收益。我们在 Instagram Reels 和 Facebook Video 的短视频推荐中验证 LIGE-GR：其分别使观看时长提升 1.14% 和 0.72%，且只需要适度增加推理资源。

## 论文推荐理由

LIGE-GR 最有价值的地方是给出了成熟 pointwise 推荐平滑升级到 listwise 生成的完整接口：保留原 ranker 和基础设施，只增量加入上下文模型、列表价值函数与序列解码。

## 一句话总结

Meta 将逐物品独立打分改造成条件于已选前缀的列表生成，用轻量因果 Transformer 修正现有 ranker 表示，以列表价值模型评价整段序列，再用 RL 式 beam decoder 搜索更优组合，并在 Reels 与 Facebook Video 验证观看时长收益。

## 背景痛点

现网推荐通常对每个候选独立预测点赞、观看等信号，再由 item-level value model 聚合并贪心取 Top-T。即使另有多样性控制层，ranker 本身也不知道前面已经选了什么，因此难建模重复、饱和、互补、疲劳和列表内多样性。完全替换成熟系统又会破坏多年积累的多任务头、价值函数、控制规则和服务归属。

## 核心洞察

列表级生成不等于用大模型生成 item ID。LIGE-GR 把语言模型范式抽象为三个变化：模型从 context-free 变为 context-aware；目标从逐项价值求和变为整个列表价值；解码从单一路径贪心变为能探索多个前缀的序列搜索。只要新增模块消费旧 ranker 的中间表示并复用原价值信号，就能在保持系统兼容性的前提下实现这种升级。

## 关键方法

下图按模型、目标和解码器三个层面对比旧系统与 LIGE-GR。

![LIGE-GR 从逐物品排序升级为列表级生成的三个组件](assets/2609.18148v1-architecture.png)

Context-free 模块照常为所有候选计算共享表示；轻量 context-aware 模块是四头、四层 causal Transformer，按已选前缀修正每个位置的多任务预测。ListVM 将预测信号与原控制层规则扩展成序列价值。解码器逐位置扩展候选列表，beam search 保留多个前缀；论文再用 duration-aware future value 估计尚未完成列表的长期观看价值。服务时旧 ranker 的昂贵表示只算一次并缓存，之后每步只运行轻量 CA 模块，因此作者将其称为 additive、revertible 的升级。

## 实验结论

离线 prediction quality 上，CA 在 Reels 展示的 6 类任务和 Facebook Video 展示的 5 类任务上均改善；完整 17 个 Facebook 任务中 15 个改善，两个小任务退化不超过 0.07%。基础 $b=1$ 配置对两产品的 time spent 均显著提升，但 Video Views 在 Facebook Video 上下降 0.52%，说明观看时长提升不是所有互动指标无条件同涨。Reels 上将 beam 扩到 6 只有窄幅收益，加入 duration-aware 目标后，time spent、views、likes、reshares 才全面改善，说明搜索宽度本身不如目标对齐重要。

## 落地收益

落地场景：Instagram Reels 与 Facebook Video 短视频推荐排序。

对比 baseline：各产品持续优化的现网 itemwise 推荐基线；基础实验为 CA + ListVM + $b=1$ 解码。

线上实验收益：7 天 A/B 中，Reels time spent +1.14%、views +2.28%、likes +2.65%、reshares +1.77%；Facebook Video time spent +0.72%、views -0.52%、reactions +1.59%、reshares +0.99%。多数指标 p<0.001；Reels 实验/对照各 1.5% 用户，Facebook Video 实验约 2% 并配同规模对照。
