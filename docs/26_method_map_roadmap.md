# Heliades · AI Scientist 方法地图与总体科研路线图

**调研截点：2026-12-21｜定位：方法论与研究基础设施规划（不预先确定论文创新点）**

## 0. 执行摘要

Heliades 的长期目标是可自主开展研究的 AI 系统，而现阶段的科研目标是形成可测量、可解释、可复现的研究能力改进。将两者分开，可避免在尚未识别真正瓶颈时投入大量时间搭建复杂系统。

本报告按照科研任务的开放程度、系统工作的功能层次、实验评价的可验证性三个轴组织。覆盖十余类方法：自主选题、文献与知识、假设生成和演化、科学实验设计、代码与模型搜索、实验执行与审计、证据推理与结论形成、统计确认、长期记忆、轨迹诊断与干预、预算控制、多智能体协调及 Harness 优化。重点比较近期与我们路线相近的研究，最后给出可逐步拓展的 CPU-first 实验计划。

有三个结论：
1. AI Scientist 领域并没有停留在多 Agent 串联流水线。树搜索、演化、贝叶斯实验设计、结构化状态、假设对比、统计检验和自适应控制已构成不同的方法谱系。
2. 研究对象需要拆分。特定可执行任务的性能、发现新科学规律的能力、确认科学结论的可靠性、端到端科研自主性是不同目标，不能用同一分数替代。
3. 当前应先完善 Benchmark / Baseline / Trace 的实验底座。候选机制保留为研究空间，只有在跨任务、重复出现的行为缺陷与受控干预证据出现后才收敛。R02/R03 目前是小规模适配实验，不能据此宣称 Harness 的科研能力排名。

### 阅读与证据说明

文献调研使用论文标题、摘要、论文正文片段、正式出版页及官方项目资料，检索主题涵盖 autonomous scientific discovery / scientific agents / hypothesis generation / experiment design / claim verification / statistical confirmation / trajectory failure / test-time compute / harness optimization。文末提供可访问的原始资料链接。原文未完整获取的研究注明证据边界；2026 年末的预印本或投稿不视为经过同行评审的定论。本文是面向项目的定向调研，并非按 PRISMA 流程完成的系统综述，也不声称穷尽文献或已经证明某个方向的新颖性。

---

## 1. 先明确我们到底在研究什么

### 1.1 科研任务开放度

| 层级 | 已给定的信息 | Agent 要发现的东西 | 可验证产出 | 典型场景 |
|---|---|---|---|---|
| T0 执行 / problem solving | 明确任务、目标、评分器 | 实现方式 | 测试通过、程序、数值答案 | 软件任务、形式化数学已知命题 |
| T1 优化 / engineering | 明确目标和可评估指标 | 更优算法、结构、参数 | hidden test 性能、资源消耗 | MLE-bench、NatureBench、算法优化 |
| T2 再发现 / empirical rediscovery | 研究问题、数据或实验环境 | 实证规律、研究结论 | 与已知结论一致且有新鲜实验支撑 | FIRE-Bench、DiscoveryBench |
| T3 机制发现 / mechanistic discovery | 观测或可交互实验环境 | 因果机制、物理规律、生成模型 | 干预预测、外推、结构恢复、科学洞见 | Science-Gym、BoxingGym、EurekaBench、Causal Discovery Bench |
| T4 开放发现 / open-ended discovery | 宽泛任务、数据、知识和资源 | 有价值的研究问题及答案 | 经过严谨确认的新结论、独立复现、专家评估 | AutoDiscovery、Kosmos、领域自主实验室 |

此分类是项目使用的操作性框架。T0–T4 不是单调难度等级，也不是科学价值排序。一个开放数学问题可能比复杂实证研究更容易给出确定的形式化验证接口，但求解难度更高。任务允许 Agent 自己提出问题，不等于其提出的每个问题都新颖、有意义或能被验证。

### 1.2 研究对象：模型、Harness、环境

**Model × Harness × Environment × Budget × Evaluator** 共同决定结果。

- Model：基础模型、推理模式、上下文限制、温度。
- Harness：工具、提示、实验状态、工作流、搜索、记忆、调度、验证与终止规则。
- Environment：任务数据、计算资源、外部 APIs、实验环境、隔离边界。
- Budget：LLM token、API、实验调用、CPU/GPU 时间、墙钟时间。
- Evaluator：最终任务结果、过程质量、证据支持、统计有效性、科研新颖性。

模型的能力已经显著提高，原生 coding agent 可能直接完成很多科研任务。恰恰因此，Harness 改进必须在相同模型、相同功能和可比成本下证明额外价值。官方排行榜上的模型+Harness 组合通常不能直接归因到某一模块。

## 2. 方法地图总览

```mermaid
flowchart TD
    Q[研究方向与问题] --> L[文献和知识检索]
    L --> H[假设和竞争解释]
    H --> D[实验设计与资源分配]
    D --> X[代码实现与实验执行]
    X --> E[数据分析与证据]
    E --> U[更新假设 / 机制 / 计划]
    U --> H
    U --> D
    E --> V[复现、反证、统计确认]
    V --> R[结论与报告]
    V --> U
    M[长期记忆与科研状态] --- L
    M --- H
    M --- E
    B[预算与搜索策略] --- D
    B --- X
    B --- V
    O[轨迹监控与干预] --- D
    O --- X
    O --- E
    R --> N[新研究问题]
    N --> Q
```

核心不是固定顺序，而是区分三种循环：

1. **科研内部循环：** 解释数据、提出假设、选择实验、更新认识。
2. **执行内部循环：** 编程、运行、反馈、修复、优化。
3. **跨任务外部循环：** 分析历史轨迹、归纳失败、改动 Harness、在未见任务验证改进。

如果把全部优化都压成一条模型调用链，很难判断收益究竟来自科研推理、执行可靠性还是更多计算。

## 3. 方法族谱与研究设计空间

所有文献索引指向第 10 节；“可比较的开放问题”是我们的研究问题候选，而非文献原作者宣称的空白。

