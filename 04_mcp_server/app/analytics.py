from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .db import get_conn
from .registry import PROTOCOLS, TOKEN_ALIASES, TOKEN_REGISTRY
from .utils import parse_iso_date, rows_to_json, jsonable


def _validate_protocol(protocol: str) -> str:
    p = (protocol or "all").lower().strip()
    allowed = {"all", *PROTOCOLS.keys()}
    if p not in allowed:
        raise ValueError(f"Unknown protocol {protocol!r}. Allowed: {sorted(allowed)}")
    return p


def _validate_direction(direction: str) -> str:
    d = (direction or "all").lower().strip()
    if d not in {"all", "inflow", "outflow"}:
        raise ValueError("direction must be one of: all, inflow, outflow")
    return d


def _validate_metric(metric: str) -> str:
    allowed = {"outflow_usd", "inflow_usd", "net_outflow_usd", "gross_flow_usd"}
    m = (metric or "outflow_usd").lower().strip()
    if m not in allowed:
        raise ValueError(f"Unknown metric {metric!r}. Allowed: {sorted(allowed)}")
    return m


def _resolve_token(token: str | None) -> dict[str, Any] | None:
    if token is None or token.strip() == "":
        return None
    t = token.strip()
    if t.lower().startswith("0x"):
        addr = t.lower()
        for row in TOKEN_REGISTRY:
            if row["address"].lower() == addr:
                return row
        return {"symbol": None, "address": addr, "decimals": None}

    addr = TOKEN_ALIASES.get(t.lower())
    if not addr:
        raise ValueError(f"Unknown token {token!r}. Use a supported symbol ({sorted(TOKEN_ALIASES)}) or 0x address.")
    for row in TOKEN_REGISTRY:
        if row["address"] == addr:
            return row
    return {"symbol": t.upper(), "address": addr, "decimals": None}


def _date_range_filters(start_date: str | None, end_date: str | None) -> tuple[date | None, date | None]:
    s = parse_iso_date(start_date, "start_date")
    e = parse_iso_date(end_date, "end_date")
    if s and e and s > e:
        raise ValueError("start_date must be <= end_date")
    return s, e


