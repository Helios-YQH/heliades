"""Generate the evidence tables and a portable SVG from the independent replay."""

import argparse
from pathlib import Path
from statistics import mean

from .campaign_confirm import sensitivities
from .reproduce_campaign import load, verify


def percent(x):
    return f"{100 * x:.2f}%"


def sign(primary):
    w, l, t = primary["month_wins_losses_ties"]
    return f"{w} 胜、{l} 负、{t} 平，单侧 p = {primary['p']:.5f}"


def plot(blocks):
    """Both panels use the same 0–100% scale. Values are month-weighted."""
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="394" viewBox="0 0 960 394" role="img">',
        "<title>GONG Hα 跨台站排序一致率，两次独立日期检验</title>",
        '<rect width="960" height="394" rx="12" fill="#f5f8fa"/>',
        '<g font-family="system-ui,sans-serif" fill="#10283e">',
    ]

    def label(x, y, s, size=15, weight=400, color="#10283e"):
        parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}">{s}</text>'
        )

    label(26, 38, "GONG Hα   /   月等权排序一致率", 23, 700)
    label(26, 64, "同月任意两天，两个台站是否给出相同的先后排名？并列各计半分。", 15)
    for i, (name, a, b, left, right, primary) in enumerate(blocks):
        y = 100 + i * 134
        label(26, y, name, 17, 700)
        label(529, y, sign(primary), 14, 400, "#3d5467")
        for j, (text, score) in enumerate(((left, a["score"]), (right, b["score"]))):
            yy = y + 15 + j * 36
            label(26, yy + 17, text, 15)
            parts.append(f'<rect x="240" y="{yy}" width="605" height="22" rx="3" fill="#e1e8ee"/>')
            color = ["#087e83", "#667d99"][j]
            parts.append(
                f'<rect x="240" y="{yy}" width="{605 * score:.2f}" height="22" rx="3" fill="{color}"/>'
            )
            label(862, yy + 17, percent(score), 16, 700)
        parts.append(
            f'<path d="M542.5 {y + 11}v66" stroke="#10283e" stroke-dasharray="4 3" stroke-width="1.5"/>'
        )
    label(
        26,
        365,
        "虚线为随机期望 50%。条形表示月平均，胜负与 p 值取决于逐月方向。两次检验各自报告。",
        15,
    )
    return "\n".join(parts + ["</g></svg>", ""])


