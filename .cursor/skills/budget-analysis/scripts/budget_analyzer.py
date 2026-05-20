#!/usr/bin/env python3
"""Budget analysis compute engine for the budget-analysis skill.

Consumes JSON outputs from query_odps.py for L1/L2/L3 and applies the formulas
defined in reference.md to produce a structured diagnosis:

    {
      "summary": {...},
      "l1": {...},
      "l2": [...],
      "l3": {...},
      "recommendations": [...]
    }

The output JSON is then fed to generate_report.py for rendering.

All thresholds live in THRESHOLDS at the top of the file; tweak there rather
than threading config through call sites.

Usage:
    python budget_analyzer.py \\
        --l1 /tmp/L1.json \\
        --l2 /tmp/L2.json \\          # optional
        --l3 /tmp/L3.json \\          # optional
        --target-gmv 100000000 \\
        --consumed-budget 3000000 \\
        --biz-date 20240115 \\
        --cycle-start 20240101 \\
        --cycle-end 20240131 \\
        --output /tmp/analysis.json
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import date, datetime
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Tunable thresholds (mirror reference.md)
# ---------------------------------------------------------------------------

THRESHOLDS = {
    # L1 verdict bands (达成率 - 时间进度比)
    "L1_ON_TRACK_BAND": 0.02,        # ±2% counted as on-track
    "L1_MILD_LAG": -0.02,            # 轻度落后 down to -5%
    "L1_SEVERE_LAG": -0.05,          # 显著落后线

    # Significance
    "Z_95": 1.96,
    "Z_99": 2.58,

    # L2 health
    "INCREMENTAL_ROI_FLOOR": 2.0,
    "PENETRATION_HEALTHY_MIN": 0.15,
    "PENETRATION_HEALTHY_MAX": 0.35,

    # L3 funnel health
    "CLAIM_RATE_HEALTHY": 0.30,
    "CONVERSION_RATE_HEALTHY": 0.20,

    # Same-period YoY drop alarms (per factor)
    "L3_EXPOSURE_DROP": -0.10,
    "L3_CLAIM_DROP": -0.05,
    "L3_CONVERSION_DROP": -0.05,
    "L3_AOV_DROP": -0.10,
    "L3_FREQ_DROP": -0.05,

    # Overlap coefficient when summing benefit contributions
    "OVERLAP_COEFFICIENT": 0.85,
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_yyyymmdd(s: str) -> date:
    return datetime.strptime(s, "%Y%m%d").date()


def _safe_div(a: float, b: float, default: float = 0.0) -> float:
    return a / b if b else default


def _round(x: float, n: int = 2) -> float:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return 0.0
    return round(x, n)


def _pct(x: float, n: int = 2) -> str:
    return f"{_round(x * 100, n)}%"


def _load_json(path: str | None) -> Any:
    if not path:
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# L1 · 目标达成
# ---------------------------------------------------------------------------

def analyze_l1(
    l1_rows: list[dict[str, Any]],
    *,
    target_gmv: float,
    consumed_budget: float,
    biz_date: str,
    cycle_start: str,
    cycle_end: str,
) -> dict[str, Any]:
    """Apply formulas 1-5 and produce verdict band."""
    actual_gmv = sum(float(r.get("gmv", 0) or 0) for r in (l1_rows or []))

    d_biz = _parse_yyyymmdd(biz_date)
    d_start = _parse_yyyymmdd(cycle_start)
    d_end = _parse_yyyymmdd(cycle_end)

    total_days = (d_end - d_start).days + 1
    days_passed = (d_biz - d_start).days + 1
    days_remaining = max(total_days - days_passed, 0)

    achievement_rate = _safe_div(actual_gmv, target_gmv)
    time_progress = _safe_div(days_passed, total_days)
    gap_gmv = target_gmv - actual_gmv
    time_target_gmv = target_gmv * time_progress
    daily_needed = _safe_div(gap_gmv, days_remaining)

    delta = achievement_rate - time_progress
    if delta >= THRESHOLDS["L1_ON_TRACK_BAND"]:
        verdict = "natural_growth_on_track"
        action = "无需追加投资，可考虑收缩或优化效率"
    elif delta >= -THRESHOLDS["L1_ON_TRACK_BAND"]:
        verdict = "normal_pace"
        action = "维持现状，密切观察"
    elif delta >= THRESHOLDS["L1_MILD_LAG"]:
        verdict = "mild_lag"
        action = "启动 L2/L3 诊断，确认加码方向"
    elif delta >= THRESHOLDS["L1_SEVERE_LAG"]:
        verdict = "lagging"
        action = "需要加码，进入 L2 加码方向决策"
    else:
        verdict = "severe_lag"
        action = "立即加码，并触发短周期预算追加"

    return {
        "actual_gmv": _round(actual_gmv),
        "target_gmv": _round(target_gmv),
        "achievement_rate": _round(achievement_rate, 4),
        "time_progress": _round(time_progress, 4),
        "gap_gmv": _round(gap_gmv),
        "time_target_gmv": _round(time_target_gmv),
        "daily_needed": _round(daily_needed),
        "days_passed": days_passed,
        "days_remaining": days_remaining,
        "total_days": total_days,
        "consumed_budget": _round(consumed_budget),
        "verdict": verdict,
        "verdict_action": action,
        "delta_vs_progress": _round(delta, 4),
    }


# ---------------------------------------------------------------------------
# L2 · 策略贡献归因
# ---------------------------------------------------------------------------

def analyze_l2(
    l2_rows: list[dict[str, Any]] | None,
    *,
    overall_gmv: float,
) -> dict[str, Any]:
    """Apply formulas 6-11. Expected row schema (per benefit tool):

        {
          "tool": "manjian_redpacket",     # 满减红包/消费券/品类券/货补 etc.
          "layer": "base" | "overlay",     # base 层 / 叠加层
          "is_platform_funded": "Y"|"N",  # 平台是否出资
          "guided_gmv": float,
          "control_gmv": float,            # 对照组同期 GMV（可空）
          "consumed_budget": float,
          "n_treatment": int,              # 发券组用户数（用于显著性）
          "n_control": int,                # 对照组用户数
        }
    """
    if not l2_rows:
        return {"available": False, "reason": "no_l2_data"}

    breakdown: list[dict[str, Any]] = []
    total_guided = 0.0
    total_incremental = 0.0

    for row in l2_rows:
        tool = row.get("tool")
        layer = row.get("layer", "base")
        funded = (row.get("is_platform_funded") or "Y").upper() == "Y"

        guided_gmv = float(row.get("guided_gmv", 0) or 0)
        control_gmv = row.get("control_gmv")
        budget = float(row.get("consumed_budget", 0) or 0)

        incremental_gmv = None
        incremental_roi = None
        z_value = None
        if control_gmv is not None:
            control_gmv = float(control_gmv)
            n1 = float(row.get("n_treatment", 0) or 0)
            n2 = float(row.get("n_control", 0) or 0)

            # Normalize to per-user then project onto treatment population.
            # This handles unequal sample sizes (treatment ≠ control).
            if n1 > 0 and n2 > 0:
                m1 = guided_gmv / n1
                m2 = control_gmv / n2
                incremental_gmv = (m1 - m2) * n1

                v1 = float(row.get("var_treatment") or m1)
                v2 = float(row.get("var_control") or m2)
                se_sq = v1 / n1 + v2 / n2
                z_value = (m1 - m2) / math.sqrt(se_sq) if se_sq > 0 else None
            else:
                # Sample sizes missing → fall back to raw subtraction (assume equal)
                incremental_gmv = guided_gmv - control_gmv

            incremental_roi = _safe_div(incremental_gmv, budget) if funded else None

        penetration = _safe_div(guided_gmv, overall_gmv) if overall_gmv else None

        breakdown.append({
            "tool": tool,
            "layer": layer,
            "is_platform_funded": funded,
            "guided_gmv": _round(guided_gmv),
            "incremental_gmv": _round(incremental_gmv) if incremental_gmv is not None else None,
            "incremental_roi": _round(incremental_roi, 3) if incremental_roi is not None else None,
            "penetration": _round(penetration, 4) if penetration is not None else None,
            "consumed_budget": _round(budget),
            "z_value": _round(z_value, 3) if z_value is not None else None,
            "significant": (z_value is not None and abs(z_value) >= THRESHOLDS["Z_95"]),
        })

        total_guided += guided_gmv
        if incremental_gmv is not None:
            total_incremental += incremental_gmv

    # Aggregate cross-tool contribution with overlap coefficient
    cross_tool_contribution = total_guided * THRESHOLDS["OVERLAP_COEFFICIENT"]

    # Per-tool incremental share
    for item in breakdown:
        share = _safe_div(item.get("incremental_gmv") or 0, total_incremental)
        item["incremental_share"] = _round(share, 4)

    # Sort by incremental ROI desc to surface best add-on candidate
    funded_funded = [
        b for b in breakdown
        if b["is_platform_funded"] and b["incremental_roi"] is not None
    ]
    funded_funded.sort(key=lambda b: b["incremental_roi"] or 0, reverse=True)

    return {
        "available": True,
        "tools": breakdown,
        "total_guided_gmv": _round(total_guided),
        "total_incremental_gmv": _round(total_incremental),
        "cross_tool_contribution_gmv": _round(cross_tool_contribution),
        "overlap_coefficient": THRESHOLDS["OVERLAP_COEFFICIENT"],
        "best_add_on_candidate": funded_funded[0]["tool"] if funded_funded else None,
    }


# ---------------------------------------------------------------------------
# L3 · 动作效率拆解
# ---------------------------------------------------------------------------

def analyze_l3(l3_rows: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Apply formulas 12-16. Expected row schema (current vs YoY):

        {
          "exposure_uv": float,           # 曝光 UV
          "claim_uv": float,              # 领取 UV
          "redeem_orders": int,           # 核销订单数
          "redeem_users": int,            # 独立核销用户数
          "guided_amount": float,         # 权益订单总金额
          "exposure_uv_yoy": float,
          "claim_uv_yoy": float,
          "redeem_orders_yoy": int,
          "redeem_users_yoy": int,
          "guided_amount_yoy": float,
        }

    Returns the funnel breakdown + 异常因子 highlight.
    """
    if not l3_rows:
        return {"available": False, "reason": "no_l3_data"}

    # Aggregate (in case rows are split by tool/segment)
    agg = {k: 0.0 for k in (
        "exposure_uv", "claim_uv", "redeem_orders", "redeem_users", "guided_amount",
        "exposure_uv_yoy", "claim_uv_yoy", "redeem_orders_yoy", "redeem_users_yoy",
        "guided_amount_yoy",
    )}
    for row in l3_rows:
        for k in agg:
            agg[k] += float(row.get(k, 0) or 0)

    def funnel(suffix: str) -> dict[str, float]:
        exp = agg[f"exposure_uv{suffix}"]
        clm = agg[f"claim_uv{suffix}"]
        rdm = agg[f"redeem_orders{suffix}"]
        rdu = agg[f"redeem_users{suffix}"]
        amt = agg[f"guided_amount{suffix}"]
        return {
            "exposure_uv": exp,
            "claim_uv": clm,
            "redeem_orders": rdm,
            "redeem_users": rdu,
            "guided_amount": amt,
            "claim_rate": _safe_div(clm, exp),
            "conversion_rate": _safe_div(rdm, clm),
            "aov": _safe_div(amt, rdm),
            "frequency": _safe_div(rdm, rdu),
        }

    current = funnel("")
    yoy = funnel("_yoy")

    # Per-factor YoY change
    factors = ("exposure_uv", "claim_rate", "conversion_rate", "aov", "frequency")
    yoy_change: dict[str, float] = {}
    for f in factors:
        yoy_change[f] = _safe_div(current[f] - yoy[f], yoy[f]) if yoy[f] else 0.0

    # Identify anomaly: factor with biggest drop (most negative)
    anomaly_factor = min(factors, key=lambda f: yoy_change[f])

    factor_to_drop_threshold = {
        "exposure_uv": THRESHOLDS["L3_EXPOSURE_DROP"],
        "claim_rate": THRESHOLDS["L3_CLAIM_DROP"],
        "conversion_rate": THRESHOLDS["L3_CONVERSION_DROP"],
        "aov": THRESHOLDS["L3_AOV_DROP"],
        "frequency": THRESHOLDS["L3_FREQ_DROP"],
    }

    alarms = [
        {
            "factor": f,
            "yoy_change": _round(yoy_change[f], 4),
            "threshold": thr,
        }
        for f, thr in factor_to_drop_threshold.items()
        if yoy_change[f] <= thr
    ]

    factor_to_action = {
        "exposure_uv": "增加投放点位，扩大人群圈选",
        "claim_rate": "提升权益面额，降低门槛或增加张数",
        "conversion_rate": "降门槛、提折扣率，检查核销链路",
        "aov": "调整人群圈选匹配购买力，或抬高门槛",
        "frequency": "扩触点布点，启用增发逻辑",
    }

    return {
        "available": True,
        "current": {k: _round(v, 4) if k.endswith(("_rate", "frequency", "aov")) else _round(v) for k, v in current.items()},
        "yoy": {k: _round(v, 4) if k.endswith(("_rate", "frequency", "aov")) else _round(v) for k, v in yoy.items()},
        "yoy_change": yoy_change,
        "anomaly_factor": anomaly_factor,
        "anomaly_action": factor_to_action[anomaly_factor],
        "alarms": alarms,
    }