def get_protocol_capital_flows(
    protocol: str = "all",
    start_date: str | None = None,
    end_date: str | None = None,
    entity_address: str | None = None,
    limit: int = 500,
) -> dict[str, Any]:
    protocol = _validate_protocol(protocol)
    s, e = _date_range_filters(start_date, end_date)
    limit = max(1, min(int(limit), 5000))

    filters = []
    params: list[Any] = []
    if protocol != "all":
        filters.append("protocol = %s")
        params.append(protocol)
    if s:
        filters.append("date >= %s")
        params.append(s)
    if e:
        filters.append("date <= %s")
        params.append(e)
    if entity_address:
        filters.append("lower(entity_address) = lower(%s)")
        params.append(entity_address)

    where_sql = f"WHERE {' AND '.join(filters)}" if filters else ""
    sql = f"""
    SELECT date, protocol, entity_address, entity_label,
           inflow_usd, outflow_usd, net_flow_usd, gross_flow_usd,
           inflow_event_count, outflow_event_count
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
            cur.execute(count_sql, params)
            bounds = cur.fetchone()
            cur.execute(sql, [*params, limit])
            rows = rows_to_json(cur.fetchall())

    return {
        "data": rows,
        "meta": {
            "tool": "get_protocol_capital_flows",
            "row_count": len(rows),
            "total_matching_rows": int(bounds["total_rows"]) if bounds and bounds["total_rows"] is not None else len(rows),
            "date_range": {"start_date": bounds["start_date"].isoformat() if bounds and bounds["start_date"] else None,
                           "end_date": bounds["end_date"].isoformat() if bounds and bounds["end_date"] else None},
            "filters": {"protocol": protocol, "start_date": start_date, "end_date": end_date, "entity_address": entity_address, "limit": limit},
            "source_tables": ["public.flowwatch_daily_net_flows_usd"],
            "calculation_notes": [
                "net_flow_usd = inflow_usd - outflow_usd",
                "gross_flow_usd = inflow_usd + outflow_usd (event-level gross, not total ERC20 transfer volume)",
            ],
        },
    }


def _token_flow_direction(token: str, direction: str, start_date: str | None, end_date: str | None, limit: int, days: int | None = None) -> dict[str, Any]:
    t = _resolve_token(token)
    if not t:
        raise ValueError("token is required")
    s, e = _date_range_filters(start_date, end_date)
    limit = max(1, min(int(limit), 1000))
    direction = _validate_direction(direction)
    if direction == "all":
        raise ValueError("internal: direction must be inflow or outflow")

    params: list[Any] = [t["address"]]
    where = ["lower(entity_address) = lower(%s)", "direction = %s"]
    params.append(direction)

    if days is not None and s is None and e is None:
        where.append("day_utc >= ((SELECT MAX(day_utc) FROM public.flowwatch_major_flow_txs_usd WHERE lower(entity_address)=lower(%s) AND direction=%s) - (%s - 1) * INTERVAL '1 day')::date")
        params.extend([t["address"], direction, int(days)])
    else:
        if s:
            where.append("day_utc >= %s"); params.append(s)
        if e:
            where.append("day_utc <= %s"); params.append(e)

    where_sql = "WHERE " + " AND ".join(where)
    sql = f"""
    SELECT day_utc, block_number, block_timestamp, tx_hash, log_index, protocol, entity_address, entity_label,
           flow_type, direction, usd_value, amount_leg0, symbol_leg0
    FROM public.flowwatch_major_flow_txs_usd
    {where_sql}
    ORDER BY usd_value DESC NULLS LAST, block_timestamp DESC
    LIMIT %s
    """
    params.append(limit)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = rows_to_json(cur.fetchall())

    return {
        "data": rows,
        "meta": {
            "tool": "get_token_inflows" if direction == "inflow" else "get_token_outflows",
            "row_count": len(rows),
            "token": t,
            "date_range": {"start_date": start_date, "end_date": end_date, "days": days},
            "filters": {"direction": direction, "limit": limit},
            "source_tables": ["public.flowwatch_major_flow_txs_usd"],
            "calculation_notes": [
                "Token flows are based on mint/burn proxy Transfer events (zero-address) for tracked Ethena tokens.",
                "USD values are token amount * token price from token_prices by UTC day.",
            ],
        },
    }


def get_token_inflows(token: str, start_date: str | None = None, end_date: str | None = None, days: int | None = 7, limit: int = 50) -> dict[str, Any]:
    return _token_flow_direction(token, "inflow", start_date, end_date, limit, days)


def get_token_outflows(token: str, start_date: str | None = None, end_date: str | None = None, days: int | None = 7, limit: int = 50) -> dict[str, Any]:
    return _token_flow_direction(token, "outflow", start_date, end_date, limit, days)


def get_liquidity_movements(
    protocol: str = "uniswap_v3",
    start_date: str | None = None,
    end_date: str | None = None,
    days: int | None = 7,
    entity_address: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    protocol = _validate_protocol(protocol)
    if protocol == "all":
        protocol = "uniswap_v3"
    s, e = _date_range_filters(start_date, end_date)
    limit = max(1, min(int(limit), 1000))

    params: list[Any] = [protocol]
    where = ["protocol = %s"]
    if entity_address:
        where.append("lower(entity_address) = lower(%s)"); params.append(entity_address)
    if days is not None and s is None and e is None:
        where.append("day_utc >= ((SELECT MAX(day_utc) FROM public.flowwatch_major_flow_txs_usd WHERE protocol=%s) - (%s - 1) * INTERVAL '1 day')::date")
        params.extend([protocol, int(days)])
    else:
        if s: where.append("day_utc >= %s"); params.append(s)
        if e: where.append("day_utc <= %s"); params.append(e)

    sql = f"""
    SELECT day_utc, block_number, block_timestamp, tx_hash, log_index, protocol, entity_address, entity_label,
           flow_type, direction, usd_value, amount_leg0, symbol_leg0, amount_leg1, symbol_leg1
    FROM public.flowwatch_major_flow_txs_usd
    WHERE {' AND '.join(where)}
    ORDER BY day_utc DESC, usd_value DESC NULLS LAST
    LIMIT %s
    """
    params.append(limit)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = rows_to_json(cur.fetchall())

    return {
        "data": rows,
        "meta": {
            "tool": "get_liquidity_movements",
            "row_count": len(rows),
            "filters": {"protocol": protocol, "start_date": start_date, "end_date": end_date, "days": days, "entity_address": entity_address, "limit": limit},
            "source_tables": ["public.flowwatch_major_flow_txs_usd"],
            "calculation_notes": [
                "For Uniswap V3, movements are Mint/Burn liquidity events valued using token prices (UTC day).",
                "For Ethena, movements are mint/burn-proxy transfer events (zero-address).",
            ],
        },
    }


def compare_protocol_tvl(start_date: str | None = None, end_date: str | None = None, days: int = 30) -> dict[str, Any]:
    s, e = _date_range_filters(start_date, end_date)
    params: list[Any] = []
    if s:
        range_sql = "SELECT %s::date AS start_date, %s::date AS end_date"
        params.extend([s, e or s])
    else:
        range_sql = """
        WITH bounds AS (
          SELECT MIN(max_date) AS max_date FROM (
            SELECT MAX(date) AS max_date FROM public.ethena_daily_tvl_usd
            UNION ALL
            SELECT MAX(date) AS max_date FROM public.uniswap_v3_ethereum_daily_tvl_usd
          ) x
        )
        SELECT ((max_date - (%s - 1) * INTERVAL '1 day')::date) AS start_date, max_date AS end_date FROM bounds
        """
        params.append(int(days))

    sql = f"""
    WITH params_range AS ({range_sql}),
    series AS (
      SELECT 'ethena'::text AS protocol, 'total_protocol'::text AS scope, date, tvl_usd, source FROM public.ethena_daily_tvl_usd
      UNION ALL
      SELECT 'uniswap_v3'::text AS protocol, 'ethereum_chain'::text AS scope, date, tvl_usd, source FROM public.uniswap_v3_ethereum_daily_tvl_usd
    ),
    filtered AS (
      SELECT s.* FROM series s JOIN params_range p ON s.date BETWEEN p.start_date AND p.end_date
    ),
    endpoints AS (
      SELECT DISTINCT ON (protocol)
        protocol, scope, source,
        first_value(date) OVER (PARTITION BY protocol ORDER BY date ASC) AS start_date,
        first_value(tvl_usd) OVER (PARTITION BY protocol ORDER BY date ASC) AS start_tvl_usd,
        first_value(date) OVER (PARTITION BY protocol ORDER BY date DESC) AS end_date,
        first_value(tvl_usd) OVER (PARTITION BY protocol ORDER BY date DESC) AS end_tvl_usd
      FROM filtered
    )
    SELECT protocol, scope, source, start_date, end_date, start_tvl_usd, end_tvl_usd,
           (end_tvl_usd - start_tvl_usd) AS tvl_change_usd,
           CASE WHEN start_tvl_usd = 0 THEN NULL ELSE ((end_tvl_usd / start_tvl_usd) - 1) * 100 END AS tvl_change_pct
    FROM endpoints ORDER BY protocol
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = rows_to_json(cur.fetchall())
    return {
        "data": rows,
        "meta": {
            "tool": "compare_protocol_tvl",
            "row_count": len(rows),
            "date_range": {"start_date": rows[0]["start_date"] if rows else start_date, "end_date": rows[0]["end_date"] if rows else end_date},
            "filters": {"start_date": start_date, "end_date": end_date, "days": days if not s else None},
            "source_tables": ["public.ethena_daily_tvl_usd", "public.uniswap_v3_ethereum_daily_tvl_usd"],
            "calculation_notes": [
                "TVL source is DefiLlama (source of truth).",
                "TVL change is not the same as net capital flow.",
            ],
        },
    }