def build(out, docs):
    verify(out)
    transfer = load(out / "result.json")
    extra = load(out / "confirmed.json")
    a = transfer["controls"]["band"]
    b = transfer["controls"]["area"]
    blocks = [
        (
            "01   2017–2020   Learmonth × Udaipur",
            a,
            b,
            "双尺度反差标准差",
            "暗区面积占比",
            transfer["primary"],
        ),
        (
            "02   2012–2016   Big Bear × Cerro Tololo",
            extra["candidate"],
            extra["baseline"],
            "标准差 / 平均绝对反差¹",
            "双尺度反差标准差",
            extra["primary"],
        ),
    ]
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "campaign.svg").write_text(plot(blocks), encoding="utf-8")
    diagnostics = load(out / "diagnostics.json")
    stream = diagnostics["summary"]
    guard = load(out / "coverage-check.json")
    site = load(out / "site.json")
    secondary = load(out / "originals.json")["tracks"]
    ablations = load(out / "ablation/ablation.json")
    proposals = [
        r
        for key, item in ablations.items()
        for r in item["policies"][key.split("-")[0]]["proposals"].values()
    ]
    counts = sum(1 for r in proposals if r["delta"] is not None and r["delta"] > 0)
    lines = [
        "# 持续科研试验数据表",
        "",
        "> [AI-DRAFT] 由 tools.campaign_report 从通过指纹校验的重放结果生成。完整方法见 [实验协议](12_持续科研与转站检验.md)。",
        "",
        "![两组跨站排序一致率](campaign.svg)",
        "",
        "¹ 分母另加固定常数 0.001。",
        "",
        "## 两次分开的检验",
        "",
        "| 检验 | 配对日期 | 可用月 | 原图月均 | 对照月均 | 月内胜负 |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for index, (_, left, right, _, _, primary) in enumerate(blocks):
        lines.append(
            f"| {index + 1} | {[transfer, extra][index]['dates']} | {left['n_months']} | {percent(left['score'])} | {percent(right['score'])} | {sign(primary)} |"
        )
    lines += [
        "",
        "## 去除单个年份或指定月份后的敏感性",
        "",
        "| 检验 | 去除 | 胜 | 负 | 平 | 单侧 p |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for i, r in enumerate([sensitivities(a, b), extra["omitting"]], 1):
        for m, d in r.items():
            lines.append(
                f"| {i} | {m} | {d['wins']} | {d['losses']} | {d['ties']} | {d['p']:.5f} |"
            )
    lines += [
        "",
        "## 最终提名与事后单列的模型脚本",
        "",
        "下表均在 2017–2020 年评分。原脚本经开发数据筛选，模型可能重写了等价公式。分数是跨站复现能力，不是目标识别率。",
        "",
        "| 轨迹 | 最终提名 | 加模糊 | 单列原脚本 | 加模糊 | 暂停策略收益（百分点） |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for k, v in sorted(transfer["tracks"].items()):
        tail = "— | — | —"
        if k in secondary:
            s = secondary[k]
            tail = f"{percent(s['score'])} | {percent(s['blur'])} | {100 * ablations[k]['cooldown_minus_plain']:+.2f}"
        lines.append(f"| {k} | {percent(v['score'])} | {percent(v['blur'])} | {tail} |")
    gap = mean(r["cooldown_minus_plain"] for r in ablations.values())
    lines += [
        "",
        f"开发期 {len(proposals)} 个模型提交的可执行脚本中，{counts} 个在已分配月份的平均稳健得分超过简化对照。暂停策略的六条轨迹平均变化为 {100 * gap:+.2f} 个百分点。固定方法未参与暂停消融。",
        "",
        "## 单独的 48 个月模型决策轨迹",
        "",
        f"模型产生 {stream['valid_actions']} 个格式有效动作，共尝试 {stream['attempts']} 次。有 {stream['measured']} 个月能评分，实际测量 {len(stream['tracks'])} 类课题。每月先选题、后诊断，最后处置。未取得两天数据的月份只有选题。",
        "",
        "| 课题 | 实测月数 |",
        "|---|---:|",
    ]
    for key, n in sorted(stream["tracks"].items()):
        lines.append(f"| {key} | {n} |")
    lines += [
        "",
        f"测量月等权平均分为 {percent(diagnostics['mean_selected'])}，同月固定双尺度参照为 {percent(diagnostics['mean_fixed'])}。模型选择的简化中，{diagnostics['same_formula']} 次与原式逐字一致。非平局预测命中 {stream['correct']}/{stream['prediction_non_ties']}，恒猜高于随机命中 {diagnostics['constant_above_hits']} 次。",
        "",
        "| 诊断 | 实际选择 | 若逐月全跑，分数降低 | 不变 | 升高 |",
        "|---|---:|---:|---:|---:|",
    ]
    for test, v in sorted(diagnostics["alternatives"].items()):
        lines.append(
            f"| {test} | {stream['diagnostics'].get(test, 0)} | {v.get('lower', 0)} | {v.get('same', 0)} | {v.get('higher', 0)} |"
        )
    lines += [
        "",
        "## 首年选题限制试验",
        "",
        f"在 2022 年的 {guard['summary']['measured']} 个可测月份，先测未试过的候选并禁用逐字相同的简化。共有 {guard['summary']['valid_actions']} 次动作，覆盖 {len(guard['summary']['tracks'])} 项，重复简化 {guard['same_formula']} 次。所选方法均分 {percent(guard['mean_selected'])}，同期固定参照 {percent(guard['mean_fixed'])}。该试验沿用开发样本。",
        "",
        "## KSO 站点模拟",
        "",
        f"共 {site['minutes']} 个分钟窗口，{site['frames']} 帧，{site['status']['close_pair']} 对的时间戳相差不超过 5 秒。全部保留。",
        "",
    ]
    (docs / "13_持续科研数据表.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("replay", type=Path)
    p.add_argument("docs", type=Path)
    args = p.parse_args()
    build(args.replay, args.docs)