| 方法族 | 代表工作 | 主要研究操作 | 常见基线 | 可比较的开放问题 |
|---|---|---|---|---|
| A 自主选题与文献 | SciMON [1]、LLM ideation [2]、AutoDiscovery [3] | 检索与新颖性对照、数据惊奇度 | 直接提示、普通 RAG、随机候选 | 可行性、科学意义、真实新颖性是否能联合优化 |
| B 假设和知识状态 | HEP [4]、Contrastive Discovery [5]、HypoBench [6]、DiscoPER [7] | 显式假设、竞争解释、证据更新、反思 | 自由笔记、单假设、隐式规划 | 假设集合是否覆盖真正机制，状态结构是否有净收益 |
| C 实验设计与主动探索 | BoxingGym [8]、Model Discovery Agent [9]、LLM-AutoSciLab [10]、LLM-IDEA [11]、Causal Discovery Bench [12] | 选择干预、数据获取、信息增益、机制可辨识性 | 随机、网格、Latin hypercube、统计设计、BO | 长期计划、开放式实验生成、混杂识别、停止条件 |
| D 可执行候选搜索 | AIDE [13]、AI Scientist v2 [14]、AlphaEvolve [15] | 树搜索、演化、修复、选择候选 | 原生 agent 单轨、best-of-N、随机/贪心 | 何时探索新分支、何时继续改进、如何避免评估器漏洞 |
| E 通用科研系统 | AI Scientist v1 [16]、Agent Laboratory [17]、v3 [18]、Co-Scientist [19] | 端到端角色分工、元控制、分阶段 rubric、代理协作 | 同模型原生 coding agent | 在复杂任务中编排的收益与固定流程开销各是多少 |
| F 证据与结论形成 | ReAgent [20]、ABE-Ralph [21]、Artifact-centered Observability [22]、TruthInsightBench [23] | 数据/代码/产物对应、独立重算、支持或反驳 claim | 文本 judge、自评、人工核对 | 证据独立性、方法忠实性、弱证据和漏报如何量化 |
| G 科研确认与反证 | CriticAL [24]、POPPER [25]、Audited Discovery [26]、EvidenceTree [27] | 统计量构造、序贯证伪、留出检验、错误率控制 | p 值阈值、固定复核、无审计 | 结论覆盖、错误风险、发现产量与有限资源的权衡 |
| H 长期科研记忆 | Kosmos [28]、EvoScientist [29]、DiscoPER [7] | 共享世界模型、研究日志、经验蒸馏、历史发现组织 | 无记忆、原始历史、摘要、知识包 | 负结果是否防止重复，知识迁移是否误导新任务 |
| I 轨迹诊断与自主干预 | AgentRx [30]、ProbeAgent [31]、LivePlan [32]、Beyond Accuracy [33] | 局部故障定位、受控 probe、在线检测与指导 | 无干预、定期反思、人工标注 | 科研推理错误与工具故障可否被区分、何时介入最有效 |
| J 预算与验证调度 | BATS [34]、VerifiAgent [35]、BMA-GAI [36]、SPLIT [37]、Meta-Verification [38]、ProbeAudit [39] | 预算跟踪、自适应采样、选择验证动作、停止、检验决策质量 | 固定清单、均匀或随机、原生 agent、best-of-N | 如何在非标量目标中度量一项实验的科学价值 |
| K Harness 自动优化 | Meta-Harness [40] | 历史源码、分数、轨迹驱动的外层搜索 | 手写 Harness、提示优化 | 发现的行为策略能否跨模型和独立科学任务泛化 |
| L 经典科学计算和统计 | Active Testing [41]、Adaptive MT [42]、Specification Curve [43]、KG [44]、Reusable Holdout [45]、online e-values [46] | 高效估计、敏感性检验、价值信息、序贯有效性 | 非自适应统计与测试方法 | 将这些可验证工具用于 Agent 提议的开放科研程序 |

### A. 自主选题、文献与知识

SciMON 的关键机制是从已有论文检索启发并主动比较新颖性；LLM ideation 的人类盲评研究发现，点子可能获得较高新颖性评价，但可行性和后续执行必须单独验证。[1][2] AutoDiscovery 进一步不依赖给定研究问题，以贝叶斯惊奇度寻找值得研究的数据模式。[3]

**设计轴：** 目标给定或自提；数据驱动或文献驱动；新颖性、可行性、重要性、可验证性之间如何选择；检索结果是否可以成为提交结论的合法证据。

**低成本试验：** 同一数据或课题生成研究问题，使用隐藏可执行指标或已知待发现规律验证一部分，专家只评科学意义及研究可行性。固定访问文献范围，避免 benchmark 原文答案泄漏。当前不建议将无校验的 LLM 点子评分作为主指标。

### B. 假设管理及科学推理

HEP 将生成、测试、证据和信念更新变成可审计操作。[4] Contrastive Discovery 显式保留互斥、穷尽的解释集合，使用同一次实验证据对多个解释更新信念；其研究报告在相同实验预算下解决更多问题。[5] HypoBench 用真实与合成任务评价可用性、泛化及真值假设恢复。[6] DiscoPER 则对已有发现做周期性二阶反思，重新寻找尚未探索的问题与混杂因素。[7]

**设计轴：** 单假设 vs 竞争解释；自然语言 vs 可计算模型；先验分数和置信度 vs 外部统计证据；总结全部历史 vs 显式保留矛盾信息；允许假设被否定、修订或暂时不能判定。

**重要边界：** Agent 的主观置信度不等价于校准后的概率。EDB-Bio [47] 用实验结果序列测量模型的证据敏感性与校准，提示应单独验证模型的信念更新质量。缺少真值的真实问题不可用简单字符串匹配决定科学正确性。

### C. 实验设计、机制学习、可辨识性

BoxingGym 在生成模型中进行交互实验，使用 EIG 衡量实验信息量，也评价预测与解释能力。[8] Model Discovery Agent 将 LLM 与贝叶斯实验设计结合。[9] LLM-AutoSciLab 将假设、干预和机制更新置于反馈循环。[10] LLM-IDEA 讨论观测设计不足造成的不可辨识与能力不足之间的区别。[11] Causal Discovery Bench 在结构方程、干预成本与隐藏真值下分解实验规划能力；论文报告对部分模型限制单次调用购买规模后行为发生改善，但资源增大与正确实验设计并不等价。[12]

**设计轴：** 固定实验菜单 vs Agent 自由生成；局部信息增益 vs 多步价值；实验成本、噪声、可辨识性和统计功效；固定领域先验 vs 自主扩展模型类。

**经典工具：** Bayesian experimental design、Expected Information Gain、Knowledge Gradient、optimal design、active learning、纯探索 bandit、multi-fidelity BO。EIG 最大化不确定性减少，决策价值关注是否改变最终最优决策，BO 通常优化已定义目标；三者适用条件与目标不同。对开域科研没有明确可计算后验时，需要先验证代理量是否有意义，不能只套公式。

