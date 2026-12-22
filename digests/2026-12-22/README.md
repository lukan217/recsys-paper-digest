# 搜广推论文速递｜2026-12-22｜快手 S2T-PO：把会话收益分到生成 Token · 美团 CEOS：把未点击订单补回 CVR 监督 等

## 今日概览

- 抓取窗口：2026-12-21 13:10 至 2026-12-22 18:59（北京时间）
- cs.IR 候选：56
- 大厂线上 A/B 论文：3
- 筛选记录：[SCREENING.md](SCREENING.md)
- RSS 公告日期（UTC）：2026-12-22

### 入选论文概览

优先级：1 优先读，2 按需读，3 留作参考。

| 论文 | 优先级 | 解决的问题 | 方法增量 | 生产变更与证据 |
| --- | --- | --- | --- | --- |
| [From Sessions to Tokens: Pathwise Credit Assignment for Long-Term User Engagement in Generative Recommendation](https://arxiv.org/abs/2612.35210v1) | 1 | 生成式推荐按 SID Token 解码，但训练常把整页或整段会话收益平均给所有 Token，无法区分同一页面里哪些决策真正带来长期价值。 | 用 critic 逐步揭开单个 SID 的 Token，取相邻页面价值差作为局部信用，再以零和残差叠加页面优势，保持整页偏好的同时重排 Token 梯度。 | 只改变生成检索策略的后训练，服务时不调用 critic，也不改下游排序混排；7 天设备级 A/B 中小游戏 ADVV +2.56%、小说阅读 ADVV +9.36%，随后全量。 |
| [Beyond the Click Path: Cross-Entry Order Supervision for Conversion Rate Prediction](https://arxiv.org/abs/2612.33820v1) | 2 | 多入口平台里，用户未点击当前曝光却从别的入口购买同一商品，传统点击链会把这类真实订单当成负样本。 | 在共享转化骨干上增加未点击订单辅助头，并用订单率分解一致性把信号传回服务头；辅助头推理时删除。 | 三个业务只替换 ESMM 的训练目标，服务分数和 FLOPs 不变；7 天用户级 A/B 中 Revenue +2.3%～+4.1%，Attributed GMV +3.8%～+6.6%。 |
| [UniMixer-V2: Co-Scaling Feature Interaction and Sequence Modeling in Recommenders](https://arxiv.org/abs/2612.34300v1) | 2 | 工业精排里的特征交叉和多域行为序列常被分成前后两块，序列压缩结果未必与后续交叉目标对齐，扩深和扩长也容易被计算量截断。 | 用 DAHM 做全局逐元素混合并以 BallNorm 简化约束，再把原始多域序列注入每个 Mixer block；UI 版本拆分用户侧与物品侧计算。 | 广告投放用 nUniMixer 替换 UniMixer，9 天 A/B 中 30 日累计活跃天数 +4.775%、无需新增 GPU；Push 用 nUniMixer-Seq 替换 TokenMixer-Large，10 天 A/B 中 DAU +0.063%、推理资源 +9%。 |

---

## 快手 S2T-PO：把会话收益分到生成 Token

### 📄 论文信息

> - 🔗 **论文链接**：[From Sessions to Tokens: Pathwise Credit Assignment for Long-Term User Engagement in Generative Recommendation](https://arxiv.org/abs/2612.35210v1)
> - 👥 **作者**：Kaifeng Guo、Yu Rong、Yukang Liang、Jingtong Gao、Wenlin Zhang、Xialong Liu、Peng Jiang、Qingpeng Cai、Xiangyu Zhao
> - 🏢 **组织**：Kuaishou Technology、City University of Hong Kong
> - 🧭 **方向**：生成式推荐与长期价值优化
> - 🔑 **关键词**：生成式推荐、长期用户价值、信用分配、语义 ID、策略优化
> - 📝 **摘要**：在生成式推荐中优化长期用户参与度，会遇到一个根本的信用分配问题。生成式推荐器逐 Token 做决策，但这些决策的影响会在整个会话中逐步显现。若给每个 Token 分配同一份信用，可能在成功页面上强化错误决策，也可能在整体表现较差的页面上惩罚有用决策。为此，本文提出 Session-to-Token Policy Optimization（S2T-PO），一个把会话级反馈连接到单个 Token 决策的后训练框架。具体来说，S2T-PO 沿路径追踪商品语义标识符（SID）中的每个 Token 如何影响页面的估计长期价值。这样的路径式信用分配既能在不太受偏好的页面上强化有用决策，又能保持每个页面的整体优势。相对各设置下最强基线，S2T-PO 在三个 KuaiSim 基准上将 Total Reward 提升 2.38%～3.94%，在两个 Agent4Rec 基准上将 Exit Page 提升 1.69%～3.46%。在快手为期 7 天的 A/B 中，小游戏广告的 Advertiser Value 提升 2.56%，小说阅读广告提升 9.36%。自 2026 年 9 月起，S2T-PO 已在快手多个广告场景全量部署，每天服务超过 3 亿次广告检索请求，覆盖日广告消耗超过 1000 万元的广告库存。

生成式推荐把一个商品写成若干个 Semantic ID Token，训练时却常把整页收益原样复制给这些 Token。页面整体表现好，不代表其中每一步都选对；页面整体差，也可能藏着一个值得保留的局部决策。S2T-PO 的增量，是把会话回报沿“页面—商品—SID Token”三层往回分，同时保证拆完后的 Token 优势仍能还原原页面优势。

### 问题与洞察｜页面好坏不能替每个 Token 作答

一个 SID 由粗到细确定商品语义，早期 Token 选大类，后期 Token 才落到具体物品。现有 GRPO 一般先给完整页面一个 advantage，再把同一个值放到页面里所有 SID Token 上。若某页总体收益高，模型会一起强化页内的好选择和坏选择；反过来，一页表现差时，一个本来有用的物品前缀也会被压低。

难点不只是把 reward 再切细一点。局部信用如果随意改，可能把原来更好的整页反而排到更后。作者因此把两件事分开：页面 advantage 决定这整页应被提升还是压低；沿 SID 路径测出的 value difference 只决定同一页内各 Token 如何重新分配这份优势。

### 关键方法｜沿 SID 路径算差分，再守住页面总优势

#### 先用长期 critic 给完整页面定价

训练环境先生成完整会话，页面 $`Y_w`$ 的目标不是当下点击，而是从当前页起的长期 session return。S2T-PO 训练 $C$ 个 page critic，输入用户上下文 $X$ 与页面 SID 张量，输出均值并减去 critic 间分歧，得到保守价值 $`q_w=Q(X,Y_w)`$。同一上下文下，冻结 rollout policy 采样 $W$ 个候选页面，再做组内标准化：

```math
A_w=\frac{q_w-\mu}{\sigma+\epsilon_{\mathrm{grp}}}.
```

$`A_w`$ 只回答页面 $w$ 相对同组候选是好还是差，还没有判断页内哪一个 SID 决策负责。

#### Mask 路径把页面价值拆到 Token

对页面 $w$ 的第 $k$ 个物品，先把完整 SID $`y_{w,k}`$ 全部替换成 PAD，其他物品保持不动；随后从左到右逐个还原原 SID Token。每还原一步，都把部分页面送进同一组 critic，得到 $`q_{w,k,0},q_{w,k,1},\ldots,q_{w,k,L}`$，其中最后一个值与完整页面分数 $`q_w`$ 相同。

相邻两步的差就是当前 Token 的局部信用：

```math
\Delta_{w,k,\ell}=q_{w,k,\ell}-q_{w,k,\ell-1},
\qquad
\Delta_{w,k}=q_{w,k,L}-q_{w,k,0}.
```

这条路径有两个好处。第一，只替换一个物品的 SID，其他物品和上下文不动，差分更接近该决策的边际贡献；第二，所有路径都以完整页面 $`q_w`$ 为共同终点，局部信用不会脱离页面比较。图 1(A) 是逐 Token 揭开 SID 的路径，(B) 则用完整页面分数做同组比较。

![S2T-PO 的页面与 Token 两级信用分配](assets/2612.35210v1-s2t-po-overview.png)

#### 零和残差只重分信用，不改页面偏好

原始 $`\Delta`$ 的均值会因 critic 尺度和页面难度变化。作者先减去页面内全部 $`NL`$ 个 Token 信用的均值 $`\bar\Delta_w`$，再除以共享尺度 $Z$：

```math
\delta_{w,k,\ell}
=\frac{\Delta_{w,k,\ell}-\bar\Delta_w}{Z}.
```

这些 residual 在页面内求和为零，只负责拉开 Token 间的相对差别。最终给每个 SID 决策的优势是：

```math
\widetilde A_{w,k,\ell}
=\frac{A_w}{NL}+\delta_{w,k,\ell}.
```

因此所有 Token advantage 相加仍是原页面 advantage $`A_w`$。一个整体较差的页面里，局部贡献高的 Token 仍可能拿到正优势；但所有局部修正加起来不会把差页面伪装成好页面。策略更新使用 PPO 式 clipped ratio，再加相对冻结策略的 forward KL；更新后的 actor 通过 EMA 刷新下一轮 rollout policy。

整个 critic、mask 和多页面 rollout 都只发生在后训练。线上模型仍沿固定 SID trie 解码，不调用 critic，也不增加信用计算；生产改动落在策略参数，而不是 serving DAG。

### 实验结论｜局部信用与长期回报方向一致

论文在三个 KuaiSim 和两个 Agent4Rec 设置上对比 13 个基线。相对每个设置的最强基线，S2T-PO 在 KuaiSim 的 Total Reward 提升 2.38%～3.94%，在 Agent4Rec 的 Exit Page 提升 1.69%～3.46%；五个数据集的 session length 都排第一，三个 KuaiSim 数据集的每页 reward 也排第一。

消融显示，先做 item credit、再加 token credit，收益逐步增加。作者还固定上下文、其他物品和 continuation policy，对合法替换做 64 次 rollout：item credit 与 return 变化的 Spearman 相关系数为 0.58～0.63，Token 前缀信用与折扣回报变化的相关系数为 0.55，95% 区间为 [0.40, 0.67]。这说明 critic 差分不是任意重分，但相关性也远未到可以当作真实因果贡献的程度。

### 线上收益｜ADVV +2.56%/+9.36%

快手线上以设备为随机单位，control 与 treatment 等流量，分桶在 7 天内固定。Control 是标准 GRPO 后训练的已部署生成检索策略，Treatment 从同一 checkpoint 出发改用 S2T-PO；模型骨干、解码、下游排序和混排均一致。小游戏每组覆盖数千万广告曝光，小说阅读每组覆盖数十万。

Advertiser Value（平台可合理向已交付流量收取的金额）在小游戏提升 2.56%，小说阅读提升 9.36%；两边 Exposure 与 Cost 的增幅都低于 1%。按论文估算，单次曝光 Advertiser Value 分别提高约 1.90% 和 8.46%。实验后 S2T-PO 于 2026 年 9 月扩到小游戏、小说阅读和短剧等场景，每天服务超过 3 亿次广告检索请求，覆盖日消耗超过 1000 万元的广告库存。显著性或置信区间未报告。

### 适用边界｜训练代价高，线上指标也不是会话留存

每个页面都要让 $C$ 个 critic 评估 $`NL+1`$ 个状态，信用分配复杂度随候选页数、页内物品数和 SID 长度线性增长。论文通过 batch 评估、共享完整页面终点和训练期离线计算控制成本；如果 SID 很长、页面很大或模拟环境昂贵，这部分会先成为瓶颈。

另外，论文的离线目标是长期 session return，线上主指标却是 Advertiser Value。线上实验能支持“这套后训练提高了广告业务价值”，不能单凭这两个 A/B 数字断言用户长期参与度同步改善。critic 又依赖模拟器或历史 session 的回报拟合，换到反馈稀疏、环境漂移快的业务时，先要验证 value difference 是否仍能跟真实回报同向。

---

## 美团 CEOS：把未点击订单补回 CVR 监督

### 📄 论文信息

> - 🔗 **论文链接**：[Beyond the Click Path: Cross-Entry Order Supervision for Conversion Rate Prediction](https://arxiv.org/abs/2612.33820v1)
> - 👥 **作者**：Shuli Wang、Yinhua Zhu、Haitao Wang、Xingxing Wang
> - 🏢 **组织**：Meituan
> - 🧭 **方向**：推荐与广告 CVR 预估
> - 🔑 **关键词**：CVR 预估、跨入口转化、辅助监督、标签分解、多任务学习
> - 📝 **摘要**：转化率（CVR）预估是工业推荐系统中排序与计费的核心信号。现有 CVR 模型在点击空间内接受监督，但在多入口平台上，点击并不是转化的必要条件：用户可能跳过发生曝光的入口，随后通过搜索、推荐或详情页购买同一商品。我们把这类订单称为跨入口订单；它反映了真实购买意图，却会被点击空间损失截断为负样本。本文提出 CEOS，把监督扩展到点击空间之外，同时让线上服务分数仍留在点击空间内。在共享骨干上，CEOS 为未点击曝光训练一个辅助头，并用分解一致性损失把它与点击路径连接起来，使未点击订单首次成为正监督；推理时删除辅助头，服务方式保持不变。离线实验中，在业务 A 使用 HoME 骨干且服务分数不变时，CEOS 将 pCVR AUC 从 0.7812 提高到 0.7874，并把校准偏差从 2.43% 降到 1.48%；为期一周的线上 A/B 覆盖三个业务，Revenue 提升 2.3%～4.1%，Attributed GMV 提升 3.8%～6.6%。

CEOS 盯住的是一个很具体的标签错误：曝光入口里没点，不等于这个商品后来没被买。只要平台有搜索、推荐、详情页等多个入口，传统 ESMM 就会把一部分真实订单压成负样本。论文没有换骨干，也没有改线上打分，而是给这批订单单独留一条训练通道。

### 问题与洞察｜点击链漏掉跨入口订单

设一次目标入口曝光为 $E$，是否点击为 $C$，归因窗口内是否在平台任一入口购买同一商品为 $Z$。ESMM 服务分数是 pCTR 与点击后 pCVR 的乘积，训练转化塔时只看 $`C=1`$ 的样本。于是四种状态里，$`C=0,Z=1`$ 与 $`C=0,Z=0`$ 都不会给转化塔提供正监督：前者明明发生了订单，却因为没有沿当前点击链完成转化而被丢掉。

这不是普通的延迟反馈，也不是在已点击触点之间重新分归因权重。论文统计的三个业务中，未点击但下单的正样本相对已点击订单多出 4.2～6.1 倍；业务 A 里，原链路实际上只保留了约七分之一的订单正例。作者的判断很直接：先把曝光空间的订单率完整写出来，再让服务分数仍保持原来的点击链定义。

### 关键方法｜辅助头补标签，分解约束传信号

#### 两个转化头共享一套骨干

CEOS 保留点击头 $`\hat c=P(C=1\mid E,x)`$。转化侧共用表示 $`h_T=f_T(x)`$，但接两个头：主头 $`\hat w_1=P(Z=1\mid C=1,E,x)`$ 继续学习已点击曝光，辅助头 $`\hat w_0=P(Z=1\mid C=0,E,x)`$ 学未点击曝光。两边都使用平台级订单标签 $Z$，因此 $`C=0,Z=1`$ 首次成为明确的正例。

线上仍只输出 $`\hat c\hat w_1`$。辅助头只在训练时存在，推理时连同自己的塔一起删除，所以召回、粗排、出价、计费口径和 FLOPs 都不用改。真正新增的是一条训练监督，而不是一条服务链路。

下面的图可以先看右侧：点击样本与未点击样本进入同一转化骨干，分别由 pCVR 与 pUOR 头读取；左侧点击塔仍维持 pCTR。顶部的加法节点对应完整曝光空间订单率。

![CEOS 的双路径转化架构](assets/2612.33820v1-ceos-architecture.png)

#### 用订单率恒等式把三条路径锁在一起

只多一个辅助头还不够，因为它可能在共享表示里学到有用特征，却没有明确约束三条概率必须解释同一个订单事件。CEOS 从曝光空间的恒等式出发：

```math
p_{\mathrm{EOR}}
=\hat c\,\hat w_1+(1-\hat c)\,\hat w_0.
```

第一项是原 ESMM 使用的点击后转化路径，第二项是未点击订单路径。训练目标把点击、两个条件转化头和这条分解同时优化：

```math
\mathcal L
=\mathrm{BCE}(C,\hat c)
+\lambda_1\mathrm{BCE}(Z,\hat w_1)_{C=1}
+\lambda_0\mathrm{BCE}(Z,\hat w_0)_{C=0}
+\lambda_{\mathrm{dec}}\mathrm{BCE}\!\left(
Z,\hat c\hat w_1+(1-\hat c)\hat w_0\right)
+\lambda_R R(\theta).
```

这里有两条信号通路。第一条是共享骨干：辅助头在 $`C=0`$ 样本上产生的梯度会改变 $`h_T`$，主头随后也读取这份表示。第二条是分解一致性项，它要求三个头合起来能还原平台级订单率。对一个未点击订单，$`\hat c`$ 很小时，分解项对主头的梯度也被 $`\hat c`$ 压小，主要去修辅助头，而不是硬把未点击样本塞给 pCVR；它更像在校准概率分解。

这个设计还有一个自然退化条件：若平台上每笔订单都先点击了当前曝光入口，那么未点击订单路径没有正例；再令辅助损失权重趋近于零，CEOS 就退回 ESMM。换句话说，方法是否值得上，事前可以先看跨入口订单占比，而不必先换一套大模型。

### 实验结论｜主要增益来自共享订单表示

三个生产业务分别在 MMoE、PLE 和 HoME 骨干上做同配置对照，CEOS 的 pCVR AUC 均提高 0.0051～0.0062，$`\lvert\mathrm{PCOC}-1\rvert`$ 下降 0.9～1.3 个百分点。业务 A 的 HoME 上，AUC 从 0.7812 提到 0.7874，校准偏差从 2.43% 降到 1.48%。

消融更能说明这套计算到底靠什么。去掉分解一致性但保留共享骨干，AUC 仍有 +0.0047；切断共享骨干后只剩 +0.0011；完整模型为 +0.0062。把未点击订单标签随机打乱，或者仅复制同数量的已点击正例，也都只剩很小增益。结果支持“新增订单信息通过共享表示传给服务头”，而不是多一个 head 或多一些样本数量本身起作用。

### 线上收益｜Revenue +2.3%～+4.1%

三个业务分别运行 7 天用户级 A/B，先有 1 天 burn-in，control 与 treatment 各占 5%。Treatment 用 CEOS 训练得到的 $`\hat c\hat w_1`$ 替换线上 ESMM 分数，打分形式和服务成本都不变。Revenue 分别提升 2.3%、4.1%、3.9%，Attributed GMV 分别提升 6.6%、3.8%、5.2%；校准偏差下降 0.9～1.1 个百分点。

论文给出双侧 $`\alpha=0.05`$、80% power，Revenue 的 MDE 为 0.9%，低于三组观测提升。Attributed GMV 是现有归因口径下的指标，不等价于 holdout 设计里的增量 GMV。整组实验最有价值的地方，是只改变训练监督而保持服务定义不动，线上收益的归因范围比常见整模替换更窄。

### 适用边界｜先看跨入口订单能否被可靠关联

CEOS 依赖平台能把目标入口曝光与其他入口的同商品订单连起来，而且归因窗口内标签要足够成熟。论文使用 7 天窗口，业务 A 到第 7 天已有 99.1% 标签成熟；若跨端身份、商品 ID 或订单回流不完整，辅助头学到的可能先是漏数模式。

它也只修“未点击但下单”这一格，不处理退款、加购、复购等更弱或更晚的反馈。业务 A 的正样本扩张很大，不能直接外推到单入口产品；如果跨入口订单很少，方法会自然退化，额外训练复杂度未必值得。

---

## 快手 UniMixer-V2：特征交叉与序列联合扩模

### 📄 论文信息

> - 🔗 **论文链接**：[UniMixer-V2: Co-Scaling Feature Interaction and Sequence Modeling in Recommenders](https://arxiv.org/abs/2612.34300v1)
> - 👥 **作者**：Mingming Ha、Jianxi Feng、Linxun Chen、Lei Liang、Guanchen Wang、Zhaojie Liu、BaoLin Ye、Xiao Liang、Yanan Niu、Han Li、Wenwu Ou
> - 🏢 **组织**：Kuaishou Technology
> - 🧭 **方向**：推荐与广告精排
> - 🔑 **关键词**：特征交叉、序列建模、Mixer、模型扩展、用户侧计算共享
> - 📝 **摘要**：推荐系统排序模型长期沿着两个主要方向发展：特征交叉与序列建模，但两者大多相互独立。这种分离使联合优化变得困难：特征交叉模块无法直接感知序列建模过程，而前置的序列建模模块也可能与后续特征交叉不对齐，阻碍序列行为与非序列特征协同扩展。本文利用 UniMixer 的统一理论框架，提出 UniMixer-V2：其中，标准化 UniMixer（nUniMixer）放松全局与局部混合矩阵的约束；nUniMixer-Seq 在单个模块内实现特征交叉与序列建模的协同扩展；UI-nUniMixer-Seq 则共享用户侧计算。UniMixer-V2 在扩展效率和效果上均取得明显改善，并引入双轴异构混合器 DAHM，实现全局逐元素特征混合。相对 nUniMixer-Seq，UI-nUniMixer-Seq 在线推理时单机 QPS 提高 45%。多种任务和应用场景上的离线与线上实验验证了 UniMixer-V2 的扩展能力。在快手广告投放场景中，nUniMixer 在不增加推理 GPU 的情况下使累计活跃天数提升 4.775%；在 Push 场景中，nUniMixer-Seq 使日活用户数提升 0.063%，推理资源仅增加 9%。

UniMixer-V2 不是一个单模型名，而是一组沿着同一思路展开的结构：nUniMixer 先把特征混合做得更细、更容易扩深；nUniMixer-Seq 再把原始行为序列放进每一层；UI-nUniMixer-Seq 最后把用户侧计算从候选相关计算里拆出来。读这篇时，最好把模型增量和 serving 增量分开看。

### 问题与洞察｜序列先压缩再交叉会错位

常见精排模型先用一个序列模块把多域行为压成若干向量，再与用户、物品和上下文特征做交叉。这个顺序有个隐含假设：前置序列模块抽出的信息，正好是后面特征交叉需要的。但序列模块并不知道后续每一层正在比较什么，交叉模块也看不到原始行为，扩展序列长度未必能转成有效增益。

UniMixer-V2 的思路是把两步重新塞进同一个 block：非序列 Token 做全局逐元素混合，同时从原始多域序列中读取与当前层表示相关的信息。这样，扩深增加的是“交叉 + 序列读取”的联合层数，而不是只把一个独立的序列塔做大。

### 关键方法｜逐元素混合、逐层读序列再拆分计算

#### nUniMixer：从块级路由细化到逐元素混合

原 UniMixer 先在 Token 内做局部 mixing，再用一个全局矩阵协调不同块，但全局步骤仍以块为单位；同时依赖 Sinkhorn-Knopp 和温度退火，让 mixing 矩阵接近双随机且逐渐稀疏，训练流程比较重。nUniMixer 新增 Dual-Axis Heterogeneous Mixer（DAHM）：每个 Token 先使用自己的局部投影，随后把中间矩阵转置，让每个 embedding 维度再使用一套跨 Token 的全局混合矩阵。局部轴区分“每个 Token 内部怎么变”，全局轴区分“同一维度怎样在所有 Token 间流动”，两次合起来才是全局逐元素交换。

为了不显式存一组庞大的异构矩阵，局部和全局权重都由少量 basis matrix 线性组合得到。随后，作者用 BallNorm 约束输入、mixing 参数和输出：列范数不超过 1 的权重保持不动，超过 1 的才缩回单位球。这样可以去掉双随机和稀疏退火要求，再通过可学习残差系数把 nDAHM 与逐 Token 的 npSwiGLU/稀疏 MoE 接起来。相对原 UniMixer，新增计算的重点不是更多注意力，而是把混合粒度从块推进到元素。

#### nUniMixer-Seq：每层都用当前特征去读原始行为

多域行为先分别形成序列表示 $S$，非序列与压缩序列 Token 组成当前隐状态 $`\bar X`$。每个 block 并行做两件事：nDAHM 负责现有 Token 间的全局交叉；MixCross 用 $`\bar X`$ 作为 query，从原始行为序列产生 key/value，经异构 cross-attention 取回当前层需要的序列信息。两路结果再做 BallNorm 与可学习残差融合，进入 npSwiGLU/nMoE。

这个并行结构是论文和 MixFormer 一类串行结构最早分开的地方。原始序列不再只在模型入口被压一次，而是在每层都能被当前特征重新读取；交叉表示改变后，下一层会问出不同的序列问题。图 1(a) 上半部分就是这个 block，下半部分显示非序列 Token、序列 Token 和原始行为怎样一起进入多层 UniMixer-V2。

![UniMixer-V2 的 nUniMixer-Seq 与用户物品解耦版本](assets/2612.34300v1-unimixer-v2-framework.png)

#### UI-nUniMixer-Seq：把可复用的用户侧结果提前算

一个请求通常要为同一用户给很多候选物品打分。UI-nUniMixer-Seq 将 Token 和序列拆成 user-side 与 item-side：用户 Token 只读取用户序列，形成可跨候选共享的 U-Tokens；物品侧再同时读取 U-Tokens、用户序列和物品相关序列，得到 I-Tokens。DAHM、cross-attention 和 FFN 都按这条边界重写，因此共享的不是最终用户向量，而是一整套层内用户侧计算。

这一步换来明显的吞吐改善：同配置下，UI 版本相对 nUniMixer-Seq 单机 QPS 提高 45%，但离线 AUC 略低。论文最终在 Push 线上部署的是效果更高的 nUniMixer-Seq，而不是 UI 版本；因此 45% QPS 与线上 DAU 增益来自两种不同取舍，不能写成同一个模型同时拿到。

### 实验结论｜联合建模更省算，但不是每项都第一

四个公开数据集共 17 个任务上，nUniMixer 与 nUniMixer-Seq 分别在 9 项和 4 项取得最高 AUC。nUniMixer-Seq 平均每 batch 53.44 GFLOPs，低于 EST 的 335.00、OneTrans 的 516.14 和 MixFormer 的 908.44；在与序列联合建模的三种基线对比中，它有 8 项 AUC 全部领先。

工业 Push 数据上，相对 TokenMixer-Large，nUniMixer-Seq 的快手主端 CTR AUC 从 0.85029 提到 0.85090，Lite 端从 0.86141 提到 0.86270；UI 版本分别为 0.85031 和 0.86210，FLOPs 更低。消融中，去掉 DAHM 或 npSwiGLU 的 BallNorm 降幅较大；原始序列长度从 156 增至 365 时，AUC 仍继续上升。这些结果更支持“结构允许继续扩深、扩长”，还不能证明某个统一 scaling law 能外推到更大规模。

### 线上收益｜活跃天数 +4.775%，DAU +0.063%

广告投放场景用 nUniMixer 替换 UniMixer，实验组占 5.48% 流量、QPS 超过 5500，A/B 运行 9 天。主指标是安装后 D1～D30 的累计活跃天数，提升 4.775%；实验期间没有其他产品或投放变更，也没有新增推理 GPU。nUniMixer 随后在多个广告投放场景全量。

Push 场景用 nUniMixer-Seq 替换 TokenMixer-Large，实验组占 5.88% 流量、运行 10 天，DAU +0.063%，推理资源增加 9%，之后全量。论文没有报告两组实验的随机单位、置信区间或显著性，因此第二个结果更适合作为生产方向性证据，不宜把 0.063% 的小幅提升解释得过满。

### 适用边界｜三种变体对应三种成本选择

nUniMixer 适合主要矛盾在非序列特征交叉的场景；nUniMixer-Seq 适合多域长行为确实有增量、又愿意增加逐层 cross-attention 的场景；UI 版本则适合同请求候选多、用户侧计算复用率高的精排。三者不是逐级必选包。

论文的线上指标也跨了两个业务：广告投放看 30 日累计活跃天数，Push 看 DAU。它们能证明这套结构在两个生产系统可用，但不能直接比较变体优劣。若候选数少、行为序列短，用户侧拆分和逐层读取未必能覆盖实现复杂度；45% QPS 还依赖快手的请求形态和算子实现，迁移前需要重算端到端时延与共享比例。
