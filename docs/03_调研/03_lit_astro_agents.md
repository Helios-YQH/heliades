# 天文域现状与空白：自主望远镜、太阳物理自动化、AI 假设闭环

> 检索日期 2026-11-17｜只读检索（arXiv API、期刊/机构页面、平台官网）｜仅写本文件，未运行 `fetch_paper.py`，未改动其他文件
> 服务对象：JW-SASO 校园节点（150 mm 白光 + 100 mm Hα｜0.7 Å｜0.65″/px｜2–30 s cadence｜无磁场/无光谱）
> 组内坐标：JW-ASTClaw（执行/端侧）、SIDEST（概念闭环）、StarWhisper（多站观测编排）在本文 §1.4、§2.5 中定位
> 自动化分级（本文统一口径）：**L0** 手控 → **L1** 预设序列 → **L2** 规则/优化调度 + 自动触发 → **L3** 学习型决策 → **L4** LLM agent 端到端 → **L5** 科学假设闭环（目前无实例）

---

## 0. 一页结论

1. **夜间天文的观测运维已高度自动化，但天花板是判别式 ML，不是科学推理。** LCO 全网机器人调度（约每 5 min 重规划）、Rubin 特征调度（FBS）、ZTF→ANTARES→BTSbot 的"检测—分类—自动后随"链条都成熟；强化学习调度仍停在仿真与任务规划（Self-Driving Telescopes、aRieL），未进生产。
2. **LLM agent 进观测执行端只有 2025–2026 的三家**：StarWhisper（10 台业余镜、端到端、入选 Stanford《AI Index Report 2026》）、JW-ASTClaw（SFMM 真机上线）、SIDEST（三层概念 + 滤光器温控原型）。三者都停在"规划/执行/评估"，**没有把"科学假设的证伪判定"接进闭环**。
3. **太阳侧自动化"两头强、中间空"**：数据流水线与事件检测强（JSOC/AIA、HEK、Solar Demon），预报强（ML/多模态 LLM、Surya/Arka 基础模型）；但**面向 agent 的日面事件 broker、白天事件驱动的抢占调度、Hα 长期高 cadence 标注数据集**三样都缺。
4. **"AI 提假设 → 小望远镜长期定点 → 验证"在公开文献里没有完整先例。** 最接近的两块拼图是夜天文的 BTSbot（AI 决策→真实后随观测）与生物医学的 AI co-scientist（假设→实验验证）；天文分析侧的 ASTRA/Mephisto 只验证了"分析正确"，没有新观测；太阳物理侧（Hα）检索为零。
5. **我们的差异化不在"再造一个观测 agent"，而在验证段**：预注册判据 + 观测授权 + 证据裁决 + 公开数据回放。§3 的五个切口全部围绕这一段展开。

---

## 1. 自主望远镜与巡天运维：做到什么程度

### 1.1 规则/优化调度层（成熟，L2）