def get_usdc_capital_flows(
    start_date: str | None = None,
    end_date: str | None = None,
    days: int | None = 7,
    compare_previous_days: int | None = 30,
    limit: int = 20,
) -> dict[str, Any]:
    """USDC-focused pool flows (Uniswap V3 pools containing USDC) with optional baseline comparison."""
    s, e = _date_range_filters(start_date, end_date)
    limit = max(1, min(int(limit), 200))
    compare_previous_days = max(1, min(int(compare_previous_days or 30), 365))

    params: list[Any] = []
    window_sql = ""
    if days is not None and s is None and e is None:
        window_sql = """
        WITH bounds AS (
          SELECT MAX(date) AS max_date
          FROM public.uniswap_v3_daily_net_flow_usd
          WHERE symbol0 = 'USDC' OR symbol1 = 'USDC'
        )"""
    period_where = ["(symbol0 = 'USDC' OR symbol1 = 'USDC')"]
    if days is not None and s is None and e is None:
        period_where.append("date >= ((SELECT max_date FROM bounds) - (%s - 1) * INTERVAL '1 day')::date")
        period_where.append("(SELECT max_date FROM bounds) IS NOT NULL")
        params.append(int(days))
    else:
        if s:
            period_where.append("date >= %s"); params.append(s)
        if e:
            period_where.append("date <= %s"); params.append(e)
    where_sql = "WHERE " + " AND ".join(period_where)

    summary_sql = f"""
    {window_sql}
    SELECT
      pool AS entity_address,
      (symbol0 || '/' || symbol1) AS entity_label,
      MIN(date) AS start_date,
      MAX(date) AS end_date,
      SUM(inflow_usd) AS inflow_usd,
      SUM(outflow_usd) AS outflow_usd,
      SUM(net_flow_usd) AS net_flow_usd,
      SUM(gross_liquidity_flow_usd) AS gross_flow_usd,
      SUM(mint_events) AS inflow_event_count,
      SUM(burn_events) AS outflow_event_count
    FROM public.uniswap_v3_daily_net_flow_usd
    {where_sql}
    GROUP BY pool, symbol0, symbol1
    ORDER BY outflow_usd DESC NULLS LAST
    LIMIT %s
    """

    prev_rows = []
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(summary_sql, [*params, limit])
            rows = rows_to_json(cur.fetchall())

            bounds = None
            cur_start = prev_start = prev_end = None
            if days is not None and s is None and e is None:
                cur.execute("""
                    SELECT MAX(date) AS max_date
                    FROM public.uniswap_v3_daily_net_flow_usd
                    WHERE symbol0='USDC' OR symbol1='USDC'
                """)
                bounds = cur.fetchone()
                if bounds and bounds["max_date"]:
                    max_date = bounds["max_date"]
                    cur_start = max_date - timedelta(days=int(days)-1)
                    prev_end = cur_start - timedelta(days=1)
                    prev_start = prev_end - timedelta(days=compare_previous_days-1)
                    prev_sql = """
                    SELECT
                      pool AS entity_address,
                      (symbol0 || '/' || symbol1) AS entity_label,
                      MIN(date) AS start_date,
                      MAX(date) AS end_date,
                      SUM(inflow_usd) AS inflow_usd,
                      SUM(outflow_usd) AS outflow_usd,
                      SUM(net_flow_usd) AS net_flow_usd,
                      SUM(gross_liquidity_flow_usd) AS gross_flow_usd,
                      SUM(mint_events) AS inflow_event_count,
                      SUM(burn_events) AS outflow_event_count
                    FROM public.uniswap_v3_daily_net_flow_usd
                    WHERE (symbol0='USDC' OR symbol1='USDC')
                      AND date >= %s AND date <= %s
                    GROUP BY pool, symbol0, symbol1
                    ORDER BY outflow_usd DESC NULLS LAST
                    """
                    cur.execute(prev_sql, [prev_start, prev_end])
                    prev_rows = rows_to_json(cur.fetchall())

    prev_map = {r["entity_address"]: r for r in prev_rows}
    for r in rows:
        pprev = prev_map.get(r["entity_address"])
        r["previous_period"] = pprev
        if pprev:
            def _f(x):
                try: return float(x)
                except Exception: return None
            cur_out = _f(r.get("outflow_usd")); prev_out = _f(pprev.get("outflow_usd"))
            cur_net = _f(r.get("net_flow_usd")); prev_net = _f(pprev.get("net_flow_usd"))
            r["comparison"] = {
                "outflow_usd_delta": (cur_out - prev_out) if cur_out is not None and prev_out is not None else None,
                "net_flow_usd_delta": (cur_net - prev_net) if cur_net is not None and prev_net is not None else None,
                "outflow_pct_change_vs_previous": (((cur_out / prev_out) - 1) * 100) if cur_out is not None and prev_out not in (None, 0) else None,
            }
        else:
            r["comparison"] = None

    meta = {
        "tool": "get_usdc_capital_flows",
        "row_count": len(rows),
        "filters": {"start_date": start_date, "end_date": end_date, "days": days, "compare_previous_days": compare_previous_days, "limit": limit},
        "source_tables": ["public.uniswap_v3_daily_net_flow_usd", "public.uniswap_v3_daily_inflow_usd", "public.uniswap_v3_daily_outflow_usd"],
        "calculation_notes": [
            "USDC-focused scope: Uniswap V3 tracked pools where symbol0 or symbol1 is USDC (AUSD/USDC, USDC/USDT, USDC/WETH 0.05%, USDC/WETH 0.3%).",
            "Net flow = inflow_usd - outflow_usd (Mint USD minus Burn USD).",
            "When days is provided without explicit dates, windows are data-relative to MAX(date) in USDC pool flow data.",
            "Comparison window is the immediately preceding compare_previous_days window.",
        ],
    }
    if days is not None and s is None and e is None:
        meta["current_window"] = {"start_date": cur_start.isoformat() if cur_start else None, "end_date": bounds["max_date"].isoformat() if bounds and bounds.get("max_date") else None}
        meta["previous_window"] = {"start_date": prev_start.isoformat() if prev_start else None, "end_date": prev_end.isoformat() if prev_end else None}
    else:
        meta["date_range"] = {"start_date": start_date, "end_date": end_date}
    return {"data": rows, "meta": meta}


