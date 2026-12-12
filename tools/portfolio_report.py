"""Audit a complete portfolio against its annual packets and export a review queue."""

import argparse
import csv
import json
import sqlite3
from pathlib import Path

from heliades.portfolio import POLICIES, evaluate, packet, read_rounds, summary


def write_report(folder, packets):
    runs = {}
    rows = {}
    for year in range(2023, 2027):
        records = json.loads((packets / f"{year}.json").read_text())
        rows[year] = (packet(records, year), {r["date"]: r for r in records})
    for policy in POLICIES:
        with sqlite3.connect(
            (folder / f"{policy}.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        ) as db:
            runs[policy] = read_rounds(db)
        if len(runs[policy]) != len(rows):
            raise ValueError("study incomplete")
        expected = []
        for entry in runs[policy]:
            batch = entry["batch"]
            if entry["policy"] != policy or batch != rows[batch["year"]][0]:
                raise ValueError("mismatched annual batch")
            if [evaluate(t, batch["counts"][t["id"]]) for t in expected] != entry["results"]:
                raise ValueError("result differs from frozen tests")
            expected = entry["plan"]["tests"]

    lines = [
        "# GONG 跨年课题记录",
        "",
        "[AI-DRAFT] 历史回放，模型原文不作为计数依据。",
        "",
        "| 策略 | 已检验 | 不同课题 | 达阈值 | 当前记录估算 USD |",
        "|---|---:|---:|---:|---:|",
    ]
    detail = []
    for policy, entries in runs.items():
        s = summary(entries)
        lines.append(
            f"| {policy} | {s['tests']} | {s['distinct']} | {s['supported']} | {s['cost_usd']:.7f} |"
        )
        for e in entries:
            year = e["batch"]["year"]
            for t in e["results"]:
                p = "—" if t["p"] is None else f"{t['p']:.5f}"
                detail.append(
                    f"| {policy} | {year} | {t['id']} | {t['direction']} | {t['matches']}/{t['n']} | {p} | {t['status']} |"
                )
    lines.extend(
        [
            "",
            "重放不产生模型费用。相同试验跨策略共享观测，不能相加作为独立证据。",
            "",
            "| 策略 | 验证年 | 课题 | 预定方向 | 符合月份 | 单侧 p | 结果 |",
            "|---|---:|---|---|---:|---:|---|",
            *detail,
        ]
    )
    audit = []
    for batch, index in rows.values():
        for first, second in batch["audit_pairs"]:
            a, b = index[first], index[second]
            diff = {
                k: b[k] - a[k] for k in ("core_bright", "core_dark", "ring_bright", "ring_dark")
            }
            for r in [a, b]:
                audit.append({"date": r["date"], "sha256": r["sha256"], "url": r["url"], **diff})
    with (folder / "review.tsv").open("w") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "date",
                "sha256",
                "url",
                "core_bright",
                "core_dark",
                "ring_bright",
                "ring_dark",
            ],
            delimiter="\t",
        )
        writer.writeheader()
        writer.writerows(audit)
    lines.extend(
        [
            "",
            "## 复核建议",
            "",
            f"优先复核 {len(audit) // 2} 个月的 {len(audit)} 帧。见 [复核清单](review.tsv)。数值列为月内 17 日减 2 日，两个日期共享同一组差值。保留全部原图。",
        ]
    )
    (folder / "report.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("packets", type=Path)
    args = parser.parse_args()
    write_report(args.directory, args.packets)
