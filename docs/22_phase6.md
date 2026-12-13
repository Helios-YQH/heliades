# [AI-DRAFT] Phase 6 独立核验、完成记录与移交

2026-12-13。起点为 main 7b561e1c5a28927df2d1d6efc93f24f036c06fb2。#10 与 #11 的 GONG 76 对及 KSO 七月共用，分别只作一份证据。保留 2018–2020 年封存的 109 对。2012–2017 年两轮批量实验的开发和确认资料都不再作为新确认输入。

## 揭盲前锁定

复核先前从多候选中选出的 4-coding-01。原试验 2015 年开发包 7521a5bf4c7dd35ee5e30fa1b7ed0a4617d83850342178efb4431480a4862201。原确认结果仅用作选择依据。本轮只确认这一项，不根据新结果增加候选。协议文件 SHA-256 为 b7b62df386ed33bca799417229a96ad13867f95d333c46bc339e41b2996f4ad6。

- GONG BB/CT，2021 和 2022 年每月 1、8、15、22 日，UTC 18 时前后 45 分钟内双站差最多 60 秒。沿用 tools.cv_archive 与 tools.lab_frames。只按时间选图，缺失或几何无效不补日期。先取数验哈希，后评分。
- 测量为 result=mean(abs(laplace(gauss(z,3)))[disk])/median(abs(laplace(gauss(z,3)))[disk])。固定参照为 campaign.CONTROL。每月至少两天，月内站间日期排序一致率并列折半，逐月等权。
- 单一主检验为 cross_site，相对固定带通的月差。绝对值不超过 1e-12 算平局，至少 12 个非平局月，单侧精确符号检验 α=0.05。CT 额外模糊仅作诊断。新日期不保证太阳活动区独立。
- 方法选择与本轮模型工程分开。新会话工作区可以读历史开发数据及论文，但不得访问确认数据或改变已锁定的公式、日期和判据。没有新密钥注入则不发起付费调用。

## 2026-12-13 完成记录

### 环境与可复现性

在 WSL2 Ubuntu 24.04.4 LTS、Python 3.12.3 上执行，安装 `.[lab,survey,graph]`（numpy 2.5.5、scipy 1.18.1、astropy 8.0.3、opencv 4.14.0）。以 LF 导出重跑 **132 项测试全部通过**（原 124 项 + 本轮新增 8 项）。Linux 受限执行所需 libseccomp 可用；Windows 检出为 CRLF 副本，凡涉及清单字节哈希的 configs 使用内容等价的 LF 快照。

### 旧包恢复与工程重放

- 从公开 GONG 档案与 `trial13` pins 重建旧包，逐帧校验哈希后两个文件均**逐字节命中**原 SHA-256：
  - `development.npz` = `7521a5bf4c7dd35ee5e30fa1b7ed0a4617d83850342178efb4431480a4862201`（32 对，2015-01-16–2015-12-23，偏移 20–40 秒）。
  - `confirmation.npz` = `6f5b680a05f8d96788294d634aec2cacaec4470db319acfb596637c38f5cb598`（68 对，2016-01-02–2017-12-09，偏移 16–44 秒）。
  - 命中配置：split=`development`/`confirmation`，days 取 JSON 键序的完整 48/96 日（含空日时才得到原始 source 摘要）。6 个非命中变体的实际哈希留档在运行目录 `packets/rebuild_report.json`。
- `checkpoint/dev` 前三个动作在干净目录重放：事件 3 个、状态 active、剩余 17 轮，最终 seal `9dbe7d2d1c0d175d32b477d2638d842286f891e5a4984c0e91571742cda3d853` 与 `dev/state.json` **完全一致**，3 个动作输出与检查点摘要一致。
- `verify13.py` 用重建的原确认包复算旧盲测：**20 个计分月份逐月一致**。
- 边界：原包原件（Agenda zip）未在本机；上述以公开档案重建、经字节 SHA 与逐月结果双重核对，替代直接解包。旧 `registry.db` 原件同样未取得，改用 `heliades seed-registry` 从 configs 重建（1479 个 GONG 日期、2101 个帧、封存 218 帧）后登记新确认单位。

### 新确认包（2021–2022）

- `fresh/plan.json` SHA-256 = `b7b62df386ed33bca799417229a96ad13867f95d333c46bc339e41b2996f4ad6`，与 #14 锁定一致。
- 96 个登记日期中 **75 日形成双站配对**，21 日窗口内无配对（缺测，不补日期），覆盖 24 个月；150 帧全部按 pins 校验哈希，0 失败、0 重试、无几何排除。
- `fresh/pins.json` SHA-256 = `3df0117479bd4f00cda38c450dd698a5485c79829a92ba1237c1bbbd50c46298`。
- `fresh/confirmation.npz` SHA-256 = `bea837f3ec2490e1dd1f2d872d53ea7b8ba3bd330a8f1e682d8deccdb15581a4`（75 对，偏移 20–40 秒，均值 25.1 秒）。
- 每月登记 4 日；逐月配对数 2021 年 4,2,3,4,2,3,4,4,4,3,3,3，2022 年 3,2,4,3,4,2,2,3,3,4,2,4。

### 评分入口与主检验