def get_usdc_outflow_transactions(
    start_date: str | None = None,
    end_date: str | None = None,
    days: int | None = 7,
    limit: int = 20,
    min_usd: float | None = None,
) -> dict[str, Any]:
    """Major USDC-pool outflow transactions (Uniswap V3 Burn events in USDC pools)."""
    s, e = _date_range_filters(start_date, end_date)
    limit = max(1, min(int(limit), 500))
    params: list[Any] = []
    where = ["protocol = 'uniswap_v3'", "direction = 'outflow'", "(symbol_leg0 = 'USDC' OR symbol_leg1 = 'USDC')"]
    if days is not None and s is None and e is None:
        where.append("day_utc >= ((SELECT MAX(day_utc) FROM public.flowwatch_major_flow_txs_usd WHERE protocol='uniswap_v3' AND (symbol_leg0='USDC' OR symbol_leg1='USDC') AND direction='outflow') - (%s - 1) * INTERVAL '1 day')::date")
        params.append(int(days))
    else:
        if s:
            where.append("day_utc >= %s"); params.append(s)
        if e:
            where.append("day_utc <= %s"); params.append(e)
    if min_usd is not None:
        where.append("usd_value >= %s"); params.append(float(min_usd))
    params.append(limit)
    sql = f"""
    SELECT day_utc, block_number, block_timestamp, tx_hash, log_index, protocol, entity_address, entity_label,
           flow_type, direction, usd_value, amount_leg0, symbol_leg0, amount_leg1, symbol_leg1
    FROM public.flowwatch_major_flow_txs_usd
    WHERE {' AND '.join(where)}
    ORDER BY usd_value DESC NULLS LAST, block_timestamp DESC
    LIMIT %s
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = rows_to_json(cur.fetchall())
    return {
        "data": rows,
        "meta": {
            "tool": "get_usdc_outflow_transactions",
            "row_count": len(rows),
            "filters": {"start_date": start_date, "end_date": end_date, "days": days, "limit": limit, "min_usd": min_usd},
            "source_tables": ["public.flowwatch_major_flow_txs_usd", "public.uniswap_v3_burn_usd_tx"],
            "calculation_notes": [
                "Scope: Uniswap V3 Burn (liquidity outflow) events from tracked pools containing USDC.",
                "USD value = amount0*price0 + amount1*price1 using token_prices (UTC day).",
            ],
        },
    }

def detect_unusual_capital_movements(
    protocol: str = "all",
    metric: str = "outflow_usd",
    lookback_days: int = 30,
    min_history_days: int = 14,
    zscore_threshold: float = 2.0,
    min_usd: float = 1000.0,
    limit: int = 50,
) -> dict[str, Any]:
    protocol = _validate_protocol(protocol)
    metric = _validate_metric(metric)
    lookback_days = max(7, min(int(lookback_days), 180))
    min_history_days = max(7, min(int(min_history_days), lookback_days))
    zscore_threshold = float(zscore_threshold)
    min_usd = float(min_usd)
    limit = max(1, min(int(limit), 500))

    metric_expr = {
        "outflow_usd": "outflow_usd",
        "inflow_usd": "inflow_usd",
        "net_outflow_usd": "GREATEST(outflow_usd - inflow_usd, 0)",
        "gross_flow_usd": "gross_flow_usd",
    }[metric]

    params: list[Any] = []
    proto_filter = ""
    if protocol != "all":
        proto_filter = "WHERE protocol = %s"
        params.append(protocol)
    params.extend([lookback_days, zscore_threshold, min_history_days, min_usd, metric, limit])

    sql = f"""
    WITH base AS (
      SELECT date, protocol, entity_address, entity_label, inflow_usd, outflow_usd, net_flow_usd, gross_flow_usd,
             ({metric_expr}) AS metric_value
      FROM public.flowwatch_daily_net_flows_usd
      {proto_filter}
    ),
    hist AS (
      SELECT b.*, h.metric_value AS hist_value
      FROM base b
      LEFT JOIN base h
        ON h.protocol=b.protocol AND h.entity_address=b.entity_address
       AND h.date < b.date AND h.date >= (b.date - (%s * INTERVAL '1 day'))::date
    ),
    stats AS (
      SELECT date, protocol, entity_address, entity_label, inflow_usd, outflow_usd, net_flow_usd, gross_flow_usd, metric_value,
             COUNT(hist_value) AS history_days,
             AVG(hist_value) AS baseline_mean,
             STDDEV_SAMP(hist_value) AS baseline_stddev,
             SUM(CASE WHEN hist_value <= metric_value THEN 1 ELSE 0 END)::float / NULLIF(COUNT(hist_value),0) AS baseline_percentile
      FROM hist
      GROUP BY 1,2,3,4,5,6,7,8,9
    ),
    scored AS (
      SELECT *, (baseline_mean + (%s::float8) * baseline_stddev) AS threshold_value,
             CASE WHEN baseline_stddev IS NULL OR baseline_stddev = 0 THEN NULL ELSE (metric_value - baseline_mean)/baseline_stddev END AS zscore
      FROM stats
      WHERE history_days >= %s AND metric_value >= %s AND baseline_stddev IS NOT NULL AND baseline_stddev > 0
    )
    SELECT date, protocol, entity_address, entity_label, metric_value, %s::text AS metric,
           history_days, baseline_mean, baseline_stddev, baseline_percentile, zscore, threshold_value,
           inflow_usd, outflow_usd, net_flow_usd, gross_flow_usd, (metric_value > threshold_value) AS is_unusual
    FROM scored
    WHERE metric_value > threshold_value
    ORDER BY zscore DESC NULLS LAST, metric_value DESC
    LIMIT %s
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = rows_to_json(cur.fetchall())

    return {
        "data": rows,
        "meta": {
            "tool": "detect_unusual_capital_movements",
            "row_count": len(rows),
            "date_range": {
                "start_date": min((r["date"] for r in rows), default=None),
                "end_date": max((r["date"] for r in rows), default=None),
            },
            "filters": {"protocol": protocol, "metric": metric, "lookback_days": lookback_days, "min_history_days": min_history_days, "zscore_threshold": zscore_threshold, "min_usd": min_usd, "limit": limit},
            "source_tables": ["public.flowwatch_daily_net_flows_usd"],
            "calculation_notes": [
                "Deterministic rule (no LLM): unusual when metric_value > mean(previous N days) + z * stddev(previous N days).",
                "Baseline excludes current day and is computed per entity.",
            ],
        },
    }


