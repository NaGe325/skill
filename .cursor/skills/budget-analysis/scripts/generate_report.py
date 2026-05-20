#!/usr/bin/env python3
"""Render budget_analyzer.py JSON output to a markdown report.

Usage:
    python generate_report.py \\
        --analysis /tmp/analysis.json \\
        --output ./reports/budget_20240115.md
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

VERDICT_LABEL = {
    "natural_growth_on_track": "✅ 自然增长达标",
    "normal_pace": "🟢 正常节奏",
    "mild_lag": "🟡 轻度落后",
    "lagging": "🟠 显著落后",
    "severe_lag": "🔴 严重落后",
}


def _fmt_money(x: float) -> str:
    if x is None:
        return "—"
    return f"¥{x:,.0f}"


def _fmt_pct(x: float, digits: int = 2) -> str:
    if x is None:
        return "—"
    return f"{x * 100:.{digits}f}%"


def _fmt(x: Any, digits: int = 2) -> str:
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:.{digits}f}"
    return str(x)


# ---------------------------------------------------------------------------
# Section renderers
# ---------------------------------------------------------------------------

def _render_header(summary: dict[str, Any], l1: dict[str, Any]) -> str:
    label = VERDICT_LABEL.get(summary["verdict"], summary["verdict"])
    return (
        f"# 预算分析报告 · {summary['cycle']}\n\n"
        f"**截止日期**：{summary['biz_date']}　|　**判定**：{label}\n\n"
        f"> {summary['verdict_action']}\n"
    )


def _render_l1(l1: dict[str, Any]) -> str:
    rows = [
        ("实际 GMV", _fmt_money(l1["actual_gmv"])),
        ("目标 GMV", _fmt_money(l1["target_gmv"])),
        ("GMV 达成率", _fmt_pct(l1["achievement_rate"])),
        ("时间进度比", _fmt_pct(l1["time_progress"])),
        ("达成 − 时间进度", _fmt_pct(l1["delta_vs_progress"])),
        ("差距 GMV", _fmt_money(l1["gap_gmv"])),
        ("时间进度目标 GMV", _fmt_money(l1["time_target_gmv"])),
        ("剩余日均需 GMV", _fmt_money(l1["daily_needed"])),
        ("剩余天数", f"{l1['days_remaining']} / {l1['total_days']}"),
        ("累计预算消耗", _fmt_money(l1["consumed_budget"])),
    ]
    body = "\n".join(f"| {k} | {v} |" for k, v in rows)
    return (
        "## L1 · 目标达成层\n\n"
        "| 指标 | 数值 |\n|------|------|\n"
        f"{body}\n"
    )


def _render_l2(l2: dict[str, Any]) -> str:
    if not l2.get("available"):
        return "## L2 · 策略贡献归因\n\n_数据缺失，跳过此层分析。_\n"

    head = (
        "## L2 · 策略贡献归因\n\n"
        f"- 全域引导 GMV（汇总）：{_fmt_money(l2['total_guided_gmv'])}\n"
        f"- 全域增量 GMV（汇总）：{_fmt_money(l2['total_incremental_gmv'])}\n"
        f"- 叠加修正后贡献：{_fmt_money(l2['cross_tool_contribution_gmv'])}"
        f"（叠加系数 {l2['overlap_coefficient']}）\n"
        f"- 推荐加码方向：**{l2.get('best_add_on_candidate') or '—'}**\n\n"
    )

    header = "| 权益工具 | 层级 | 平台出资 | 引导 GMV | 增量 GMV | 增量 ROI | 渗透率 | 显著性 Z | 置信 |"
    sep = "|----------|------|----------|----------|----------|----------|--------|----------|------|"
    lines = [header, sep]
    for t in l2["tools"]:
        lines.append("| {tool} | {layer} | {funded} | {guided} | {inc} | {roi} | {pen} | {z} | {sig} |".format(
            tool=t["tool"],
            layer=t["layer"],
            funded="是" if t["is_platform_funded"] else "否",
            guided=_fmt_money(t["guided_gmv"]),
            inc=_fmt_money(t["incremental_gmv"]) if t["incremental_gmv"] is not None else "—",
            roi=_fmt(t["incremental_roi"], 2),
            pen=_fmt_pct(t["penetration"]) if t["penetration"] is not None else "—",
            z=_fmt(t["z_value"], 2),
            sig="✅" if t["significant"] else "—",
        ))
    return head + "\n".join(lines) + "\n"


def _render_l3(l3: dict[str, Any]) -> str:
    if not l3.get("available"):
        return "## L3 · 动作效率拆解\n\n_数据缺失，跳过此层分析。_\n"

    c = l3["current"]
    y = l3["yoy"]
    chg = l3["yoy_change"]
    factor_labels = {
        "exposure_uv": "曝光 UV",
        "claim_rate": "领取率",
        "conversion_rate": "转化率",
        "aov": "笔单价",
        "frequency": "购买频次",
    }
    rows = []
    for f, label in factor_labels.items():
        cur = c[f]
        prev = y[f]
        change = chg[f]
        if f in ("claim_rate", "conversion_rate"):
            cur_s, prev_s = _fmt_pct(cur), _fmt_pct(prev)
        elif f == "aov":
            cur_s, prev_s = _fmt_money(cur), _fmt_money(prev)
        else:
            cur_s, prev_s = _fmt(cur, 2), _fmt(prev, 2)
        marker = "🔴" if f == l3["anomaly_factor"] else ""
        rows.append(f"| {marker} {label} | {cur_s} | {prev_s} | {_fmt_pct(change)} |")

    head = (
        "## L3 · 动作效率拆解\n\n"
        f"**异常因子**：{factor_labels[l3['anomaly_factor']]}　"
        f"**建议动作**：{l3['anomaly_action']}\n\n"
    )
    table = (
        "| 因子 | 当前 | 同比 | 同比变化 |\n"
        "|------|------|------|----------|\n"
        + "\n".join(rows)
    )

    alarms = ""
    if l3["alarms"]:
        alarms = "\n\n**触发告警的因子**：\n" + "\n".join(
            f"- {factor_labels[a['factor']]} 同比 {_fmt_pct(a['yoy_change'])} "
            f"(阈值 {_fmt_pct(a['threshold'])})"
            for a in l3["alarms"]
        )

    return head + table + alarms + "\n"


def _render_recommendations(recs: list[dict[str, Any]]) -> str:
    if not recs:
        return ""
    lines = ["## 加码建议 & 落地动作", ""]
    for i, r in enumerate(recs, 1):
        lines.append(f"**{i}. {r['title']}**")
        lines.append("")
        lines.append(r["detail"])
        lines.append("")
    return "\n".join(lines)


def _render_footer(thresholds: dict[str, Any]) -> str:
    return (
        "\n---\n"
        "_本报告由 `budget-analysis` skill 自动生成。_\n"
        "_阈值配置见 `scripts/budget_analyzer.py` 的 `THRESHOLDS`。_\n"
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def render(analysis: dict[str, Any]) -> str:
    sections = [
        _render_header(analysis["summary"], analysis["l1"]),
        _render_l1(analysis["l1"]),
        _render_l2(analysis["l2"]),
        _render_l3(analysis["l3"]),
        _render_recommendations(analysis["recommendations"]),
        _render_footer(analysis.get("thresholds", {})),
    ]
    return "\n".join(sections)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Render budget analysis JSON to markdown")
    p.add_argument("--analysis", required=True, help="analysis JSON path")
    p.add_argument("--output", help="output .md path. Default: stdout")
    args = p.parse_args(argv)

    data = json.loads(Path(args.analysis).read_text(encoding="utf-8"))
    md = render(data)
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
        print(f"Wrote report -> {args.output}")
    else:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