### D. 候选搜索与实验优化

AIDE 从 ML 工程任务的代码搜索出发；v2 将树搜索用于科研程序探索；AlphaEvolve 通过自动评估与进化保留高质量候选。[13-15] 在有明确评分器、数学约束或可靠模拟器的问题中，结构化搜索具有很强的吸引力。它们的成功并不直接证明能够完成开放式科学解释。

**设计轴：** 生成多个独立方案、树搜索、蒙特卡洛策略、遗传演化、错因驱动变异；只按标量评分选优或兼顾多目标、候选多样性、机制覆盖；局部 debug 和全局重新设计之间分配资源。

**低成本试验：** 对相同小型 CPU 任务保存每个候选程序、父节点、修复类型、收益和预算；固定分支总资源，对比单轨与多轨。不能仅统计“文本方案是否重复”，应通过代码、实验配置、执行结果确认是否存在实质变化。

### E. 科研系统和通用 Agent 编排

- AI Scientist v1：以模板约束科学实验的端到端流程。[16]
- Agent Laboratory：协作式研究助手，整合文献、实验和报告。[17]
- AI Scientist v2：模板依赖降低，代理树搜索拓展研究路径。[14]
- AI Scientist v3 / The Agentic Scientist：以 coding agents 完成多阶段工作，元控制器管理任务、并行调查及 rubric 自验证；官方消融报告编排层存在作用。[18]
- Co-Scientist：多 Agent 生成、评审与进化研究假设，包含现实科研合作验证。[19]
- Kosmos：用结构化世界模型协调分析、文献与假设，面对更长科研时序。[28]

因此必须保留“原生模型+最小可执行代理”和“原生生产级 coding agent”两种强对照以及 v3。它们的工具、可读文档、可访问数据、模型都应公平。没有必要先重写整个基础 Agent。Heliades 继续作为科研能力组件与实验平台。

### F. 证据、方法忠实性与可追溯性

让代码正常运行只证明软件层的一部分要求。在科研层还需要检查方法实现是否与声称的机制对应、baseline 是否公平、统计量是否来自真正运行、结果是否有独立证据。

ReAgent 将论文 claim 转成结构，再动态运行和静态检查仓库。[20] ABE-Ralph 约束方法与评估协议，报告发现缩小预算、oracle 替代等方法失真问题。[21] Artifact-centered Observability 提议以 claim 和对应证据为中心的可移植产物谱系。[22] TruthInsightBench 使用产物支持的维度评价 Agent 自主形成的结论。[23]

**层次区分：**
- 可执行性：能否完成，有没有 runtime error。
- 方法忠实性：运行方法是否真的是报告的方法。
- 数字一致性：统计值能否从原始实验重新算出。
- 结论支持：统计量是否足以支持命题。
- 科学有效性：是否有混杂、选择偏差、数据泄漏及可泛化范围。
- 科学价值：结论的新颖性、重要性和启发性。

可复用实验数据架构建议：`task → hypothesis/claim → experiment_spec → run_id → raw_artifact → derived_metric → claim_revision → report`。所有失败、负结果与不确定状态保留。对证据不足的结论不能仅靠 Judge 补齐。无需把该数据结构本身作为创新主张，首先作为可观测基础设施。

### G. 统计确认、复核和证伪

| 工作 | 决策单位 | 验证方法 | 主要边界 |
|---|---|---|---|
| CriticAL [24] | 一个模型的预测失配 | LLM 提议统计量，统计检验校验批判 | 不保证覆盖所有失配 |
| POPPER（ICML 2025）[25] | 一个给定的自然语言假设及可测子假设 | 设计/执行 agents，序贯 p→e 值与停止判断 | 依赖每个检验的适当有效性及逻辑蕴含 |
| Audited Discovery（2026.12 预印本）[26] | Agent 探索所得的一组 claims | 事前注册后使用隔离数据，多重检验控制 FDR | 审计有效性依赖统计假设；留出成本影响功效 |
| EvidenceTree（2026.12 预印本）[27] | 持续提出的 claims、复核与误差预算 | MCP 类型契约、先冻结检验、隔离 provider、e-process、可重放账本 | 编译器不能证明科学假设或 provider 声明真实 |
| ExperiGen / DiscoPER [48][7] | 自主探索的统计关系或发现 | 生成、实验、修改及再次检验 | 需独立确认、多重检验与科学意义评估 |

Audited Discovery 在论文的五种系统中观察到原始报告 FDR 18–66%，隔离审计后观察值不高于 1.3%。这是其特定实验结果，并非任意领域的普遍保证。[26] 其作者明确指出留出数据不向 Agent 反馈、统计有效性无法替代科学重要性等边界。

**必须区分：** 实验重复的计算预算、可反复访问数据的信息泄漏预算以及统计显著性/错误率预算。复用同一 holdout 再据此调参，原来独立确认的性质会消失。对无真值的确定性科学软件，可以使用 metamorphic tests 或机制约束，但也不能直接把敏感性变化判定为原结论错误。

### H. 长期记忆、研究状态与知识迁移

Kosmos 用研究世界模型组织跨轮并行证据；EvoScientist 将成功与失败经验分为 ideation / experimentation 持久记忆。[28][29] DiscoPER 把已经获得的结论作为新的研究数据，分析知识结构。[7]

**设计轴：**
- episodic memory：一段具体实验的过程与结果。
- semantic memory：领域事实、一般方法、知识包。
- procedural memory：如何运行、修复和验证。
- hypothesis/evidence memory：尚待验证的命题、已支持/反驳证据及适用范围。

与 Sci-MLE 的 P02、hist、know、hist+know 可以共享数据格式、轨迹查看工具与标注规范。要单独排除“先前轨迹包含目标答案”“重复引导”“负例误记”等混杂。

### I. 轨迹失效诊断与在线干预

AgentRx 通过基于约束的证据核验定位关键失败步骤；ProbeAgent 通过可执行的新任务测试怀疑的失效原因；LivePlan 将低成本规则监控与按需 LLM 指导分开，在软件任务上报告收益；Beyond Accuracy 将科研轨迹拆成信念更新、假设区分、辨别性设计、干预预测四类能力。[30-33]