def get_data_freshness() -> dict[str, Any]:
    queries = {
        "uniswap_v3_mint": "SELECT MAX(to_timestamp(\"blockTimestamp\"))::timestamptz AS max_ts, MAX(\"blockNumber\") AS max_block, COUNT(*) AS rows FROM public.\"Uniswap_V3_mint\"",
        "uniswap_v3_burn": "SELECT MAX(to_timestamp(\"blockTimestamp\"))::timestamptz AS max_ts, MAX(\"blockNumber\") AS max_block, COUNT(*) AS rows FROM public.\"Uniswap_V3_burn\"",
        "ethena_usde_transfer": "SELECT MAX(to_timestamp(\"blockTimestamp\"))::timestamptz AS max_ts, MAX(\"blockNumber\") AS max_block, COUNT(*) AS rows FROM public.\"Ethena_usde_Transfer\"",
        "ethena_usdtb_transfer": "SELECT MAX(to_timestamp(\"blockTimestamp\"))::timestamptz AS max_ts, MAX(\"blockNumber\") AS max_block, COUNT(*) AS rows FROM public.\"Ethena_usdtb_Transfer\"",
        "token_prices": "SELECT MAX(date)::date AS max_day, COUNT(*) AS rows FROM public.token_prices",
        "ethena_daily_tvl_usd": "SELECT MAX(date)::date AS max_day, COUNT(*) AS rows FROM public.ethena_daily_tvl_usd",
        "uniswap_v3_ethereum_daily_tvl_usd": "SELECT MAX(date)::date AS max_day, COUNT(*) AS rows FROM public.uniswap_v3_ethereum_daily_tvl_usd",
        "flowwatch_daily_net_flows_usd": "SELECT MAX(date)::date AS max_day, COUNT(*) AS rows FROM public.flowwatch_daily_net_flows_usd",
    }
    out = {}
    with get_conn() as conn:
        with conn.cursor() as cur:
            for k, q in queries.items():
                try:
                    cur.execute(q)
                    out[k] = jsonable(cur.fetchone())
                except Exception as e:
                    conn.rollback()
                    out[k] = {"error": str(e)}
    return out