| 系统 | 做了什么 / 自动化程度 | 方法（是否 ML/LLM） | 规模 | 局限 | 链接 |
|---|---|---|---|---|---|
| **LCO**（Las Cumbres） | 全球机器人网络统一调度，全网计划约每 5 min 更新，7×24 无人，夜观日定标，站点本地存计划（断网可续），快门关闭后分钟级归档；**L2** | 优先级 + 约束/启发式优化（官方称 scheduler 为"AI"，但非学习型） | 2 m×2、1 m×9、0.4 m×7，6 站点 | 服务"提交式观测请求"，不做科学价值推理；无白天/Hα 模式 | [lco.global/about](https://lco.global/about/)、[Wikipedia](https://en.wikipedia.org/wiki/Las_Cumbres_Observatory) |
| **Rubin/LSST FBS** | proposal-free 特征驱动调度，可解释、可调、可从中断恢复；Rubin 每晚约 10^7 条 alert；**L2** | 特征 + 贪心 + 前瞻（深度学习不是线上调度器） | 10 年巡天 | 目标是巡天均匀性与时域覆盖，不是"事件价值"；无自然语言接口 | [arXiv:1810.04815](https://arxiv.org/abs/1810.04815)、[arXiv:2606.05285](https://arxiv.org/abs/2606.05285) |
| **ChroTel**（Teide/KIS） | 全日面三通道（Ca II K、Hα、He I 10830）机器人观测 + 自动归算；cadence 可到 1 min；**L2** | 定常序列，无 ML | Hα/CaK ~2″、He I ~3″；首 1.5 年运行验证 | 只产图像，无事件检测/无科学判定 | [ADS 2011A&A...534A.105B](https://ui.adsabs.harvard.edu/abs/2011A%26A...534A.105B) |
| **SOON / ISOON**（美军 Hα patrol） | SOON 现 3 站，每分钟归档活动区强度/面积直方图；ISOON 是数字化原型（Hα + 6302 Å 连续谱）；**L1–L2** | 定常 patrol，阈值/人工 | 3 站、分钟级 | 1980s–2000s 体系，无现代 ML，数据产品老 | [SOON](https://en.wikipedia.org/wiki/Solar_Observing_Optical_Network)、[ISOON 数据论文](https://arxiv.org/abs/1602.07741) |
| **小型镜网络/阵列** | GROWTH-India 0.7 m 机器人（在空效率 >80%）、MEarth、SPECULOOS、ASAS-SN（20×14 cm，全天约每天一遍）、Evryscope、HATPI（900 镜头阵列）；**L2** | 队列 + 自动触发 + 定常巡天 | 全天天区/日 | 以巡天统计与发现为主，不为单站假设服务 | [GROWTH-India](https://arxiv.org/abs/2206.13535)、[ASAS-SN](https://en.wikipedia.org/wiki/ASAS-SN)、[MEarth](https://lweb.cfa.harvard.edu/MEarth/Telescopes.html)、[HATPI](https://indico.skatelescope.org/event/1307/contributions/12054/attachments/11250/20047/Thiele3Dec.pdf) |

**小结**：这一层自动化很成熟，但它是**流程自动化**，不含科学判断。A 若只做到这一层，对项目没有增量。

### 1.2 学习型调度（有论文，没上线）

| 工作 | 做了什么 | 自动化 | 模型 | 规模/数据 | 局限 | 链接 |
|---|---|---|---|---|---|---|
| Self-Driving Telescopes | 把观测调度写成序列决策，DQN 在 Stone Edge Observatory 仿真上学调度 | 研究（L3） | Deep Q-Network | 仿真 | 奖励=可观测的代理指标，科学价值不可观测 | [arXiv:2311.18094](https://arxiv.org/abs/2311.18094) |
| DeepSurveySim | 调度算法的公开仿真基准，反对"人工检查排程" | 基准工具 | 仿真对比 | 巡天仿真 | 只评调度，不含 agent | [arXiv:2312.09092](https://arxiv.org/abs/2312.09092) |
| aRieL（2026） | Ariel 空间望远镜长期调度的 RL 方案 | 研究（L3） | RL | 数百目标 | 空间任务、离线 | [arXiv:2609.38566](https://arxiv.org/abs/2609.38566) |

**结论**：RL 调度"能做但没人敢上线"，根因是奖励函数（科学价值）不可观测、决策不可审计。**对我们的启示：A 不要做全局 RL 调度，做"事件窗内可审计的抢占规则"。**

### 1.3 事件 broker 与"AI 触发观测"（最接近 A 的形态，L2–L3）

| 工作 | 做了什么 / 自动化 | 模型 | 数据规模 | 局限 | 链接 |
|---|---|---|---|---|---|
| **ANTARES**（Matheson+2021） | 处理大规模 alert 流：目录关联、过滤、分诊、溯源；每晚数万新事件 | 目录关联 + 过滤器（含 ML 分类器） | ZTF 流 | 只到"分诊"，不闭环到科学假设 | [AJ 161,107](https://iopscience.iop.org/article/10.3847/1538-3881/abd703) |
| ALeRCE / Fink / Lasair | 同类 broker，ML 分类/异常检测 | 树模型/CNN/主动学习 | ZTF/Rubin | 同上，且夜间光学 | 见 §5 说明 |
| **BTSbot**（ZTF BTS） | 多模态 CNN（图像 + 25 维特征）替代人工扫描，**自动识别并自动申请光谱后随**；复现测试集中全部亮暂现源，与人工扫描者相当 | CNN | 5 年 BTS 扫描工作量 | 决策是"分类"不是"假设"；夜间；后随资源需预授权 | [arXiv:2307.07618](https://arxiv.org/abs/2307.07618)、[arXiv:2401.15167](https://arxiv.org/abs/2401.15167) |
| **AEON / GOATS** | NOIRLab 的 LSST 事件后随网络（4 m 级、ToO 队列、免提案）；2026 年软件基础设施升级为 GOATS | 队列 + 触发 | Rubin alert 流 | 基础设施层，无科学推理 | [AEON](https://noirlab.edu/science/index.php/observing-noirlab/observing-ctio/observing-soar/aeon)、[arXiv:2606.28645](https://arxiv.org/abs/2606.28645) |

**对我们的启示**：BTSbot 证明"AI 决策 → 真实望远镜观测"可行且能发好期刊；但它止步于"是什么"，没走到"为什么/会怎样"。

### 1.4 LLM / Agent 进场（2025–2026，全部在观测侧）

| 工作 | 做了什么 | 自动化 | 模型 | 数据/规模 | 局限 | 链接 |
|---|---|---|---|---|---|---|
| **StarWhisper Telescope**（2025，组外最相关） | LLM + 专用函数调用 + 模块化工作流：生成站点观测列表、实时图像分析、暂现源触发后随；近邻星系超新星巡天 | **L4（观测编排）** | LLM（底座未在摘要中披露）+ 函数调用 | 10 台望远镜网络；公开巡天数据出 8 个极早期 SN 候选，2 个获后随 | 无假设生成/证伪；业余镜网络；科学产出="候选+后随" | [arXiv:2412.06412](https://arxiv.org/abs/2412.06412)、[DOI](https://doi.org/10.1038/s44172-025-00520-4)、[NAOC/UCAS 报道](https://astro.ucas.ac.cn/index.php/cn/home/2016-03-17-03-00-29/896-ai-index-report-2026) |
| **JW-ASTClaw**（组内，在投 RAA） | MCP + 感知-决策-执行三层多智能体：Seeing/Cloud/Sunspot&Flare 三感知 + 观测控制 MCP + Reasoning Engine；部署于 SFMM（子午工程二期），有真实观测验证 | **L4（执行侧）** | LLM + MCP | 单台 SFMM | 无科学假设与判定；单镜单站 | [arXiv:2607.13549](https://arxiv.org/abs/2607.13549)、[Zenodo 23417657](https://zenodo.org/records/23417657) |
| **SIDEST**（组内） | 科学意图论证 → 观测具现 → 评估演化，三层闭环概念；原型只做了双折射滤光器精密温控 | L3 概念 | LLM/具身智能 | 温控原型 | 未做真实观测闭环 | [arXiv:2607.13533](https://arxiv.org/abs/2607.13533) |
| AstroReview（2025-12） | LLM 多智能体做观测提案评审（新颖性/可行性/元评审），任务隔离 + 推理链 | 语言层 | 多 agent | 提案数据集 | 只评审，不观测 | [arXiv:2512.24754](https://arxiv.org/abs/2512.24754) |
| Bot Spectroscopist（2026-10） | 人监督的多 agent 团队做恒星光谱研究（Grok Bot）：编排/数值/数据/文献/图/写作分工 | 语言+分析层 | 多 agent | 21,657 条合成光谱测试 | 案例研究，无观测 | [arXiv:2610.05424](https://arxiv.org/abs/2610.05424) |

**位置判断**：组内 ASTClaw/SIDEST 占"执行/概念"格，StarWhisper 占"多站观测编排"格；**"假设验证"格无人占**。

### 1.5 成熟度总表（回答"哪些规则、哪些 ML、哪些 LLM"）

| 层级 | 代表 | 方法性质 | 是否上线 |
|---|---|---|---|
| L1 定常 patrol | SOON/ChroTel/ISOON | 规则序列 | 是（历史/在役） |
| L2 优化调度 + broker | LCO、Rubin FBS、ANTARES、AEON/GOATS | 启发式/优化/目录关联 + 判别式 ML | 是 |
| L3 学习型决策 | BTSbot（触发）、RL 调度论文 | CNN / RL | 触发已上线；RL 未上线 |
| L4 LLM 观测 agent | StarWhisper、JW-ASTClaw、SIDEST | LLM + 工具/MCP | 前两者已在真实设备运行 |
| **L5 假设闭环** | **无** | — | **无** |

---

## 2. 太阳物理侧自动化

### 2.1 数据流水线与事件检测（L2，规则+图像处理为主）

| 系统 | 做了什么 | 自动化 | 方法 | 规模 | 局限 | 链接 |
|---|---|---|---|---|---|---|
| SDO/AIA + JSOC | 8 通道、4096²、12 s，自动 pipeline L1→L1.5，近实时 | L2 | 确定性标定流水线 | 日增 ~1.5 TB 量级 | 只产数据，不做科学判断 | [SDO](https://sdo.gsfc.nasa.gov/) |
| **HEK / SDO 特征发现团队** | 自动特征检测 + 事件知识库（耀斑、活动区、日冕洞等），供检索/关联 | L2 | 图像处理 + 分类器模块（如 SPoCA） | SDO 全时段 | 检测器口径分散，无"触发—后随"接口 | [arXiv:1008.1291](https://arxiv.org/abs/1008.1291)、[SPoCA](https://arxiv.org/abs/1208.1483) |
| **Solar Demon**（SIDC） | 2010-05 起对全时段 AIA 数据做实时耀斑/变暗检测（C 级以上），持续建设中 | L2 | 区域增长/阈值 + 图像处理 | 全 AIA 档案 | 只检测，不预测、不调度 | [sidc.be/solardemon](https://sidc.be/solardemon/) |
| GOES/XRS 事件表 | 业务耀斑分级与事件列表 | L2 | 确定性 | 1975– | 软 X 射线，与 Hα 形态不等价 | 作为真值口径见 A2/B2 |

**结论**：检测器有、事件库有，但**没有"订阅→触发→后随"的 agent 接口**（对比夜天文 broker 生态）。这是 G2 的由来。

### 2.2 耀斑预报（最卷的一段）

| 工作 | 做了什么 | 模型 | 数据 | 局限 | 链接 |
|---|---|---|---|---|---|
| 业务对比实验（2017 Nagoya） | 系统比较当时各业务耀斑预报系统 | 各系统 | 多站 | 发现业务系统行为差异大、评估口径不统一 | [arXiv:1907.02909](https://arxiv.org/abs/1907.02909) |
| 2025 综述 | 统计学习 → ML/DL → 多模态大模型的演进，并指出业务可用性差距 | 综述 | — | 结论：性能提升但业务落地有限 | [arXiv:2511.20465](https://arxiv.org/abs/2511.20465) |
| 多模态 DL | 比较色球/日冕 EUV 与 HMI 磁图的预报能力 | CNN 类 | AIA/HMI | 仍是"给活动区→未来 24 h 概率" | [arXiv:2410.16116](https://arxiv.org/abs/2410.16116) |
| **JW-Flare**（2025-11） | 多模态 LLM 做耀斑预报 | 多模态 LLM | SHARP/AIA | 无观测决策 | [arXiv:2511.08970](https://arxiv.org/abs/2511.08970) |
| **LLMFlareNet**（2026-01） | 可解释 LLM 预报 + SHAP，给出业务系统 | LLM | SHARP 两类数据集 | 仍是概率预报 | [arXiv:2601.22811](https://arxiv.org/abs/2601.22811) |
| **Surya**（NASA/IBM） | 首个开源太阳物理基础模型：366M 参数、9 年 ≈218 TB SDO、13 通道；24 h M/X 二分类比基线 +15%；可微调做耀斑预报/太阳风/活动区分割 | Transformer FM | 2010–2019 SDO | 预报/表征，不是 agent | [HuggingFace](https://huggingface.co/nasa-ibm-ai4science/Surya-1.0) |
| Arka（IBM） | SDO 数据上的通用基础模型（Helio Foundation model） | Transformer FM | SDO/AIA | 同上 | [IBM Research](https://research.ibm.com/publications/arka-generalist-foundation-model-on-sdo-data) |

**关键判断**：几乎全部是"给定活动区 → 未来 24 h 概率"，**没有一个是"给定本设备 → 该看什么/何时看/看完怎么判"**。预报越准，越凸显"预报之后没人接"的空档。

### 2.3 Hα 自动化观测（我们最直接的同类）

| 工作 | 做了什么 | 自动化 | 方法 | 数据规模 | 局限 | 链接 |
|---|---|---|---|---|---|---|
| ChroTel | 三通道全日面机器人观测 + 自动归算，cadence 可到 1 min；用同源光谱定标可给 He I ~3–4 km/s 视向速度 | L2 | 定常序列，无 ML | 首 1.5 年运行验证 | 只产图像，无事件判定、无 AI 接口 | [ADS](https://ui.adsabs.harvard.edu/abs/2011A%26A...534A.105B) |
| SOON / ISOON | 美军 Hα patrol：SOON 3 站分钟级直方图；ISOON 数字化原型（Hα + 连续谱） | L1–L2 | 定常 patrol | 数十年 | 无现代 ML，数据产品老 | [SOON](https://en.wikipedia.org/wiki/Solar_Observing_Optical_Network)、[ISOON](https://arxiv.org/abs/1602.07741) |
| KSO / Meudon / 怀柔 / NVST | 公开 Hα 归档（Graz、Meudon、NAOC、云南 1 m） | L1–L2 | 人工/半自动 | 年份跨度长 | **可得性与许可由 A2 队友核查，本报告不重复** | 见 A2 报告 |

**结论**：Hα 自动化 = 定常成像 + 归算；**没有"事件驱动的 Hα 后随/加采样"系统**，也没有面向 AI 的 Hα 事件级标注数据集。

### 2.4 AI4S 天文平台（中国侧）

| 平台 | 做了什么 | 能力 | 对我们的意义 | 链接 |
|---|---|---|---|---|
| **NADC / China-VO** | 2026 年提出"三位一体"AI4S 体系：API + **MCP** 双核数据服务层、云上科研平台、应用生态；实践含 LAMOST 光谱库、**AI 智能体驱动的天关（EP）时域发现**、公众超新星搜寻 | 数据 + MCP 接口 + 算力 | A/B 接数据的现成通道；其 MCP 路线与我们同构 | [NADC 文章](https://nadc.china-vo.org/article/20260408170017) |
| **zero2x**（之江实验室） | 算力·数据·模型·工具一站式 AI4S 平台，托管天文等基础模型（含 OneAstronomy）、oneporous、geogpt 等 | 模型 + 算力 | B 的基础模型来源之一 | [zero2x.org](https://www.zero2x.org/021) |
| **OneAstronomy**（2026） | "物理一致"的多模态天文基础模型（EPFL AI4S workshop 2026-03） | 多模态表征 | B 的工具模型（不是产出） | [EPFL workshop PDF](https://indico.epfl.ch/event/11/contributions/105/attachments/33/83/Chiye%20Li_OneAstronomy_AIWorkshop202603_upload2.pdf) |
| **ScienceDB** | 中科院科学数据银行，数据发布/DOI | 数据出口 | 我们数据产品的发布通道 | [scidb.cn](https://www.scidb.cn/) |
| FASTRO | 本次检索**未找到可核实的公开平台**（可能与 FAST 数据平台混淆） | — | 建议 Lead 核对名称，勿作为事实引用 | — |

**结论**：平台层"有模型、有数据、有 MCP"，缺的是**面向观测闭环的调度/验证中间件**——正好是我们的位置。

### 2.5 核心问题盘点：有没有人做过"AI 提假设 → 小望远镜长期定点 → 验证"？

| 工作 | 提假设 | 真观测 | 验证判定 | 真实望远镜 | 做到哪一步 |
|---|---|---|---|---|---|
| **ASTRA**（2026，RASTI 在印） | ✔ 物理验证/因果/贝叶斯证据 | ✘ | ✔ 分析层：5 个真实案例复现 + 1 合成；10 个密封数据集 purity>0.99；SDSS DR16 标出 197/4999 星系 | ✘ | **分析闭环**，无新观测；作者自述是"能力演示"不是发现 |
| **Mephisto**（2025） | 部分（SED 假设搜索） | ✘ | ✔ 与人类近；JWST 小红点 | ✘ | 同上，解释已有数据 |
| **AI co-scientist**（Google 2025） | ✔ 多 agent 锦标赛 | ✘（湿实验由人做） | ✔ 体外实验验证（基因转移、药物再利用） | 非天文 | **域外最完整模板**：假设→实验→验证 |
| **BTSbot**（2024） | ✘（分类） | ✔ 自动后随 | 部分（光谱分类） | ✔ | 最接近"AI 决策→观测"，但无假设 |
| **StarWhisper**（2025） | ✘ | ✔ | 部分（触发后随） | ✔ | 观测编排 |
| **JW-ASTClaw**（2026） | ✘ | ✔ | ✘ | ✔ | 端侧自治 |
| **SIDEST**（2026） | ✔（意图解析） | 概念 | 概念 | ✘（仅温控原型） | 架构最接近我们，但未闭环 |
| GOATS / AEON | ✘ | ✔（ToO 队列） | ✘ | ✔ | 基础设施 |

**判定**：四段拼图各自都有，**没有一篇把四段拼起来、并用预注册判据在真实小望远镜上完成一次可审计的证伪/证实**。太阳/Hα 侧检索为零。
**相关链接**：[ASTRA](https://arxiv.org/abs/2610.36144)、[Mephisto](https://arxiv.org/abs/2510.08354)、[AI co-scientist](https://research.google/blog/accelerating-scientific-breakthroughs-with-an-ai-co-scientist/)。

---

## 3. 五个"没人做好 / 我们有机会"的切口

### G1 闭环缺"验证段"（最核心）
- **现状**：假设生成（ASTRA/Mephisto/AI co-scientist）与观测执行（StarWhisper/ASTClaw/SIDEST）各自成立，中间缺"预注册判据 + 观测授权 + 证据裁决"。
- **为什么没人做好**：跨三学科（LLM、太阳物理、运筹）；需要真实望远镜时间与长期数据；学术激励偏向单点 demo；证伪判据不产出"漂亮结果"。
- **我们能做的最小产物**：`Hypothesis Card`（可判定性评分 + 证伪判据 + 所需观测窗 + 预期统计功效）→ `Mandate`（授权范围）→ 观测 → `Verdict`（判定 + 证据链）。先在公开数据回放上跑通，不依赖真机。
- **风险**：判定标准（显著性、一致性阈值）必须预先写死，否则会被审稿人质疑"事后调整"。

### G2 日面事件 broker 与标注基准缺位
- **现状**：夜天文有 ANTARES/ALeRCE/GOATS + 10^7 alerts/夜；太阳侧只有 Solar Demon/HEK 这类"检测器 + 事件库"，没有面向 agent 的订阅-触发-后随接口，也没有事件级 Hα 标注集。
- **为什么没人做好**：太阳数据是"图像流"而非"alert 包"；Hα 网络各自为政、格式不一；事件定义（耀斑起点/峰值）口径混乱。
- **我们能做的最小产物**：日面事件 broker——统一 Hα/AIA/GOES 真值，输出事件流 + 触发 API + 公开 benchmark（可独立发表，且是 A/B 的公共底座）。
- **风险**：数据许可（A2 正在核查），以及事件配准/去自转（A3）。

### G3 白天/事件驱动的调度与科学价值估计缺位
- **现状**：夜间有 FBS/RL；白天 Hα 的"seeing 受限 + 事件抢占 + 多目标（耀斑/日珥/活动区演化）"没有对应算法；ML 只用于预报，不用于调度决策。
- **为什么没人做好**：白天观测的"科学价值"难量化；Hα 设备多为定常 patrol，本就没人把它当"可优化资源"。
- **我们能做的最小产物**：事件价值函数 + 抢占策略（把预报概率 × 可观测性 × 科学价值折成收益），在 mock 环境用历史云图/Hα 回放做离线评估。
- **风险**：收益函数是人为设计，需做敏感性分析，不能宣称最优。

### G4 端侧 agent 缺公开测试台与安全评测
- **现状**：所有 agent 论文都是自有部署、无 mock 仪器、无故障注入、无任务成功率/TAT 报告；DeepSurveySim 只评调度不给 agent。
- **为什么没人做好**：需要工程投入而非学术 novelty；各望远镜接口私有。
- **我们能做的最小产物**：mock 望远镜 MCP 工具面 + 故障剧本库（云/失焦/断连/低电/过曝）+ 指标（任务成功率、降级正确率、危险动作拦截率）。这是"无真机也能做工程化验证"的唯一路径。
- **风险**：mock 保真度不足 → 用真实归档数据回放补齐。

### G5 LLM 只到"写/审/说"，未进"判"
- **现状**：AstroReview 审提案、StarWhisper 规划、JW-Flare 预报、JW-ASTClaw 执行；没有把 LLM 放进"证据是否支持假设"的裁决并与人类对照。
- **为什么没人做好**：判定任务缺 gold set；LLM 校准差、易被错误基准带偏（ASTRA 的"六次陷阱测试"里 agentic-LLM 基线全部采信了错误基准——这是可引用的重要证据）。
- **我们能做的最小产物**：Verdict 人机对照实验（用公开事件表构造 gold set），量化一致性/校准/陷阱鲁棒性。
- **风险**：样本量；需预注册评价协议（与 G1 共用）。

---

## 4. 对我们（A=端侧 Agent，B=AI Scientist）的六条直接建议

1. **B 的第一交付物不是"假设生成器"，而是"可证伪假设协议 + 设备可判定性模型"。** 把 0.7 Å、0.65″/px、2–30 s、无磁场/无光谱写成 Gate 的硬规则，不可判定的假设在入口就被拒——这是防止 B 跑偏的最低成本手段，也是 ASTRA/AI co-scientist 都没做的"设备侧约束"。
2. **A 只做"事件窗内的抢占式执行器"，不做全局规划。** 借鉴 FBS 的"特征化价值"和 BTSbot 的"自动触发"，但每个触发必须落成可审计的 Mandate（触发理由、授权范围、降级动作）；全局调度交给现有规则/人工。
3. **把"日面事件 broker + benchmark"当作可独立发表的中间产物先做出来（G2）。** 对标 ANTARES/GOATS 的形态，真值用 GOES/Solar Demon/AIA 事件表；它不依赖真机、能复用 A2/A3 的成果、且补上了别人没做的空白。
4. **端侧安全与评测必须前置到 P0.5（G4）。** mock 仪器 + 故障剧本 + "危险动作拦截率"指标，既是工程需要，也是论文里别人没有的一节；等真机再补就晚了。
5. **假设族锁定时间域/事件型，并主动对接基础模型做基线。** 候选：Hα 耀斑上升时间–能量关系、准周期脉动、同源重复事件、活动区演化时序、与 GOES 的时序差；基线用 Surya/Arka 的微调结果，避免"自证"。
6. **论文叙事分两层，避免与组内撞车。** A = "可审计的观测执行器"（对标 StarWhisper/ASTClaw，增量在安全/评测/多站）；B = "预注册式假设验证"（对标 ASTRA/AI co-scientist，增量在真实观测与证伪协议）；明确写"不做新物理发现"，把贡献锚在协议、系统与公开基准上。

---

## 5. 检索方法与局限

- **检索手段**：`web_search`（仅返回来源列表，正文靠抓取）；PowerShell `Invoke-WebRequest` 抓 arXiv/期刊/机构页面；arXiv API 做主题检索；Semantic Scholar 单篇补摘要（批量被限流）。`web_fetch` 在本机被 DNS 策略拦截，未使用。
- **已核对到原文摘要/页面**：StarWhisper、JW-ASTClaw（Zenodo+arXiv）、SIDEST、ASTRA、Mephisto（本地笔记）、AI co-scientist、BTSbot、FBS、ANTARES、ChroTel、Solar Demon、HEK、Surya、JW-Flare、LLMFlareNet、flare 综述、LCO、SOON、ISOON、NADC、zero2x、GOATS、GROWTH-India、Self-Driving Telescopes、aRieL、DeepSurveySim、AstroReview、Bot Spectroscopist。
- **未能核对**：ALeRCE/Fink/Lasair 三篇 broker 原文（仅按领域常识列名，正文未引具体数字）；Rubin 后期"ML 代理模型/特征选择"工作（未取得可核实文献，故正文未展开）；LCO 调度器算法原文（SPIE 2015，页面 403）；OneAstronomy 正文（PDF 非文本）；FASTRO（未找到公开信息）。
- **口径提醒**：文中"每晚 alert 数"分别来自各文摘要（Rubin 10^7、ANTARES "tens of thousands"），不同巡天不可直接比较；Hα 数据可得性以 A2 报告为准。
- **日期**：检索截至 2026-11-17；2026 年新工作（GOATS、aRieL、AstroReview、Bot Spectroscopist、ASTRA、SIDEST、JW-ASTClaw）标注了 arXiv 编号，便于 Lead 复核。