**标注建议（不预选创新）：**
- operational：依赖安装、超时、预算代理、API、路径、执行故障。
- execution：候选实现错误、数据处理错误、代码与方案不符。
- epistemic：实验无法区分假设、证据遗漏、错误推断、未经验证的结论。
- strategy：冗余、停滞、过早停止、路径选择、资源分配。

不要从同一个失败结果同时猜测多个因果错误。必须记录具体工具、源码 diff、输入输出、直接证据、所怀疑的原因与可区分它们的重放/对照。故障分类应有不可判定选项。通过人工盲标、标注协议版本、分歧仲裁与一致性报告建立可信度；LLM 标注先用于筛查，不能自动视为真值。对成功轨迹也抽样，衡量干预的副作用。

### J. 预算分配与适应性验证

| 工作 | 单位 | 策略或目标 | 与 Heliades 关系 |
|---|---|---|---|
| BATS [34] | Agent 工具调用与检索分支 | 跟踪预算，动态调整探索/验证 | 已有通用预算意识和自适应规划 |
| VerifiAgent [35] | 回答、推理路径 | 元检查和按推理类型调用验证工具 | 已有按需选择 verifier |
| BMA-GAI [36] | 候选答案×验证属性 | 成本感知分配与 anytime-valid certification | 数学建模非常接近宽泛的“验证资源分配” |
| SPLIT [37] | 模型/生成候选/不完美验证器 | 用小样本拟合相关误差并优化生成验证分配 | 需要对 judge 误差与计算分配建模 |
| Meta-Verification [38] | 固定候选集及验证动作 | 预算约束下生成实例特定验证流程 | 直接相邻工作，投稿镜像摘要，正文未取得 |
| ProbeAudit [39] | 科研 Agent 的实验选择决策 | 匹配随机种子、置信界、成本对照审计 | 不仅评估结果，也核验实验选择得分是否可信 |

以及 Active Testing [41] 用主动样本选择减少模型评价成本、纠正采样偏差，Adaptive MT [42] 学习选择能暴露错误的变形关系，Specification Curve Analysis [43] 评价分析规格敏感性。因此“预算约束 + 自适应 + 验证 + 科研”作为宽标题，重叠已经很高。Meta-Verification 处于投稿阶段（公开摘要与评审镜像已见；OpenReview 原文访问受限），不可引用为定论。现在仅把这些工作列入并行比较。

### K. Harness 外层优化

Meta-Harness 利用文件系统中历史候选源码、结果与完整轨迹，让 coding agent 自己提出并测试下一版 Harness。[40] 这类方法把“如何改 Agent”变为可计算搜索问题。

**风险：** 反复读取测试集轨迹并按测试成绩修改 Harness，本质是测试集过拟合。需要 task-disjoint 的开发与最终评估集合。试验小规模可以人工读轨迹产生设计，后续才把改进自动化。

---

## 4. Benchmark 地图：把科研能力和测量对象对齐

| Benchmark | Task level / 主要测量 | 评估重点 | CPU-first 判断 | 路线角色 |
|---|---|---|---|---|
| FIRE-Bench / QuestBench [49] | T2 全流程结论再发现 | 主张级 P/R/F1、实验支持 | QuestBench 数据分析可 CPU；原协议需历史模型/API与独立 judge | 主线候选、正式复现 |
| DiscoveryBench [50] | T2 提供数据、发现指定关系 | 结构化发现目标、关联及子项 | 表格任务通常适合 CPU，需逐题确认 | 独立实证任务 |
| HypoBench [6] | 假设生成、数据发现 | 隐藏真值恢复、预测泛化 | 表格/文本部分可能 CPU，模型推理成本独立 | 假设生成子能力 |
| BoxingGym [8] | T3 科学交互和生成模型发现 | EIG、预测误差、解释迁移 | 小概率模型可 CPU；部分推断/计算较重 | 主动实验设计 |
| Science-Gym [51] | T3 模拟行为、方程发现 | 回报、拟合与结构恢复 | 物理/流行病小模拟候选；实际依赖和单步耗时需实测 | 低成本交互与符号回归 |
| Causal Discovery Bench [12] | T3 隐藏 DAG 与干预设计 | 结构/效应恢复、预算、实验质量 | 结构方程仿真理论上适合 CPU，运行依赖待验证 | 资源与辨别性实验 |
| ActiveSciBench [10] | T3 酶动力学、基因调控机制 | 闭环机制恢复、有限实验 | 小模型候选，逐题核查模拟器成本 | 跨域主动发现 |
| EurekaBench [52] | T3 跨学科长时域机制发现 | 约束、预测、机制所支持洞见 | 26 任务异质，需逐个 profiling；不能全标 CPU | 后期科学机制评价 |
| NatureBench [53] | T1 MLE 及已发表任务 performance | Match/Surpass-SOTA、隐藏测试 | 以 CPU 条目为准，科学领域可能重计算 | 与 Sci-MLE 共用 |
| TruthInsightBench [23] | T4 数据开放发现 | 产物支持的多维 claim 成熟度 | 数据/任务决定，judge 成本待测 | 自主结论质量 |
| Terminal-Bench-Science [54] | T0–T3 专家科研工作流 | 任务专属可执行评分 | 容器与资源规格逐个核对 | 通用科研执行 |
| Playground/ASC-60 [55] | T0–T3 多种科研验证接口 | 格式到隐藏输入和形式化验证 | CPU/GPU 混合，逐题核查 | 检验评分器深度 |
| Formal Conjectures [56] | 数学证明与开放猜想 | Lean 4 可验证证明 | 证明检查通常 CPU，求解可昂贵 | 独立的 AI4Math 支线 |

CPU-first 判断是待验证的工程筛选，不是逐题实际耗时测量。Benchmark 的总体 SOTA 不宜混排，因为模型版本、训练污染、工具能力、预算、评分尺度和任务难度不一致。有些基准排行榜显示的是某个 model+harness 组合，需同模型消融才能识别科学控制机制的贡献。

### 4.1 验证层次

1. 契约有效：文件、schema、数值范围。
2. 可执行：候选程序能运行。
3. 数据和方法忠实：执行符合真实实验设置，保留原始输出。
4. 独立计算：指标可由 evaluator 重新生成。
5. 隐藏数据/环境：复现能力、机制预测或效应反事实。
6. 严格推导：形式化证明、确定性 oracle。
7. 科学意义：人类专家、独立复现、与已有文献比较。

