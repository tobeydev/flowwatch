from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query

from app.db import get_conn
from app.utils import normalize_rows

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("/unusual-movements")
def unusual_movements(
    protocol: Literal["all", "uniswap_v3", "ethena_usde", "ethena_usdtb"] = Query("all"),
    metric: Literal["outflow_usd", "inflow_usd", "net_outflow_usd", "gross_flow_usd"] = Query("outflow_usd"),
    lookback_days: int = Query(30, ge=7, le=180, description="Baseline window size (previous N days)."),
    min_history_days: int = Query(14, ge=7, le=180),
    zscore_threshold: float = Query(2.0, ge=0.5, le=10.0),
    min_usd: float = Query(1000.0, ge=0.0),
    limit: int = Query(50, ge=1, le=500),
):
    """Simple rule-based anomaly detector for unusual daily flow movements.

    Rule: flag day where metric_value > mean(previous N days) + zscore_threshold * stddev(previous N days).
    Also returns percentile rank within the baseline window for context.
    """
    if min_history_days > lookback_days:
        min_history_days = lookback_days

    metric_expr = {
        "outflow_usd": "outflow_usd",
        "inflow_usd": "inflow_usd",
        "net_outflow_usd": "GREATEST(outflow_usd - inflow_usd, 0)",  # net outflow magnitude
        "gross_flow_usd": "gross_flow_usd",
    }[metric]

    params: list = []
    proto_filter = ""
    if protocol != "all":
        proto_filter = "WHERE protocol = %s"
        params.append(protocol)
    sql = f"""
    WITH base AS (
      SELECT
        date,
        protocol,
        entity_address,
        entity_label,
        inflow_usd,
        outflow_usd,
        net_flow_usd,
        gross_flow_usd,
        ({metric_expr}) AS metric_value
      FROM public.flowwatch_daily_net_flows_usd
      {proto_filter}
    ),
    hist AS (
      SELECT
        b.*,
        h.metric_value AS hist_value
      FROM base b
      LEFT JOIN base h
        ON h.protocol = b.protocol
       AND h.entity_address = b.entity_address
       AND h.date < b.date
       AND h.date >= (b.date - (%s * INTERVAL '1 day'))::date
    ),
    stats AS (
      SELECT
        date,
        protocol,
        entity_address,
        entity_label,
        inflow_usd,
        outflow_usd,
        net_flow_usd,
        gross_flow_usd,
        metric_value,
        COUNT(hist_value) AS history_days,
        AVG(hist_value) AS baseline_mean,
        STDDEV_SAMP(hist_value) AS baseline_stddev,
        SUM(CASE WHEN hist_value <= metric_value THEN 1 ELSE 0 END)::float / NULLIF(COUNT(hist_value), 0) AS baseline_percentile
      FROM hist
      GROUP BY 1,2,3,4,5,6,7,8,9
    ),
    scored AS (
      SELECT
        *,
        (baseline_mean + (%s::float8) * baseline_stddev) AS threshold_value,
        CASE
          WHEN baseline_stddev IS NULL OR baseline_stddev = 0 THEN NULL
          ELSE (metric_value - baseline_mean) / baseline_stddev
        END AS zscore
      FROM stats
      WHERE history_days >= %s
        AND metric_value >= %s
        AND baseline_stddev IS NOT NULL
        AND baseline_stddev > 0
    )
    SELECT
      date,
      protocol,
      entity_address,
      entity_label,
      metric_value,
      %s::text AS metric,
      history_days,
      baseline_mean,
      baseline_stddev,
      baseline_percentile,
      zscore,
      threshold_value,
      inflow_usd,
      outflow_usd,
      net_flow_usd,
      gross_flow_usd,
      (metric_value > threshold_value) AS is_unusual
    FROM scored
    WHERE metric_value > threshold_value
    ORDER BY zscore DESC NULLS LAST, metric_value DESC
    LIMIT %s
    """

    # param order matches SQL placeholders:
    # [protocol?], lookback_days, zscore_threshold, min_history_days, min_usd, metric(label), limit
    params = []
    if protocol != "all":
        params.append(protocol)
    params.extend([lookback_days, zscore_threshold, min_history_days, min_usd, metric, limit])

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = normalize_rows(cur.fetchall())

    _start = min((r["date"] for r in rows), default=None)
    _end = max((r["date"] for r in rows), default=None)
    date_range = {
        "start_date": _start.isoformat() if hasattr(_start, "isoformat") else _start,
        "end_date": _end.isoformat() if hasattr(_end, "isoformat") else _end,
    }
    return {
        "data": rows,
        "meta": {
            "row_count": len(rows),
            "date_range": date_range,
            "filters": {
                "protocol": protocol,
                "metric": metric,
                "lookback_days": lookback_days,
                "min_history_days": min_history_days,
                "zscore_threshold": zscore_threshold,
                "min_usd": min_usd,
                "limit": limit,
            },
            "source_tables": ["public.flowwatch_daily_net_flows_usd"],
            "calculation_notes": [
                "Deterministic rule-based alert (no LLM): unusual when metric_value > mean(previous lookback window) + zscore_threshold * stddev(previous lookback window).",
                "Baseline uses previous N calendar days per entity (excluding current day); requires min_history_days observations.",
                "metric=net_outflow_usd uses GREATEST(outflow_usd - inflow_usd, 0) to focus on net outflow magnitude.",
                "baseline_percentile is share of baseline observations <= current metric value (simple empirical percentile proxy).",
            ],
        },
    }
