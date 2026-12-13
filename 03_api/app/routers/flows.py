from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Query

from app.db import get_conn
from app.utils import normalize_rows

router = APIRouter(prefix="/flows", tags=["flows"])


@router.get("/protocol")
def get_protocol_flows(
    protocol: Literal["all", "uniswap_v3", "ethena_usde", "ethena_usdtb"] = Query("all"),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    entity_address: str | None = Query(None, description="Pool address or token address (lower/0x)."),
    limit: int = Query(500, ge=1, le=5000),
):
    """Daily inflow/outflow/net USD flows by tracked protocol entity (pool/token)."""
    filters = []
    params: list = []
    if protocol != "all":
        filters.append("protocol = %s")
        params.append(protocol)
    if start_date:
        filters.append("date >= %s")
        params.append(start_date)
    if end_date:
        filters.append("date <= %s")
        params.append(end_date)
    if entity_address:
        filters.append("lower(entity_address) = lower(%s)")
        params.append(entity_address)

    where_sql = f"WHERE {' AND '.join(filters)}" if filters else ""
    params.append(limit)

    sql = f"""
    SELECT
      date,
      protocol,
      entity_address,
      entity_label,
      inflow_usd,
      outflow_usd,
      net_flow_usd,
      gross_flow_usd,
      inflow_event_count,
      outflow_event_count
    FROM public.flowwatch_daily_net_flows_usd
    {where_sql}
    ORDER BY date DESC, protocol, entity_label
    LIMIT %s
    """

    count_sql = f"""
    SELECT MIN(date) AS start_date, MAX(date) AS end_date, COUNT(*) AS total_rows
    FROM public.flowwatch_daily_net_flows_usd
    {where_sql}
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(count_sql, params[:-1])  # no limit
            bounds = cur.fetchone()
            cur.execute(sql, params)
            rows = normalize_rows(cur.fetchall())

    actual_start = bounds["start_date"] if bounds else None
    actual_end = bounds["end_date"] if bounds else None
    total_rows = int(bounds["total_rows"]) if bounds and bounds["total_rows"] is not None else len(rows)
    return {
        "data": rows,
        "meta": {
            "row_count": len(rows),
            "total_matching_rows": total_rows,
            "filters": {
                "protocol": protocol,
                "start_date": start_date.isoformat() if start_date else None,
                "end_date": end_date.isoformat() if end_date else None,
                "entity_address": entity_address,
                "limit": limit,
            },
            "date_range": {
                "start_date": actual_start.isoformat() if hasattr(actual_start, "isoformat") else actual_start,
                "end_date": actual_end.isoformat() if hasattr(actual_end, "isoformat") else actual_end,
            },
            "source_tables": [
                "public.flowwatch_daily_net_flows_usd",
                "public.uniswap_v3_daily_net_flow_usd",
                "public.ethena_usde_daily_net_flow_usd",
                "public.ethena_usdtb_daily_net_flow_usd",
            ],
            "calculation_notes": [
                "net_flow_usd = inflow_usd - outflow_usd",
                "gross_flow_usd = inflow_usd + outflow_usd (liquidity mint/burn or mint/burn proxy gross, not total ERC20 transfer volume)",
                "Uniswap V3 flows are Mint/Burn USD values per pool/day; Ethena flows are zero-address mint/burn proxy transfers valued in USD.",
            ],
        },
    }


@router.get("/top-outflows")
def get_top_outflows(
    days: int = Query(7, ge=1, le=365),
    protocol: Literal["all", "uniswap_v3", "ethena_usde", "ethena_usdtb"] = Query("all"),
    limit: int = Query(20, ge=1, le=200),
):
    """Largest USD outflows in the last N available data days (per entity)."""
    filters = []
    params: list = []
    if protocol != "all":
        filters.append("protocol = %s")

    extra_where = f"AND {' AND '.join(filters)}" if filters else ""

    # SQL placeholder order: days window, optional protocol filter, limit
    params.append(days)
    if protocol != "all":
        params.append(protocol)
    params.append(limit)

    sql = f"""
    WITH bounds AS (
      SELECT MAX(date) AS max_date FROM public.flowwatch_daily_net_flows_usd
    ), windowed AS (
      SELECT
        f.protocol,
        f.entity_address,
        f.entity_label,
        SUM(f.outflow_usd) AS outflow_usd,
        SUM(f.inflow_usd) AS inflow_usd,
        SUM(f.net_flow_usd) AS net_flow_usd,
        SUM(f.gross_flow_usd) AS gross_flow_usd,
        SUM(f.outflow_event_count) AS outflow_event_count,
        SUM(f.inflow_event_count) AS inflow_event_count,
        MIN(f.date) AS window_start,
        MAX(f.date) AS window_end
      FROM public.flowwatch_daily_net_flows_usd f
      JOIN bounds b ON TRUE
      WHERE f.date >= (b.max_date - (%s - 1) * INTERVAL '1 day')::date
        AND b.max_date IS NOT NULL
        {extra_where}
      GROUP BY f.protocol, f.entity_address, f.entity_label
    )
    SELECT * FROM windowed
    ORDER BY outflow_usd DESC NULLS LAST
    LIMIT %s
    """

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT MAX(date) AS max_date FROM public.flowwatch_daily_net_flows_usd")
            bounds = cur.fetchone()
            cur.execute(sql, params)
            rows = normalize_rows(cur.fetchall())

    max_date = bounds["max_date"] if bounds else None
    window_start = (max_date.toordinal() - (days - 1)) if max_date else None
    # compute in python safely
    from datetime import timedelta
    start_date = (max_date - timedelta(days=days - 1)) if max_date else None

    return {
        "data": rows,
        "meta": {
            "row_count": len(rows),
            "date_range": {
                "start_date": start_date.isoformat() if start_date else None,
                "end_date": max_date.isoformat() if max_date else None,
            },
            "window": {
                "days": days,
                "start_date": start_date.isoformat() if start_date else None,
                "end_date": max_date.isoformat() if max_date else None,
            },
            "filters": {"protocol": protocol, "limit": limit},
            "source_tables": ["public.flowwatch_daily_net_flows_usd"],
            "calculation_notes": [
                "Window is based on MAX(date) present in flowwatch_daily_net_flows_usd (data-relative, not wall-clock).",
                "Outflows are summed daily USD outflow values for each tracked entity in the window.",
            ],
        },
    }