这些是不同证据类型，不保证按编号单调地覆盖其他维度。例如形式化证明能保证某个形式命题在公理下成立，但不能保证它准确形式化现实科学问题。Playground 的六级机制分层 [55] 是该维度的相关先例，我们把方法忠实和科学意义作为独立考察内容。

## 5. 与现有 Heliades/Sci-MLE 工作衔接

### 5.1 目前可靠的事实

- R02：同样的 12 条 QuestBench 冻结观测，原生 OpenCode 完成确定性评分；v3 在 idea 阶段超时。
- R03：放宽 v3 的阶段和代理预算上限后，v3 完成 official investigation。原生 57 秒、8 次模型调用、估算 RMB 0.018；v3 重跑 259 秒、33 次调用、估算 RMB 0.081，两个候选均通过 10/10 诊断评分。
- 两组实现的是给定观测的聚合报告，评分器仅检查分组计数、比较方向和结论存在，不是官方 FIRE claim F1，也不足以衡量探究实验设计。两组实际预算和运行次数不同。
- R03 另在 12 题上实施原序重复与倒序：原序两次选择完全相同，倒序 4 个选择变化、3 个正确性变化。另取 36 题构造 9 小组，Margin 策略发现 2 个结论变化，随机选择期望 1.33；未发现唯一严格反转。选项扰动是敏感性信号，不自动证明原始结论为假。
- 本地实验数据没有评估完整的序贯科学推理，不能由它们收敛到某一种验证机制。
- R03 估算增量花费约 0.111 元，按用户先前提供 12.24 元余额推算约 12.13 元尚可支配，未核对实时平台账单。

### 5.2 可共用基础设施

| 共用组件 | Sci-MLE 使用 | Heliades 使用 |
|---|---|---|
| BenchmarkAdapter | task/score/constraints | task/claim/experiment/hidden oracle |
| AgentAdapter | mini-SWE/OpenCode 等 | 原生 coding agent、v3 等 |
| 预算与资源计量 | 训练与推理 | 实验调用、分析推理、验证 |
| 事件轨迹 | 候选实现、训练、评分 | 假设、实验设计、观测、推断 |
| 证据产物保留 | 已跑程序与 score | 同时保留数据、负结果、结论版本 |
| 标注与评估 | 性能停滞、方法重复、实现差异 | 另外考虑辨别性、证据链和科研有效性 |

两项目不必统一科研目标。MLE 更重优化目标、训练泛化和搜索效率；自主科研更重可被检验的解释、结论的真实可靠性、探索的科学价值。共享 API 与数据格式，保持 evaluator 各自独立。

## 6. 总体 Roadmap（先建立能力，再收敛科学问题）

| 阶段 | 核心工作 | 产出及验收口径 | 当前状态 |
|---|---|---|---|
| P0 方法地图 / 研究定位 | 调查领域、方法与 benchmark，记录最近相邻文献 | 可更新的文献索引、统一术语、研究问题池 | 本文建立初版 |
| P1 基础设施与评估协议冻结 | 任务适配、隔离、trace、预算、错误分类、实验 manifest | 同一程序可确定性再评；资源耗尽与模型失败能区分；秘密不进入日志 | R02/R03 具备基础，正式协议仍待补 |
| P2 Baseline 复现 | 原生最小和生产级 coding agent，v3；原始 FIRE 协议可行部分 | 每臂至少一次完整运行；适配与官方成绩分开记录；公平输入和成本 | 已完成适配 smoke，未正式复现 FIRE |
| P3 扩展小规模任务覆盖 | 主线 T2 + 交互 T3 + T1/形式化作为对照 | 至少两种测量对象与多种失败样例；确定性 scorer 或盲评 | 待执行 |
| P4 轨迹观测与失效分析 | 成功/失败都标注，重放并构造诊断任务 | 直接证据、因果候选、可执行 probe、标注一致性 | R03 提供零星观察 |
| P5 并行探索方法族 | 选题/假设、实验搜索、证据验证、记忆、干预、预算等做低成本最小试验 | 各族拥有已知简单基线、正负结果、成本与可解释观察 | 待建立 |
| P6 收敛候选机制 | 独立 dev 任务做小样本对照与最小消融，复查最新文献 | 可证伪研究假设；在至少两个任务/种子上观察同类效应；能击败对应简单基线 | 尚未立题 |
| P7 正式实验与泛化 | 预先冻结协议，匹配预算，跨任务/模型/Harness、外部有效性 | 独立 test，无人为挑选结果，报告不确定性、失败与成本 | 暂缓 |
| P8 结论和科学验证 | 机制解释、定量统计、复现包、论文 | claim 对应实验，局限明确，能独立重放 | 尚未开始 |
| P9 回到 Heliades 真实应用 | 将经过验证的组件迁移到太阳物理/数学等 | 领域专家验收，明确真实数据与开放科学价值 | 长期阶段 |

编号用于总体路线，不要求每阶段严格串行。新文献研究可与基线复现、轨迹分析并行推进，真正的正式实验应尽量锁定测试协议。

### 6.1 第一阶段的实际执行顺序

1. **R04：从冻结分析任务进入真实可交互任务。** 首先用 CPU/已有 API 小样本跑通 QuestBench 主线较完整研究协议，明确原始依赖不足时的替换版本；Agent 自主选择样本、探测与分析，评分器不向 Agent 泄漏参考结论。然后对 Causal Discovery Bench 或 Science-Gym 的一个小仿真任务做无付费依赖 profiling。保留两个不同任务形态。
2. **R05：可靠 baseline 轨迹小集。** 同一任务和模型的原生 Coding Agent 与 v3 采用统一预算定义、隔离和 evaluator。使用有限随机种子，保存实际请求、实验动作与 CPU 时间。先用 2–3 组观测识别是否存在可分析的失败，而不是追求 benchmark 覆盖率。
3. **R06：建立观测与诊断任务。** 根据真实轨迹挑重复且直接影响任务目标的缺陷。编写可执行 probe 区分工具问题、预算问题、策略问题和科研证据问题。记录成功轨迹作为 negative controls（未发生所标注缺陷）。
4. **R07：平行小机制实验。** 至少两类不同方法的极简原型，保持原生 Agent 强对照和提示-only baseline。根据观察再决定是否测试额外机制。不同原型可基于同一实验观测或模拟器进行离线比较。
5. **R08 及以后：决策门。** 只有真实失效、临近先行研究、量化收益和资源可行性都得到系统证据后，才选定论文创新点。未显示收益的方法无需强行保留。