- 新增 [tools/check_phase6.py](../tools/check_phase6.py)：校验锁定 plan 的摘要、96 日、`study`、公式；生成 project.json 并把两包 stage 到同目录；构造 protocol（plan + `SolarStudies.rule("cross_site")` + confirmation SHA），先 `heliades.validation.reserve` 再 `validate`（独立 worker）。
- 新增 [tools/verify_phase6.py](../tools/verify_phase6.py)：不导入 heliades，按 `lab_math.fields` 与 `measurements` 的语义直接计算 candidate、CONTROL、逐月 concordance 与精确符号检验，并与主结果逐项比对。
- 主检验结果（24 月、75 对）：候选对齐一致率 **86.81%**，固定带通 **85.42%**；候选模糊后 84.03%，带通 85.42%。
- 主比较（候选 − 固定带通）：**6 胜、5 负、13 平**；非平局月 **11 个 < 12**，单侧 p = 0.5，状态 `insufficient_data`。独立复算与主结果最大绝对差 **0.0**。
- 判定：按锁定判据**不能宣称候选相对固定带通有稳定优势**；不新增候选、不改判据、不对该批日期重评。事后描述（非主检验）候选自身相对 0.5 为 23 胜、1 负、0 平。旧 2016–2017 结果（94.17% 对 81.67%，8 胜 2 负 10 平）的相对优势未在新日期复现。结果已写入[候选稿](20_巡天测量候选稿.md)。

### 独立宽目标会话

在独立目录只放入开发包（SHA `7521a5bf…`）、固定 4 篇论文与项目配置，不挂载确认包，也不提示锁定候选。项目预算 200,000 微美元，共享额度 300,000 微美元，20 轮上限；实际使用 `deepseek-flash` 与 `deepseek-v4-pro`（由 `HELIADES_MODEL` 显式选择并写入 journal design）。

- 中断与恢复：`runs/independent4` 在第 6 个事件后由外部 SIGKILL 终止（退出码 137），同一 CLI 从 journal 续跑，最终 20 次请求、账本 10,974 微美元、无未结算，状态 `turn_limit`。轨迹含 3 次成功 measure（repeatability 9 胜 2 负、blur_robustness 0 胜 6 负 5 平、cross_site 0 胜 4 负 7 平），模糊失败后转测 cross_site，并以一条结题 lesson 结束（std(z[disk]) 未被证明是可靠诊断）。
- 代码与修订：`runs/independent6` 执行 5 次成功 run（数组形状与质量统计），在 `result too large` 与 `TypeError` 连续失败后改写为精简输出；20 次请求、13,607 微美元、无未结算，状态 `turn_limit`。全程没有本地检索命中，也没有调用 `finish`。
- 提示词与工具修复：初版动作示例未含 `reason` 字段，且未说明 `data` 访问方式；前三次自动会话分别因 `invalid reason` 或 `NameError` 终止。随后 RULES 明确 `reason`、先 open、`data['images']` 访问、失败后换动作、避免重复 recall、证据不足时 finish；`deepseek.MODEL` 增加 `HELIADES_MODEL` 覆盖；受限 worker 被 seccomp 终止时返回可读错误。修复后的会话可稳定执行，但 flash 与 v4-pro 在 20 轮内仍会重复失败动作；一次 v4-pro 会话在受限 worker 的 BLAS 系统调用上反复失败后停止。
- 判定：运行、限额、中断恢复、账本与回执核对通过；“自主检索命中、写代码、依据反例修订、冻结或明确弃权”中，写代码与失败驱动修订已出现，检索命中与明确 `finish` 未出现。M0–M3 的无人值守内容验收记为**部分通过**，需要后续用更强模型、更完整的任务脚本或人工回合补一条满足口径的轨迹。

### 分项验收

| 项目 | 结论 |
|---|---|
| M0–M3 工程 | 链路通过：132 项测试、dev 重放 seal 一致、旧盲测逐月复算、新评分入口走独立 worker 并由独立脚本复算、预算/账本/SIGKILL 恢复可用；无人值守内容按上节记为部分通过（有写代码与失败驱动修订，无检索命中与 finish）。 |
| M5 应用 | 独立复验完成；候选跨站排序高于随机，但相对带通的优势未通过锁定判据，候选稿按事前规则更新。 |
| M4 评测 | 本轮未做新的匹配三臂实验（余额与优先级限制）；M4 不作为工程发布条件，留待后续。 |
| Phase 6 | 新复验、复算、候选稿、恢复证据四项齐备；M0–M3 无人值守内容部分通过，严格口径下不能宣布全部验收，其余按移交文档完成。有限样本、站点与基线边界见候选稿。 |

### 成本与未完成事项

- 本轮共 8 次自动会话、81 次请求（含提示词修复与被终止的会话），账本估算合计 44,376 微美元；其中 4 次被终止的会话各留 1 笔 6,000 微美元未结算预留（共 24,000 微美元），未自动重试。密钥账户余额从 9.67 元降至 6.49 元（3.18 元），账本估算不能换算为账单；最终两轮可接受会话本身无未结算。其余实验全部离线，没有其他付费调用。
- 未做：KSO 新批次、活动区独立分组、物理成因、跨站迁移与站点质量指标的独立标定。这些不改变本轮判据，列入后续。
- 复现命令（LF 环境、仓库根目录）：
```bash
python -m heliades seed-registry results/registry.sqlite --configs <LF configs 路径>
python tools/check_phase6.py --plan checkpoint/fresh/plan.json \
  --development packets/development.npz \
  --confirmation checkpoint/fresh/confirmation.npz \
  --registry results/registry.sqlite --out results/out.json
python tools/verify_phase6.py --development packets/development.npz \
  --confirmation checkpoint/fresh/confirmation.npz --report results/out.json
```
