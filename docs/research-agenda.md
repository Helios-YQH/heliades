# 动态科研编排试验

安装 `pip install '.[lab,graph]'`，只跑原生调度可省略 graph。沿用 Studio 的 GONG 双站开发包。将下列内容写入与 development.npz 同目录的 project.json。示例默认离线。

```json
{
  "packet": "development.npz",
  "goal": "Explore cross-site stability of solar image statistics",
  "domain": "gong",
  "turns": 20,
  "budget": 78000,
  "live": false,
  "engine": "langgraph",
  "agenda": {"role":"research", "dynamic":true, "guard":true}
}
```

运行 `heliades-studio project.json work` 查看下一步。外部模式用 `--step` 传包含 seal 和 action 的 JSON。付费运行前改为 live=true，设置环境变量 DEEPSEEK_API_KEY，在新目录运行 `heliades-studio project.json live-work --auto`。预算单位为估算微美元。并发项目可用 allowance 指向已初始化的共享池。关闭外部追踪以免记录研究信息。每个目录只运行一个写入者。原样重启会校验日志并复用已返回的回执。对未结算请求先核账，系统不会自动重发。

## 每轮做什么

1. plan 提出 question 和 alternative，编码对照只提交 plan。单个活跃课题时，Studio 的 run、measure、search、recall 可省略 id。明确给出的错误 id 不会被改写。
2. measure 提交 formula 与 reason。裸表达式会补全 result 赋值。只允许受限公式，开发测量由独立子进程完成。目标是月内日期排序的双站一致率，逐月等权，单站模糊用于诊断。普通 Studio 保留自编 Python 等工具。
3. review 选已测轮次 pick 或 0，记录 reason 并关闭当前课题。动态模式在至少三次尝试后连续两次错误，或至少五次尝试后最近三次未提升时可提前复盘。固定模式每八次尝试复盘。余量不足或已开八个课题时保留当前课题。连续三次计划出错转入选择。
4. select 只认已测轮次，0 表示弃权。复盘票不会自动成为最终提名。最后一轮无有效选择则无提名。继续使用 Studio 的 --freeze、--confirm 和共享 --registry，批量比较需要在首次确认前联合冻结全部候选。

## 对照和限制

将 engine 改为 native 可去掉 LangGraph 依赖。两种引擎共享路由和 SQLite 事件链，图状态只含阶段和事件摘要。role 控制研究提问与经验提示，coding 也是同模型、同工具的编码对照。dynamic 控制提前换题。guard 同时启用重复反馈、探索提示和执行前去重。普通 Studio 可单开 loop_guard。语法树能识别格式、注释、公式临时变量改名，不能证明数学等价。已执行失败的动作允许重试。重复请求仍消耗模型轮次。

用 `python tools/agenda_metrics.py work/report.json` 统计有效公式、重复执行、拦截次数和逐月分数模式数量。分数模式相同可能来自有限日期的离散化。比较时固定任务、预算、数据和工具，并同时跟踪提名率及独立日期表现。不要把开发集最高分或不同语法树数量当作科学发现。

## 低重复率配置

如希望把更多轮次用于尝试不同公式，可以选固定复盘间隔并保留防循环。把示例换成占位符可减少照写起始公式的机会。该选项不会改变公式校验或选择规则。为保证旧日志可恢复，省略 example 仍会显示具体示例。更改这些选项时使用新目录。

```json
{"agenda": {"role": "research", "dynamic": false, "guard": true, "example": false}}
```