### 6.2 实验预算（规划，未动用）

上一轮估计剩余约 12.13 元。先保留总预算上限，费用由实际 usage ledger核算；以下为阶段上限建议，不是实验的已知成本预测。

| 阶段 | 建议上限（元） | 目的 |
|---|---:|---|
| 正式协议与 CPU 任务试跑 | 1.50 | 可复用任务、避免环境浪费 |
| Baseline 小样本与轨迹 | 2.00 | 获得稳定证据与主要失效类型 |
| 诊断 probe 与并行方法初筛 | 2.50 | 复用离线数据，受控验证 |
| 候选方法小规模对照 | 2.50 | 对照和消融，是否值得扩大 |
| 独立任务、其他模型或 Harness | 2.00 | 初步泛化；如需额外模型凭据再规划 |
| 机动 | 1.63 | 失败、成本波动、补测 |
| 合计 | 12.13 | 不因预算尚有而强行消耗 |

真实 GPU、大模型 judge 或高耗时外部实验不包含在估算。先用 CPU/本地统计做所有可免费获得的证据。

## 7. 并行研究问题池（不评定论文优先级）

| 路线 | 要验证的科学问题 | 最简单的实验 | 必须比较的已有工作或策略 |
|---|---|---|---|
| I 自主选题 | Agent 能否主动找到真正有价值且可测的研究问题？ | 在隐藏规律数据中选择问题并验证 | AutoDiscovery、SciMON、随机、原生 |
| II 假设演化 | 显式竞争解释是否减少单一假设固着？ | 对同一反证重新生成、排序和更新解释 | HEP、Contrastive Discovery、普通笔记 |
| III 实验设计 | Agent 能否选择比随机/经验规则更能区分机制的干预？ | 隐藏机制的小仿真，有限干预 | EIG、BO、ActiveSciBench、Causal Discovery Bench |
| IV 科研搜索 | 分支扩张何时优于单轨迭代？ | 同样候选次数/成本的代码搜索 | AIDE、v2、AlphaEvolve、best-of-N |
| V 证据一致性 | 结论是否由正确方法与实际产物支持？ | 人为注入已知的实现/数据/引用缺陷 | ReAgent、ABE-Ralph、直接重算 |
| VI 科研确认 | 可靠性和发现产量如何共同改善？ | 已知真假混合的候选 claims，保留验收数据 | POPPER、Audited Discovery、EvidenceTree |
| VII 长期记忆 | 怎样转移失败经验而不造成答案泄漏或路径固化？ | 共享主题但独立任务的历史/知识包干预 | EvoScientist、Kosmos、Sci-MLE hist/know |
| VIII 在线干预 | 是否可预测错误并选择有净收益的干预？ | 在历史 failure step 上触发/不触发，重放新任务 | AgentRx、ProbeAgent、LivePlan、周期性反思 |
| IX 资源分配 | 如何平衡思考、采样、实验和检查？ | 匹配真实成本的离线 replay 与在线小验证 | BATS、BMA-GAI、SPLIT、传统 VOI、随机 |
| X Harness 学习 | Harness 能否由历史经验自动改进？ | 开发任务的历史轨迹→优化→全新任务 | Meta-Harness、人工改进、提示优化 |
| XI AI4Math / 可验证发现 | 数学任务上搜索、证据与形式化可检查性是否带来不同的规律？ | 小型 Lean/确定性算法任务 | Formal Conjectures、AlphaEvolve、普通 coding agent |
| XII 现实领域迁移 | 对真实太阳物理的复杂数据解释能否保持研究可靠性？ | 先做独立可复核的观测指标/同步数据 pilot | 非 Agent 领域方法、领域专家、原生 Agent |

所有候选方向都列入研究地图，暂时不以“发表概率”人为排序。可用性排序只用于工程工作：能运行、能验证、能追踪、成本可控的先进行。论文创新点由 P4–P6 的结果决定。

## 8. 通用评估体系和实验模板

### 8.1 主要指标（按任务选择）

| 指标 | 适用 |
|---|---|
| 完成率、候选评分、FIRE claim F1、机制恢复 | 任务最终成果 |
| 证据支持率、结论 precision/recall、误报及漏报 | 科学发现质量 |
| 真发现 yield、FDR/功效（满足统计假设时） | 开放式多假设发现 |
| 预测误差、干预误差、结构恢复、EIG | 科学模型与主动实验 |
| 意外、重复、无效/有区分力的实验、修正次数 | 科研过程诊断 |
| 任务实际成本、token/缓存、科学实验调用、CPU/GPU 及时间 | 效率 |
| 以成本为横轴的质量、可靠性前沿 | 资源约束方法 |
| 跨任务/模型/Harness 效果及置信区间 | 泛化 |

FDR 的定义是多次研究运行中错误报告比例的期望，单个 run 的错误比例是 FDP；不同方法的误报、漏报、弃权都应报告。显著性不等于科研价值，正确性也不等于原创性。对不可验证 claim 用专家独立盲评及证据等级，不允许让 LLM 自己给自己打总分作唯一依据。

### 8.2 实验记录模板

```yaml
experiment_id: Rxx
question: "待验证的科学或工程问题"
protocol_version: "v0.x"
task:
  benchmark: "..."
  task_id: "..."
  snapshot: "hash"
  split: "dev / test"
agent:
  harness: "..."
  commit: "..."
  model: "..."
  settings: "..."
budget:
  input_tokens: "..."
  output_tokens: "..."
  tool_calls: "..."
  experimental_calls: "..."
  wall_time_s: "..."
  actual_api_usage: "..."
  cpuh: "..."
eval:
  primary_metric: "..."
  secondary_metrics: []
  evaluator_snapshot: "..."
  hidden_reference: "host-only"
run:
  seed: "..."
  status: "completed / failed / timeout / blocked"
  artifacts: []
  trajectory: "..."
  limitations: []
```

需要区分预算请求上限和真实用量，拒绝事件必须有单独日志。R02 代理曾按预留而非实际输出扣额度，因此不能把一次 timeout 直接当作科研策略失败。

### 8.3 严谨对照

