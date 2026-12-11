# 运行时选型：三条路线对照与结论

> [AI-DRAFT] 2026-12-12：本文保留旧设备运行时选型背景；光学参数与当时的框架优先级不再作为当前科研核心依据。当前方案见 [08 调研](08_自主科研Agent_重新设计调研.md)、[设计](../01_设计_自主科研.md) 和 R15–R21。

> 2026-11-17 ｜ 结论针对**设备运行时**（系统的物理语义层）；光学双波段设备（150/1200 + Lunt100）
> 依据：本地 agent 工程（DSH bundle 实例）与开源 agent harness（TypeScript monorepo，MIT）

---

## 0. 结论先行

**不要在三选一里做生死抉择——把设备运行时和 agent 编排层拆开。**

- **设备运行时（自研）**：版本化权威状态、资源锁、安全闸、命令队列、故障恢复 → 独立服务，暴露 MCP 工具面。
- **agent 编排层（可替换）**：P0 用 DSH plugin 起步；P1 评估 `pi-durable`；开源 claw 淘汰。
- 两者只通过 MCP 通信，**换编排层不影响系统设计**；"同一设备运行时接不同编排层、测同一组指标"本身就是一条对照实验。

---

## 1. 三条路线

### A. DSH plugin（dsh-superagent 式 bundle）

- **形态**：`package.json` 的 `dsh.bundle.patch` + `cordis.patch.yml` + client 注入，跑在 DSH host 内。
- **白拿**：Session、模型、工具、MCP、Web UI，以及 superagent 原型的 `Source→Trigger→Ticket→Assignment` 全套编排示范。
- **缺**：host 生命周期约束；秒级实时弱；设备状态/锁仍要自己写；跟 DSH 版本耦合。
- **适合**：P0 最快跑通编排。

### B. 基于 Pi 自研（`pi-durable` + `pi-env` + `pi-mcp`）

Pi 是 minimal/extensible agent harness（TypeScript monorepo，MIT）。有用的包：

| 包 | 给了什么 | 意义 |
|---|---|---|
| **`pi-durable`** | 对话/模型回合/工具调用/**自定义文档状态**在展示前先提交；进程中途死亡后重开即续跑；失败重试；**Task Graph**（pending/running/waiting/completing）；Child Tasks；Hooks；Abort；SQLite(WAL)/JSONL 存储 | **durable 语义**，设备运行时最缺的东西 |
| **`pi-env`** | SSH 远程执行环境（Rust daemon）+ `ExecutionEnv` 抽象（本地/远程同语义） | 望远镜机箱与云端算力分层 |
| **`pi-mcp`** | 独立 MCP 客户端（stdio / Streamable HTTP） | 设备工具面接入 |
| **`pi-agent-core`** | 状态化 agent + 事件流 | 编排层基础 |

关键映射（README 原文核对）：
- `defineDoc` 支持 `version`、`scope`、`history: "rewindable"`、`fork`、`checkpointWhen` → **版本化权威设备状态**可直接落成一种 document；
- Task Graph 状态含 `waiting (on, policy)` → **资源锁/依赖等待可复用**；
- "After a restart, tasks that were `running` show as `pending` until they run again" → **恢复语义明确**；
- SQLite WAL 存储，commit 能扛进程崩溃（断电可能丢最新一条）→ 对观测任务可接受，需额外 journal。

风险：`pi-durable` 标注 **Experimental**。缓解：锁版本 + 只依赖少数稳定原语 + 必要时 fork。

### C. 套用开源 claw（AutoClaw / OpenClaw 一类）

- 最快 demo；但**不稳定、自由度低、承载不了现在的设计**（已由实践判定）。
- 本质问题：claw 是"通用工具调用 agent"，不是"物理设备运行时"；没有 durable 语义、没有设备状态、没有锁。
- **结论：不采用**，最多作为对照基线。

---

## 2. 判据矩阵

| 判据 | A DSH plugin | B Pi 自研 | C claw |
|---|---|---|---|
| 崩溃恢复 / 进程死后续跑 | 需自建 | **原生** | 无 |
| 长时程任务状态 | Ticket 有，跨天未验证 | **Task Graph + 自定义文档** | 弱 |
| 设备状态版本化 | 自建 | 自建（可复用 `defineDoc`） | 自建 |
| 资源锁 | 自建 | 自建（可挂 Task `waiting.on`） | 自建 |
| 秒级实时 | 弱 | 可控 | 弱 |
| 工具层 | MCP | MCP（`pi-mcp`） | 受限 |
| UI | 现成 Web | 自建 / TUI | 现成 |
| 开发速度 | **快** | 中 | 最快 |
| 依赖风险 | DSH 版本 | durable 实验性 | 上游停更 |
| 部署 | 需 DSH | Node 即可 | 看上游 |

---

## 3. 双层架构（推荐）

```
┌───────────────── agent 编排层（可换） ─────────────────┐
│  DSH plugin  ｜  pi-durable  ｜  (claw 对照)           │
│  Source → Trigger → Eval(Gate+Assessment) → Mandate    │
│         → Ticket → Assignment → Report                 │
└──────────────────────────┬─────────────────────────────┘
                           │ MCP（唯一接口）
┌──────────────────────────▼─────────────────────────────┐
│              设备运行时（自研）                         │
│  AuthoritativeStateStore(versioned)                    │
│  LockManager · SafetyGate · CommandQueue · Journal     │
│  故障注入：网络延迟 / 状态变更 / 重复事件 / 重启 / 取消  │
└──────────────────────────┬─────────────────────────────┘
                           │ TCP/IP
                      望远镜设备
```

**为什么这样拆**：
1. 设计（状态一致性、故障恢复、锁）不依赖任何 agent 框架；被问"换个框架你还有贡献吗"时，答案是有，而且有对照数据。
2. 选型风险从"押错框架"降级为"换一层皮"。
3. mock 测试台只需实现设备运行时那一侧，编排层可以用最小 stub。

---

## 4. 阶段路线

| 阶段 | 编排层 | 设备运行时 | 目的 |
|---|---|---|---|
| P0 | DSH plugin | mock（进程内） | 跑通工单流转 |
| P1 | 切到 pi-durable | 不变 | 编排层对照实验 |
| P2 | 稳定 | 接公开数据回放 | 端到端 demo |
| P3 | 稳定 | 接真机 | 真实运行 |

---

## 5. 待确认

1. 设备运行时用 **TypeScript**（与 pi/DSH 同栈）还是 **Rust**（实时性）。默认 TS。
2. 是否接受把 `pi-durable` 锁到具体 commit。
3. DSH plugin 只作 P0 脚手架与对照基线，确认。

