# Heliades

JW-SASO 校园太阳观测节点 · 主题 07「自主科研」的工作仓。
设计文档、工程计划、调研、评审与决策已合并到 `docs/`；代码尚未开始。

## 现在到哪一步

- **设计**：`docs/01_设计_自主科研.md`（648 行，已并入团队预研仓 `pre-research` 的 main，最后提交 `9f2279c`，2026-11-17）
- **工程计划**：`docs/02_工程实施计划.md`（交付物 D1–D6、构建顺序 E0–E5，尚未开工）
- **评审**：53 条红队意见与处置见 `docs/04_评审/TRIAGE.md`
- **目标**：完成一套可运行的离线系统并产出技术报告，不设投稿目标（决策 R13）

## 目录

```
Heliades/
├─ docs/            ← 设计与调研、评审、决策、汇报（唯一工作副本）
│  ├─ 01_设计_自主科研.md
│  ├─ 02_工程实施计划.md
│  ├─ 03_调研/       01–07 原始调研材料
│  ├─ 04_评审/       4 份红队报告 + TRIAGE
│  ├─ 05_决策日志.md
│  └─ 06_汇报/       汇报 PPT 与生成脚本
├─ papers/          ← 论文库：PDF + index.md（约 49 MB，不入库）
├─ pre-research/    ← 团队预研仓（gitee 克隆，只读参考，不入库）
└─ tools/           ← 论文抓取脚本
```

## 文档地图

| 文档 | 内容 |
|---|---|
| [docs/01_设计_自主科研.md](docs/01_设计_自主科研.md) | 设备可判定边界、假设规格、数据 Gate、系统设计、验证协议、离线实验、里程碑 |
| [docs/02_工程实施计划.md](docs/02_工程实施计划.md) | 交付物 D1–D6、构建顺序 E0–E5、技术选型、可测性、报告提纲 |
| [docs/03_调研/](docs/03_调研/) | 三路文献调研、综合审计、可判定性换算、Hα 数据源、运行时选型 |
| [docs/04_评审/](docs/04_评审/) | 红队评审（53 条）与 [TRIAGE](docs/04_评审/TRIAGE.md) 处置 |
| [docs/05_决策日志.md](docs/05_决策日志.md) | R1–R14：为什么这么定 |
| [docs/06_汇报/](docs/06_汇报/) | 汇报 PPT（v2 为当前版）及 `make_deck.py` |

## pre-research 里该读什么

只读下面这些就够，别整仓扫（其余多是组内过程材料或 AI 生成的汇报）：

| 文件 | 给什么 |
|---|---|
| `docs/BOM.md` | 硬件唯一真值：型号、参数、价格、状态、C01–C09 冲突台账 |
| `interfaces/site-state.md` | 站点状态字典、仲裁优先级、`state.*` / `cmd.*` / 告警码、验收场景 |
| `interfaces/protocol.md` | 消息信封、topic、错误码、安全红线、一致性检查清单 |
| `interfaces/mqtt-topics.md` | 内部总线 topic 与 payload |
| `interfaces/hardware-wiring.md` | 拓扑与接口（谁接谁、什么协议） |
| `interfaces/modbus-xf500.yaml` | 气象站寄存器表 |
| `03-光学与机械/P03_光学机械_方案.md` | 当前光学基线（100EDX + Sol 100 + CQ350）；本仓设计文档 §1.1 的 150 mm 参数需按它校正 |
| `04-指向/P04_指向_方案.md` | 赤道仪控制、联锁、指向工具面 |
| `05-数据采集/P05_数据_方案.md` | 采集/存储/cadence、数据契约 |
| `01-环境监测/P01_环境_方案.md`、`算法.md`、`代码与实验结果.md` | 事件源（云/天气）判定与实测结果，唯一有真实运行数据的部分 |
| `docs/repos.yaml` | 代码仓索引（env-monitor 已有代码） |

需要时再看：P02（能源/安全模式阈值）、P06（数字孪生，离线测试台参照）、R04E（未决清单）、CHANGELOG。
不必读：`docs/00_总览.md`（口径过时：80/76、¥109k）、02 组阶段汇报与任务清单、`docs/templates/`、`repo-split-plan`、R04D（旧选型）。

## 论文库

`papers/` 不入库（约 49 MB）。只存 PDF + [index.md](papers/index.md)，不维护逐篇笔记；正式发表版文件名带 `-published`。

抓取/检索（脚本只写 PDF 并在 index 追加一行）：

```powershell
cd D:\code\Heliades
python tools\fetch_paper.py --arxiv 2408.06292
python tools\fetch_paper.py --search "LLM agent telescope" --max 10
python tools\fetch_paper.py --url https://example.org/x.pdf --name short-name
```

## 约定

1. `docs/` 是唯一工作副本；团队仓 `pre-research` 只读，定稿后再同步回去（不复制其内容）。
2. 引用任何数字前先回 `papers/*.pdf` 定位原文，核不到标 `[待核]`。
3. 不入库：`papers/`、`pre-research/`、运行产物与数据。
4. AI 生成内容标 `[AI-DRAFT]`。