- 同模型、同输入、同功能工具、同样资源权限、对照不同机制。模型×Harness 的交互效应另做实验。
- 相同最大预算与相同实际成本是两个不同问题。绘制真实成本—质量关系；当可行时做预算匹配重评。
- 任务级划分，开发时使用 dev 样本，不反复依据 test 修改机制；对污染敏感问题隔离论文、reference、judge。
- 先冻结研究问题、候选动作和主要指标，再做试验。失败样本进入记录。
- 原生 Agent、轻量 prompt、朴素统计/随机算法、对应直接相邻方法、完整方法至少区分开。
- 比较采用配对任务/seed；多个题目来自同一任务时不要将子项简单作独立科研任务。小样本探索结果报告具体计数、方差/区间，不夸张宣称有效。
- 离线 replay 合适于冻结动作库与数据；它不能完整代替真实闭环实验，因为干预改变后续轨迹和上下文。

## 9. 近期文献重叠提醒

需要重点精读而暂不立题的直接相关工作：

- 科研假设与反证：HEP、Contrastive Discovery、POPPER。
- 审计与确认：EvidenceTree、Audited Discovery、CriticAL、ReAgent、ABE-Ralph。
- 主动与辨别性：BoxingGym、Model Discovery Agent、LLM-AutoSciLab、Causal Discovery Bench、Beyond Accuracy、ProbeAudit。
- 过程与控制：AgentRx、ProbeAgent、LivePlan、Meta-Harness。
- 预算：BATS、BMA-GAI、SPLIT、Meta-Verification。

其中一些工作非常新，而且已覆盖此前讨论过的宽泛创新概念。“自适应验证”“显式假设”“轨迹干预”“动态科研工作流”“跨 Harness”“统计审计”本身不能构成有说服力的新颖性陈述。未来需要针对特定失效机制、决策约束或实证现象明确差异，并用强对照证明其价值。这里仅建立研究雷达，不提前把后续方向限制在其中某一条。

---

## 10. 文献索引（可点击原文）

以下为有代表性的检索结果，非所有工作的完整书目。编号与上述方法矩阵对应；论文年份按所用版本或首次发表时间。

