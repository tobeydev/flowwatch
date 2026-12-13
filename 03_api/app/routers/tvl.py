from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query

from app.db import get_conn
from app.utils import normalize_rows

router = APIRouter(prefix="/tvl", tags=["tvl"])


@router.get("/compare")
def compare_tvl(
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    days: int | None = Query(30, ge=2, le=3650, description="Used when start_date is omitted; compares last N available days."),
):
    """Compare Ethena protocol TVL vs Uniswap V3 Ethereum TVL (DefiLlama)."""
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=400, detail="start_date must be <= end_date")

    # Build range CTE. If start_date omitted, use data-relative last N days from overlap max date.
    params: list = []
    if start_date:
        range_sql = "SELECT %s::date AS start_date, %s::date AS end_date"
        params.extend([start_date, end_date or start_date])
        use_days = False
    else:
        range_sql = """
        WITH bounds AS (
          SELECT MIN(max_date) AS max_date FROM (
            SELECT MAX(date) AS max_date FROM public.ethena_daily_tvl_usd
            UNION ALL
            SELECT MAX(date) AS max_date FROM public.uniswap_v3_ethereum_daily_tvl_usd
          ) s
        )
        SELECT ((max_date - (%s - 1) * INTERVAL '1 day')::date) AS start_date, max_date AS end_date
        FROM bounds
        """
        params.append(days or 30)
        use_days = True

    sql = f"""
    WITH params_range AS (
      {range_sql}
    ),
    series AS (
      SELECT 'ethena'::text AS protocol, 'total_protocol'::text AS scope, date, tvl_usd, source
      FROM public.ethena_daily_tvl_usd
      UNION ALL
      SELECT 'uniswap_v3'::text AS protocol, 'ethereum_chain'::text AS scope, date, tvl_usd, source
      FROM public.uniswap_v3_ethereum_daily_tvl_usd
    ),
    filtered AS (
      SELECT s.*
      FROM series s
      JOIN params_range p ON s.date BETWEEN p.start_date AND p.end_date
    ),
    endpoints AS (
      SELECT DISTINCT ON (protocol)
        protocol,
        scope,
        source,
        first_value(date) OVER (PARTITION BY protocol ORDER BY date ASC) AS start_date,
        first_value(tvl_usd) OVER (PARTITION BY protocol ORDER BY date ASC) AS start_tvl_usd,
        first_value(date) OVER (PARTITION BY protocol ORDER BY date DESC) AS end_date,
        first_value(tvl_usd) OVER (PARTITION BY protocol ORDER BY date DESC) AS end_tvl_usd
      FROM filtered
    )
    SELECT
      protocol,
      scope,
      source,
      start_date,
      end_date,
      start_tvl_usd,
      end_tvl_usd,
      (end_tvl_usd - start_tvl_usd) AS tvl_change_usd,
      CASE WHEN start_tvl_usd = 0 THEN NULL ELSE ((end_tvl_usd / start_tvl_usd) - 1) * 100 END AS tvl_change_pct
    FROM endpoints
    ORDER BY protocol;
    """

    series_sql = f"""
    WITH params_range AS (
      {range_sql}
    )
    SELECT protocol, scope, date, tvl_usd, source
    FROM (
      SELECT 'ethena'::text AS protocol, 'total_protocol'::text AS scope, date, tvl_usd, source
      FROM public.ethena_daily_tvl_usd
      UNION ALL
      SELECT 'uniswap_v3'::text AS protocol, 'ethereum_chain'::text AS scope, date, tvl_usd, source
      FROM public.uniswap_v3_ethereum_daily_tvl_usd
    ) s
    JOIN params_range p ON s.date BETWEEN p.start_date AND p.end_date
    ORDER BY date ASC, protocol;
    """

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            summary = normalize_rows(cur.fetchall())
            cur.execute(series_sql, params)
            series = normalize_rows(cur.fetchall())

    if not summary:
        return {
            "data": {"summary": [], "series": []},
            "meta": {
                "filters": {"start_date": start_date.isoformat() if start_date else None, "end_date": end_date.isoformat() if end_date else None, "days": days},
                "source_tables": ["public.ethena_daily_tvl_usd", "public.uniswap_v3_ethereum_daily_tvl_usd"],
                "calculation_notes": ["No rows found for requested range."],
            },
        }

    # derive actual range from summary
    actual_start = min(r["start_date"] for r in summary)
    actual_end = max(r["end_date"] for r in summary)

    return {
        "data": {"summary": summary, "series": series},
        "meta": {
            "row_count": len(summary),
            "date_range": {"start_date": actual_start, "end_date": actual_end},
            "effective_date_range": {"start_date": actual_start, "end_date": actual_end},
            "filters": {
                "start_date": start_date.isoformat() if start_date else None,
                "end_date": end_date.isoformat() if end_date else None,
                "days": days if not start_date else None,
            },
            "source_tables": ["public.ethena_daily_tvl_usd", "public.uniswap_v3_ethereum_daily_tvl_usd"],
            "calculation_notes": [
                "TVL values are DefiLlama daily TVL series (source of truth for TVL).",
                "tvl_change_usd = end_tvl_usd - start_tvl_usd; tvl_change_pct = ((end/start)-1)*100.",
                "TVL change is not the same as net capital flow (prices, fees/rewards, and scope differences can affect TVL).",
                "When start_date is omitted, range is data-relative using the overlapping max(date) across both TVL tables.",
            ],
        },
    }
