# [AI-DRAFT] R01 · Sakana baseline 组件复现

2026-12-20。当前仅进行 baseline 复现，暂停 P00/P01 批量任务、Heliades 改造和消融。本轮使用固定的公开上游代码及一个预设 CPU 小任务，验证实验执行链和树搜索关键组件。**没有模型自主选题、生成代码或完整论文生成的实跑；不得作为模型科学能力的对比成绩。**

## 固定来源

| Baseline | 上游提交 | 本轮实际执行 |
|---|---|---|
| [AI Scientist v1](https://github.com/SakanaAI/AI-Scientist/tree/22eb79b747d6df6cef821d495b5e99996c9771ee) | `22eb79b747d6df6cef821d495b5e99996c9771ee` | `ai_scientist/perform_experiments.py` 的原始 perform_experiments、run_experiment 和 run_plotting |
| [AI Scientist v2](https://github.com/SakanaAI/AI-Scientist-v2/tree/e248f3b4cc49bf583d675087da232282754b1bdc) | `e248f3b4cc49bf583d675087da232282754b1bdc` | 原始 journal、metric、interpreter，以及 ParallelAgent 的 _get_leaves 和 _select_parallel_nodes |

v1 的流程让 coder 修改模板实验，每次执行保存代码快照，读取 final_info.json 并将结果或错误返回给 coder，最后整理图和 notes。v2 使用实验管理器分阶段安排初始草案、调参、改进、消融，ParallelAgent 调度树节点并由模型选择最佳实现，必要时回落到 metric 选择。本轮不执行完整管理器、并行进程池、多 seed 和 VLM 评价。v2 直接从固定文件的 AST 装载两段调度方法，避免拉入 GPU 和完整模型依赖；没有重写选择逻辑。所有模型决策由显式脚本替代。两版上游源码保持不变，不分发上游代码。请遵循各自许可证。

## 无密钥复现

Linux / Python 3.12。以下使用两个干净的上游检出、独立虚拟环境和新输出目录。运行的是固定的小任务代码，不执行第三方模型生成的程序。全流程无需 API 密钥、GPU 或太阳观测数据。

```bash
# 从 Heliades 仓库根目录执行；准备仅用于这次复现的工作目录
mkdir -p data/r01
git clone --no-checkout https://github.com/SakanaAI/AI-Scientist.git data/r01/v1
git -C data/r01/v1 checkout --detach 22eb79b747d6df6cef821d495b5e99996c9771ee
git clone --no-checkout https://github.com/SakanaAI/AI-Scientist-v2.git data/r01/v2
git -C data/r01/v2 checkout --detach e248f3b4cc49bf583d675087da232282754b1bdc
python3.12 -m venv data/r01/venv
data/r01/venv/bin/python -m pip install -r tools/requirements-sakana-smoke.txt
timeout 90s data/r01/venv/bin/python tools/reproduce_sakana.py \
  --v1 data/r01/v1 --v2 data/r01/v2 --out data/r01/smoke
```

脚本验证两个 checkout 的 HEAD 与 tracked 文件状态，输出目录必须不存在。非零退出时保留已完成产物和错误；若外部超时中止则检查 stdout 和已写产物。report.json 含 Python/依赖版本、源码 SHA-256、执行统计及 fixture 分数。v1 目录保存失败脚本、两次成功快照、final_info.json、图、notes 和实际反馈。v2 保存 4 个代码文件、父子节点及执行反馈、选择请求。它们均为浮动的本地产物，遵循本仓约定不提交 Git。

## 实际结果

Python 3.12.16、NumPy 2.3.5，固定上游提交均与 HEAD 匹配。2026-12-20 本地测试成功退出 0。任务为五个固定整数的 y=2x+1，计算预测 MSE。常数 1、x+1、2x+1 的预期 MSE 分别为 8、2、0；分数只用于检查执行与选择代码。

| 验收项 | 实测 | 状态 |
|---|---|---|
| v1 异常回馈和继续实验 | ValueError 一次，修订后两次成功，MSE 8 → 0 | 通过 |
| v1 输出与终止 | 6 次脚本 coder 调用，收到 ALL_COMPLETED；生成图与 notes；两份代码快照和分数可查 | 通过 |
| v2 初始草案与修复 | 两个根节点，一个失败；上游调度器选中失败叶；修复子节点 MSE 2 | 通过 |
| v2 跨树选取与改进 | 两个 worker 槽选修复节点和另一根节点；改进子节点 MSE 0 | 通过 |
| v2 最佳节点 | 原始 metric-only 选择返回 improve-b，父子与阶段关系正确 | 通过 |
| 真实模型、原始任务与论文结果 | 0 次真实模型调用，0 API 费用，未运行原版训练模板或完整 v2 论文流程 | 未验收 |

v2 的两个选择请求收到预设 ID，不能作为模型选优能力的证据。其 MSE 从固定代码实际运行得来；plot 状态为人工设定。v1 的失败反馈和成功反馈来自上游驱动，其 coder 返回是预设的。记录这些边界是为了后续公平对照。

## 后续仅需补一条真实轨迹 / 版本

本环境没有可用模型 API 密钥或 CUDA/PyTorch。正式 R01 仍缺付费实跑，后续在可隔离执行模型代码且有资源的环境补足，优先不要开始批量试验。

- v1：在固定 checkout 安装官方依赖，按 README 先建立公开 `templates/2d_diffusion` 的 vanilla run_0（`python experiment.py --out_dir run_0`），保存原始成绩。仅选一个预先冻结的 idea，使用上游 `perform_experiments` 和真实 Aider coder（launch_scientist.py 是参考装配入口）。确认 ≤2 个成功实验和一次实际生成的修订/结束，先不进入写作、审稿；限制 MAX_RUNS 和 MAX_ITERS 时记录为 reduced-compute，保留原版。
- v2：在固定 checkout 用官方 README 的 Linux/CUDA 环境，冻结一个已生成的 idea（`--load_ideas ... --idea_idx 0`）。采用独立配置，以 `agent.num_workers`、`agent.search.num_drafts`、`agent.stages.stage*_max_iters`、`agent.multi_seed_eval.num_seeds` 和 `exec.timeout` 缩小规模。启动入口 `launch_scientist_bfts.py` 支持 `--skip_writeup --skip_review`，但实验管理器仍可能调用多种模型。先验证至少两个真实候选、实际代码执行、失败或比较后的选优，并保存节点、日志与费用。缩减/替换模型或适配 CPU 需明确记录。不得把 fixture 的结果记为正式分数。

两版 live 运行前设模型/API 总额及墙钟限制，所有由模型产生的代码须在有边界的隔离环境运行；不要将官方 launcher 未限制的默认规模直接启动。下一步仍然只是 baseline 单例复现，无需扩大 benchmark。