1. [SciMON: Scientific Inspiration Machines Optimized for Novelty](https://arxiv.org/abs/2305.14259)（2023/ACL 2024）
2. [Can LLMs Generate Novel Research Ideas?](https://proceedings.iclr.cc/paper_files/paper/2025/hash/ea94957d81b1c1caf87ef5319fa6b467-Abstract-Conference.html)（ICLR 2025）
3. [AutoDiscovery: Open-ended Scientific Discovery via Bayesian Surprise](https://papers.neurips.cc/paper_files/paper/2025/hash/23b127521af7ca7a42f5cdb7507be4f2-Abstract-Conference.html)（NeurIPS 2025）
4. [Toward Auditable AI Scientists: A Hypothesis Evolution Protocol for LLM Agents](https://arxiv.org/abs/2607.09195)（2026 预印本）
5. [Contrastive Discovery: Open-Ended Scientific Discovery over Competing Explanations](https://arxiv.org/abs/2611.14514)（2026 预印本）
6. [HypoBench: Towards Systematic and Principled Benchmarking for Hypothesis Generation](https://arxiv.org/abs/2504.11524)（2025）
7. [DiscoPER: Autonomous Scientific Discovery via Iterative Meta-Reflection](https://arxiv.org/abs/2607.01131)（2026 预印本）
8. [BoxingGym: Benchmarking Progress in Automated Experimental Design and Model Discovery](https://arxiv.org/abs/2501.01540)（2025）
9. [Model Discovery Agent: LLM-assisted Bayesian experiment design for data-efficient discovery of mechanistic world models](https://arxiv.org/abs/2608.09696)（2026 预印本）；[Bayesian Model Discovery with Language Models: Closing the Loop between Hypotheses and Experiments](https://arxiv.org/abs/2610.25747)
10. [LLM-AutoSciLab: Closed-Loop Scientific Discovery via Active Experimentation with LLMs](https://scientific-discovery.github.io/llm-autoscilab-project/)（项目页标注 NeurIPS 2026，ActiveSciBench）
11. [LLM-IDEA: Identifiability-Driven Experimental Agent](https://arxiv.org/abs/2610.11253)（2026 预印本）
12. [Causal Discovery Bench: Can LLMs Autonomously Conduct Effective Experiments?](https://arxiv.org/abs/2611.09934)（2026 预印本，[代码](https://github.com/mshen1019/causal-discovery-bench)）
13. [AIDE: AI-Driven Exploration in the Space of Code](https://arxiv.org/abs/2502.13138)（2025，[代码](https://github.com/TheSDEs/aideML)）
14. [The AI Scientist-v2: Workshop-Level Automated Scientific Discovery via Agentic Tree Search](https://arxiv.org/abs/2504.08066)（2025）
15. [AlphaEvolve: A coding agent for scientific and algorithmic discovery](https://arxiv.org/abs/2506.13131)（2025）
16. [The AI Scientist: Towards Fully Automated Open-Ended Scientific Discovery](https://arxiv.org/abs/2408.06292)（2024）
17. [Agent Laboratory: Using LLM Agents as Research Assistants](https://aclanthology.org/2025.findings-emnlp.320/)（EMNLP Findings 2025）
18. [The Agentic Scientist: Orchestrating Coding Agents for Automated Scientific (Co-)Discovery](https://arxiv.org/abs/2610.18933)（2026，[官方项目](https://pub.sakana.ai/agentic-scientist/)，[v3 代码](https://github.com/SakanaAI/AI-Scientist-v3)）
19. [Accelerating scientific discovery with Co-Scientist](https://doi.org/10.1038/s41586-026-10644-y)（Nature 2026；正式全文链接本次访问受限，查阅了可索引的论文片段）
20. [ReAgent: Beyond the Text: Verifying That Agent-Written Papers Are Backed by Their Artifacts](https://arxiv.org/abs/2609.22111)（2026 预印本）
21. [ABE-Ralph: Beyond Execution: Auditing Experimental Fidelity in LLM-Driven Scientific Research](https://arxiv.org/abs/2608.26753)（2026 预印本）
22. [Artifact-centered Claim-aware Observability for Autonomous Scientific Agents](https://arxiv.org/abs/2608.18312)（2026 预印本）
23. [TruthInsightBench: An Evidence-Grounded Benchmark for Automated Evaluation of Open-Ended Scientific Discovery Agents](https://arxiv.org/abs/2609.05079)（2026 预印本）
24. [CriticAL: Critic Automation with Language Models](https://arxiv.org/abs/2411.06590)（2024）
25. [POPPER: Automated Hypothesis Validation with Agentic Sequential Falsifications](https://proceedings.mlr.press/v267/huang25n.html)（ICML 2025，[代码](https://github.com/snap-stanford/POPPER)）
26. [Controlling False Discoveries via Auditing Scientific Agents](https://arxiv.org/abs/2612.23740)（2026-12-15 预印本，[正文](https://arxiv.org/html/2612.23740v1)）
27. [EvidenceTree: An Auditable Confirmation Harness for Adaptive Scientific Agents](https://arxiv.org/abs/2612.02770)（2026-12-01 预印本）
28. [Kosmos: An AI Scientist for Autonomous Discovery](https://arxiv.org/abs/2511.02824)（2025 预印本）
29. [EvoScientist: Towards Multi-Agent Evolving AI Scientists for End-to-End Scientific Discovery](https://arxiv.org/abs/2603.08127)（2026 预印本）
30. [AgentRx: Diagnosing AI Agent Failures from Execution Trajectories](https://arxiv.org/abs/2602.02475)（2026）；延伸：[Where LLM Agents Fail and How They can Learn From Failures](https://arxiv.org/abs/2509.25370)（2025）
31. [ProbeAgent: Principled Diagnosis of Agent Failures in Verifiable Environments](https://arxiv.org/abs/2611.26897)（2026 预印本）
32. [LivePlan: Online Monitoring and Corrective Steering of Programming Agents](https://arxiv.org/abs/2608.06701)（2026 预印本）
33. [Beyond Accuracy: A Diagnostic Benchmark for Hypothesis-Driven Experiment Planning in LLM Agents](https://arxiv.org/abs/2611.29467)（2026 预印本，[项目](https://schwallergroup.github.io/beyond-accuracy/)）
34. [BATS: Budget-Aware Tool-Use Enables Effective Agent Scaling](https://arxiv.org/abs/2511.17006)（2025）
35. [VerifiAgent: a Unified Verification Agent in Language Model Reasoning](https://aclanthology.org/2025.findings-emnlp.891/)（EMNLP Findings 2025）
36. [Test-Time Scaling via Budgeted Multi-Attribute Verification](https://arxiv.org/abs/2609.34322)（2026 预印本）
37. [Sample, Mix, or Verify? Allocating Test-Time Compute under Imperfect Verifiers](https://arxiv.org/abs/2610.23255)（2026 预印本）
38. [Verification as a Policy: Meta-Verification for AI Agents](https://openreview.net/forum?id=nWlFtugR20)（ICLR 2027 审稿中；原文访问受限，仅利用[公开镜像的摘要及评审](https://acceptodds.com/papers/iclr2027-10583)，需后续原文核实）
39. [ProbeAudit: Evaluating the Reliability of Experiment Selection in AI Scientists](https://arxiv.org/abs/2610.01819v2)（2026 预印本 v2）
40. [Meta-Harness: End-to-End Optimization of Model Harnesses](https://arxiv.org/abs/2603.28052)（2026）
41. [Active Testing: Sample-Efficient Model Evaluation](https://proceedings.mlr.press/v139/kossen21a.html)（ICML 2021）
42. [Adaptive Metamorphic Testing with Contextual Bandits](https://arxiv.org/abs/1910.00262)（2019/2020）
43. [Specification curve analysis](https://pubmed.ncbi.nlm.nih.gov/32719546/)（Nature Human Behaviour 2020）
44. [A Knowledge-Gradient Policy for Sequential Information Collection](https://epubs.siam.org/doi/10.1137/070693424)（2008）
45. [The reusable holdout: Preserving validity in adaptive data analysis](https://pubmed.ncbi.nlm.nih.gov/26250683/)（Science 2015）
46. [Online multiple testing with e-values](https://proceedings.mlr.press/v238/xu24a.html)（AISTATS 2024）
47. [Do Language Models Know What Compelling Scientific Evidence Looks Like?](https://arxiv.org/abs/2610.41015)（2026 预印本）
48. [ExperiGen: Accelerating Social Science Research via Agentic Hypothesization and Experimentation](https://arxiv.org/abs/2602.07983)（2026）
49. [FIRE-Bench: Evaluating AI Agents on the Rediscovery of Scientific Insights](https://proceedings.mlr.press/v306/wang26d.html)（ICML 2026，[正文](https://arxiv.org/abs/2602.02905)，[项目](https://firebench.github.io/)）
50. [DiscoveryBench: Towards Data-Driven Discovery with Large Language Models](https://arxiv.org/abs/2407.01725)（2024/ICLR 2025）
51. [Science-Gym: a simple testbed for AI-driven scientific discovery](https://link.springer.com/article/10.1007/s10994-025-06914-x)（Machine Learning 2026）
52. [EurekaBench: Measuring Agentic Ability to Discover New Scientific Insights](https://arxiv.org/abs/2610.00492)（2026 预印本）
53. [NatureBench: Can Coding Agents Match the Published SOTA of Nature-Family Papers?](https://github.com/FrontisAI/NatureBench)（2026）
54. [Terminal-Bench-Science](https://github.com/harbor-framework/terminal-bench-science)（官方仓库）
55. [Playground Platform: Exploring Verification Stacks for Agentic Science in the Wild](https://arxiv.org/abs/2612.10165)（2026-12-07 技术报告，Science60）
56. [Formal Conjectures: An Open and Evolving Benchmark for Verified Discovery in Mathematics](https://arxiv.org/abs/2605.13171)（2026）

**进一步阅读综述：** [From AI for Science to Agentic Science: A Survey on Autonomous Scientific Discovery](https://arxiv.org/abs/2508.14111)；[From Automation to Autonomy: A Survey on Large Language Models in Scientific Discovery](https://arxiv.org/abs/2505.13259)；[Autonomous Research Agents: A Survey of AI Scientists and the Verification Gap](https://arxiv.org/abs/2608.05179)。综述用于补充分类和领域覆盖；具体机制与结论应回查对应原始论文。

### 结论与更新规则

本报告建立了研究空间，而非一篇待发表论文的预设故事。后续每完成一个真实任务，更新 benchmark 验证状态、实际成本与轨迹失效证据；每掌握一项新文献，更新对应方法族的比较对象与边界；每提出一个方法假设，记录独立验证方式和失败标准。最终课题由证据决定。
