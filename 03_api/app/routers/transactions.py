from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Query

from app.db import get_conn
from app.utils import normalize_rows

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("/major")
def get_major_transactions(
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    days: int | None = Query(None, ge=1, le=365, description="Alternative to start/end: last N available data days."),
    protocol: Literal["all", "uniswap_v3", "ethena_usde", "ethena_usdtb"] = Query("all"),
    direction: Literal["all", "inflow", "outflow"] = Query("all"),
    entity_address: str | None = Query(None, description="Pool/token address"),
    min_usd: float | None = Query(None, ge=0),
    limit: int = Query(50, ge=1, le=500),
):
    """Top USD flow transactions/events driving flows (evidence layer)."""
    params: list = []
    where = []

    # Resolve date window
    window_cte = ""
    if days is not None and (start_date is None and end_date is None):
        window_cte = """
        WITH bounds AS (
          SELECT MAX(day_utc) AS max_day FROM public.flowwatch_major_flow_txs_usd
        )
        """
        where.append("day_utc >= ((SELECT max_day FROM bounds) - (%s - 1) * INTERVAL '1 day')::date")
        where.append("(SELECT max_day FROM bounds) IS NOT NULL")
        params.append(days)
    else:
        if start_date:
            where.append("day_utc >= %s")
            params.append(start_date)
        if end_date:
            where.append("day_utc <= %s")
            params.append(end_date)

    if protocol != "all":
        where.append("protocol = %s")
        params.append(protocol)
    if direction != "all":
        where.append("direction = %s")
        params.append(direction)
    if entity_address:
        where.append("lower(entity_address) = lower(%s)")
        params.append(entity_address)
    if min_usd is not None:
        where.append("usd_value >= %s")
        params.append(min_usd)

    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
    params.append(limit)

    sql = f"""
    {window_cte}
    SELECT
      day_utc,
      block_number,
      block_timestamp,
      tx_hash,
      log_index,
      protocol,
      entity_address,
      entity_label,
      flow_type,
      direction,
      usd_value,
      amount_leg0,
      symbol_leg0,
      amount_leg1,
      symbol_leg1
    FROM public.flowwatch_major_flow_txs_usd
    {where_sql}
    ORDER BY usd_value DESC NULLS LAST, block_timestamp DESC
    LIMIT %s
    """

    # also fetch effective bounds for meta when days mode used
    bounds = None
    with get_conn() as conn:
        with conn.cursor() as cur:
            if days is not None and start_date is None and end_date is None:
                cur.execute("SELECT MAX(day_utc) AS max_day FROM public.flowwatch_major_flow_txs_usd")
                bounds = cur.fetchone()
            cur.execute(sql, params)
            rows = normalize_rows(cur.fetchall())

    effective_start = start_date.isoformat() if start_date else None
    effective_end = end_date.isoformat() if end_date else None
    if bounds and bounds.get("max_day") and days is not None and start_date is None and end_date is None:
        max_day = bounds["max_day"]
        from datetime import timedelta
        effective_end = max_day.isoformat()
        effective_start = (max_day - timedelta(days=days - 1)).isoformat()

    return {
        "data": rows,
        "meta": {
            "row_count": len(rows),
            "filters": {
                "start_date": start_date.isoformat() if start_date else None,
                "end_date": end_date.isoformat() if end_date else None,
                "days": days,
                "protocol": protocol,
                "direction": direction,
                "entity_address": entity_address,
                "min_usd": min_usd,
                "limit": limit,
            },
            "date_range": {"start_date": effective_start, "end_date": effective_end},
            "effective_date_range": {"start_date": effective_start, "end_date": effective_end},
            "source_tables": [
                "public.flowwatch_major_flow_txs_usd",
                "public.uniswap_v3_mint_usd_tx",
                "public.uniswap_v3_burn_usd_tx",
                "public.ethena_usde_mint_usd_tx",
                "public.ethena_usde_burn_usd_tx",
                "public.ethena_usdtb_mint_usd_tx",
                "public.ethena_usdtb_burn_usd_tx",
            ],
            "calculation_notes": [
                "Each row is a single onchain flow event (mint/burn or mint/burn-proxy transfer) with USD valuation joined from token_prices by UTC day.",
                "Ranking is by usd_value DESC; this is an evidence layer for which transactions/events drove flows.",
                "If days is provided without start/end, window is relative to MAX(day_utc) in the view (data-relative).",
            ],
        },
    }
