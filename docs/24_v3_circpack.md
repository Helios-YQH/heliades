# [AI-DRAFT] R01-v3 · 官方 CPU circpack 小规模 baseline 复现

2026-12-21。仅 1 个官方任务、1 个模型生成的 idea、1 个候选实现，未启动批量 Benchmark、消融、论文生成或 Heliades 架构改造。v3 为优先 baseline，v1/v2 组件结果另见 PR #15。

## 固定版本及运行范围

- [AI-Scientist-v3](https://github.com/SakanaAI/AI-Scientist-v3/tree/b6a5bb2f4128e011c8b87faf2f4fc7520139a66f)：`b6a5bb2f4128e011c8b87faf2f4fc7520139a66f`。Python 3.12.16，`uv sync --locked --no-dev`。上游 tracked 文件未修改。
- Headless CLI `733bf647f37f94abff2acb45ec5cb86331f28177` (0.7.0)，OpenCode 1.18.29，DeepSeek API 的 `deepseek-flash`（真实调用，非脚本决策）。
- 官方 examples/circpack：单位正方形内放置 26 个不重叠的圆，使半径和最大。上游 evaluator 未改动。任务代码、评分器及上游 lock SHA-256 见下表。
- 受限环境无 Docker、无 sudo 或 daemon socket；rootless 网络命名空间的 netlink 操作被禁止。本次采用官方 native investigation 及 bubblewrap 文件/PID 隔离，网络共享。上游及 npm 只读，实际 key 在隔离目录外，仅本地 relay 持有，传给 Agent 的是 dummy credential。它不是 v3 默认 Docker 部署或独立封存最终评估。
- Relay 将 1 个 idea cycle 与 1 个候选评估分开限制。第一段最多 20 次请求、600,000 请求字节、32,768 预留输出 token；实现续跑最多 15 次、1,800,000 请求字节、24,576 预留输出 token。每次最多 2,048 输出 token，关闭 thinking。实际使用远小于上限。字节上限不是 token 上限或现金账单。真实密钥不入库，原始模型日志与观测产物保存在 run 目录，不提交 Git。

## 历史实跑结果

第一段 `agsci run examples/circpack ... execution.phases=investigation` 已完成配置、任务快照、种子程序的独立 harness 评分，并由 OpenCode 生成 idea 与 rubrics。较长的累积上下文使 relay 拒绝后续请求，原 pipeline 退出码 **2**，不能视为完整 pipeline 成功。已生成的 JSON 由上游 normalize_idea_bundle / normalize_target_rubrics_payload 验证且一致。

续接使用同一模型和同一 idea，调用上游 `src/scripts/run.sh --harness-evaluated-attempt`，限定 1 次候选评估。沿用原始 harness_edit 提示，并追加缩短 tool calls、CPU 时间和依赖的 smoke 指令。OpenCode 实际克隆、编写候选及记录记忆。run.sh 退出码 **0**，官方 evaluator 退出码 **0**，耗时约 10.60 秒。无人工修改候选代码。

| 程序 | combined_score（半径和） | correct | 独立几何复核 |
|---|---:|---|---|
| 上游 program_0（固定结构环） | 0.9597642169962064 | true | 通过 |
| 模型 program_1（抖动网格、growth/shrink、约束修复） | 1.6966325439831096 | true | 通过 |

增量 0.7368683269869032，约 +76.78%。独立检查 extra.npz 的圆心、半径、有限值、边界、325 个圆对和报告总和。候选最小圆半径 0.003710454163830432，最小边界余量 0，最小圆对余量 −1.39e−17（浮点舍入），总和误差 0。种子最小圆半径 0，也在官方允许范围内。两者满足 1e−6 容差。结果仅说明在这个小例子上改进了弱种子，未比较强算法、通用 Coding Agent 或 Heliades。

### 原始 rubric 总判定 false，不能重写为通过

| Rubric | 上游判定及理由 |
|---|---|
| improves_combined_score | false：no metric threshold found。数值实际超过种子，但 evaluator rubric 的自然语言阈值没被解析 |
| centroid_push_resolver | true：命中 4 个源码模式 |
| shrink_and_resolve_loop | false：未命中字面字符串 `r = radii * shrink`，实际代码使用 r_shrunk、best_radii 等变量 |
| validator_contract_return | false：未命中字面字符串 `radii = np.maximum(radii, 0.0)`，实际代码使用 best_r 及 max_feasible_radii |

候选确实运行且 correct=true，rubric 判定仍保持 false，三个 false 不全代表物理约束失败。另有实现语义问题：resolve 中 dx/dy 是当前圆减其他圆的位置差，而中心更新使用 x−shift，可能把重叠圆向彼此推近；后续可行半径修正能保证返回合法，但不能归因于声称的 push-out 机制。未改代码、未追加消融。

### API 计量

| 段 | 成功请求 | 输入 token（含缓存） | 缓存命中 token | 输出 token |
|---|---:|---:|---:|---:|
| 选题（含 CLI 初始标题请求） | 9 | 150,328 | 121,728 | 2,939 |
| 实现（含 CLI 初始标题请求） | 10 | 112,556 | 100,992 | 3,220 |
| 合计 | 19 | 262,884 | 222,720 | 6,159 |

来自 relay 的供应商 usage，所有转发请求均收到 200 与 usage。首次触及预算后的本地拒绝不转发。上游首段 cost summary 因 Headless 非零退出未报告使用量，不能将其显示的 0 当作实际费用。现金账单未核对。无新增 GPU、无写作费用。

## 复现步骤

在 Linux 新工作目录下安装官方固定版本。不要将密钥存入工作目录或仓库。要求 shell、Git、uv、Node/npm、bwrap；不需要 Docker 进行本次 native smoke。在支持 Docker 的环境优先按上游 README 使用官方 image，并保持小预算。
```bash
mkdir -p /absolute/work
git clone https://github.com/SakanaAI/AI-Scientist-v3.git /absolute/work/upstream
git -C /absolute/work/upstream checkout --detach b6a5bb2f4128e011c8b87faf2f4fc7520139a66f
(cd /absolute/work/upstream && uv sync --locked --no-dev)
npm install --prefix /absolute/work/npm --no-audit --no-fund \
  opencode-ai@1.18.29 \
  'git+https://github.com/RobertTLange/headless-cli.git#733bf647f37f94abff2acb45ec5cb86331f28177'
# key file must be stored separately, permission 0600, containing only the API key
bash tools/run_v3_circpack_smoke.sh /absolute/work /private/key-file
# If first-step cap is hit but model already wrote both valid JSON files, continue exactly once:
bash tools/run_v3_circpack_smoke.sh /absolute/work /private/key-file \
  /absolute/work/upstream/results/.../idea_bundle.json \
  /absolute/work/upstream/results/.../target_rubrics.json
```
此 launcher 将实跑命令和传输预算封装，分支命令已实跑。本次测试了脚本 bash 语法、relay Python 编译、隔离挂载和固定上游组件；未再次调用付费 API 重跑封装脚本。不同模型采样不保证复现相同候选。其输出中的运行路径、代码快照及使用量应随每次试验独立归档。

### 无密钥复算已冻结的候选代码

将本 PR 的 `tools/r01_v3/circpack_candidate.py` 交给固定上游的原始 evaluator，能复算本轮候选，不需要模型。候选代码由模型原样生成，SHA 与实跑一致。应在可信隔离工作区执行，以下示例在上游根目录运行：
```bash
.venv/bin/python examples/circpack/evaluate.py \
  --program_path /absolute/heliades/tools/r01_v3/circpack_candidate.py \
  --results_dir /absolute/work/replay-candidate
```
原始 seed 亦可用同一 evaluator；读取 metrics.json 和 correct.json，独立检查 extra.npz。未重新执行模型或候选来获取第二批实验数据。

| SHA-256 对象 | 摘要 |
|---|---|
| evaluator | `11187fcb39331efccc1c23aa2761d6eaefce200d2d81df660f32e5595d18a4fa` |
| 原始 program_0 | `72aaca25037f1cdc9f71257eb325ec456b888de55d9328f62eea488335d5101a` |
| program_1 | `9cc2e19481b72c7309c877feeb0a83546607ab8bb791c8fed0068db11c23c26a` |
| uv.lock | `6fbaa72e26ca4fd408b9e0f8308b4e09d268bc7f7d6e3231ec20866518be008c` |

原运行 ID `20261220_161131`（UTC），implementation attempt `r01-continuation`。首段 workflow 未成功退出，续接实现/官方评分完成；当前只验收一个 CPU 任务的真实模型执行链，正式 Docker 全流程、sealed final evaluation、ablation 和写作均延后。