# ---------------------------------------------------------------------------
# Recommendations · 落地动作
# ---------------------------------------------------------------------------

def build_recommendations(l1: dict[str, Any], l2: dict[str, Any], l3: dict[str, Any]) -> list[dict[str, Any]]:
    """Combine L1/L2/L3 verdicts into concrete add-on recommendations."""
    recs: list[dict[str, Any]] = []

    if l1["verdict"] in ("natural_growth_on_track", "normal_pace"):
        recs.append({
            "type": "no_action",
            "title": "保持现节奏",
            "detail": l1["verdict_action"],
        })
        return recs

    # Compute add-on budget = gap_gmv / average incremental ROI
    avg_roi = None
    if l2.get("available"):
        funded_rois = [t["incremental_roi"] for t in l2["tools"]
                       if t["is_platform_funded"] and t["incremental_roi"] is not None]
        if funded_rois:
            avg_roi = sum(funded_rois) / len(funded_rois)

    if avg_roi and avg_roi > 0:
        suggested_budget = l1["gap_gmv"] / avg_roi
        recs.append({
            "type": "budget_add",
            "title": "预算追加建议",
            "detail": (
                f"差距 GMV ¥{l1['gap_gmv']:,.0f} ÷ 平均增量 ROI {avg_roi:.2f} "
                f"= 建议追加预算 ¥{suggested_budget:,.0f}"
            ),
            "suggested_budget": _round(suggested_budget),
            "avg_incremental_roi": _round(avg_roi, 3),
        })
    else:
        recs.append({
            "type": "budget_add",
            "title": "预算追加建议",
            "detail": (
                "L2 增量 ROI 数据缺失，无法精确测算追加预算。"
                "默认建议按差距 GMV 的 30% 申请短周期加码。"
            ),
            "suggested_budget": _round(l1["gap_gmv"] * 0.3),
        })

    if l2.get("available") and l2.get("best_add_on_candidate"):
        best = next(t for t in l2["tools"] if t["tool"] == l2["best_add_on_candidate"])
        recs.append({
            "type": "tool_direction",
            "title": "加码方向",
            "detail": (
                f"建议加码 [{best['tool']}]：当前增量 ROI {best['incremental_roi']}，"
                f"渗透率 {_pct(best['penetration'] or 0)}，"
                f"显著性 Z={best['z_value']} "
                f"({'置信' if best['significant'] else '需扩大样本'})"
            ),
            "tool": best["tool"],
            "incremental_roi": best["incremental_roi"],
            "significant": best["significant"],
        })

    if l3.get("available"):
        recs.append({
            "type": "lever_action",
            "title": "动作效率调控",
            "detail": (
                f"漏斗异常因子：{l3['anomaly_factor']}（同比 "
                f"{_pct(l3['yoy_change'][l3['anomaly_factor']])}）。"
                f"建议：{l3['anomaly_action']}"
            ),
            "anomaly_factor": l3["anomaly_factor"],
            "anomaly_action": l3["anomaly_action"],
        })

    recs.append({
        "type": "process",
        "title": "落地流程提示",
        "detail": (
            "1) 财务/业务确认 → 2) 触发预算追加 → 3) 算法运筹 ODPS（小时级）→ "
            "4) igraph 索引切换 → 5) T+2h 验证生效 → 6) 持续追踪效果"
        ),
    })
    return recs


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def analyze(
    *,
    l1_rows: list[dict[str, Any]],
    l2_rows: list[dict[str, Any]] | None,
    l3_rows: list[dict[str, Any]] | None,
    target_gmv: float,
    consumed_budget: float,
    biz_date: str,
    cycle_start: str,
    cycle_end: str,
) -> dict[str, Any]:
    l1 = analyze_l1(
        l1_rows,
        target_gmv=target_gmv,
        consumed_budget=consumed_budget,
        biz_date=biz_date,
        cycle_start=cycle_start,
        cycle_end=cycle_end,
    )
    l2 = analyze_l2(l2_rows, overall_gmv=l1["actual_gmv"])
    l3 = analyze_l3(l3_rows)
    recs = build_recommendations(l1, l2, l3)

    return {
        "summary": {
            "biz_date": biz_date,
            "cycle": f"{cycle_start} - {cycle_end}",
            "verdict": l1["verdict"],
            "verdict_action": l1["verdict_action"],
        },
        "l1": l1,
        "l2": l2,
        "l3": l3,
        "recommendations": recs,
        "thresholds": THRESHOLDS,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Budget analysis compute engine")
    p.add_argument("--l1", required=True, help="L1 query JSON output")
    p.add_argument("--l2", help="L2 query JSON output (optional)")
    p.add_argument("--l3", help="L3 query JSON output (optional)")
    p.add_argument("--target-gmv", type=float, required=True)
    p.add_argument("--consumed-budget", type=float, required=True)
    p.add_argument("--biz-date", required=True, help="yyyymmdd")
    p.add_argument("--cycle-start", required=True, help="yyyymmdd")
    p.add_argument("--cycle-end", required=True, help="yyyymmdd")
    p.add_argument("--output", help="Where to write analysis JSON. Default: stdout.")
    args = p.parse_args(argv)

    result = analyze(
        l1_rows=_load_json(args.l1) or [],
        l2_rows=_load_json(args.l2),
        l3_rows=_load_json(args.l3),
        target_gmv=args.target_gmv,
        consumed_budget=args.consumed_budget,
        biz_date=args.biz_date,
        cycle_start=args.cycle_start,
        cycle_end=args.cycle_end,
    )

    payload = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    if args.output:
        Path(args.output).write_text(payload, encoding="utf-8")
        print(f"Wrote analysis -> {args.output}")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
