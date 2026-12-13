from __future__ import annotations

import json
from typing import Any

from mcp.server.mcpserver import MCPServer

from . import analytics
from .registry import POOL_REGISTRY, PROTOCOLS, TOKEN_REGISTRY

server = MCPServer(
    name="flowwatch-mcp",
    instructions=(
        "FlowWatch MCP server for deterministic onchain capital-flow/liquidity analytics. "
        "Use the provided tools for calculations (no ad-hoc SQL). "
        "Metric semantics: net capital flow = inflow_usd - outflow_usd; TVL change is DefiLlama-sourced and not the same as net flow."
    ),
)


def _ok(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False)


def _err(message: str, *, hint: str | None = None) -> str:
    return json.dumps({"error": {"message": message, "hint": hint}}, ensure_ascii=False)


@server.tool(
    description="Get daily USD inflow/outflow/net capital flow by protocol/entity (Uniswap V3 pools, Ethena USDe/USDtb mint-burn proxy)."
)
def get_protocol_capital_flows(
    protocol: str = "all",
    start_date: str | None = None,
    end_date: str | None = None,
    entity_address: str | None = None,
    limit: int = 500,
) -> str:
    """Deterministic DB-backed flow query. Dates are YYYY-MM-DD (UTC day)."""
    try:
        return _ok(analytics.get_protocol_capital_flows(protocol, start_date, end_date, entity_address, limit))
    except Exception as e:
        return _err(str(e), hint="Use protocol in [all, uniswap_v3, ethena_usde, ethena_usdtb] and YYYY-MM-DD dates.")


@server.tool(description="Get top USD token inflow transactions/events for a tracked token (Ethena mint-proxy transfers).")
def get_token_inflows(token: str, start_date: str | None = None, end_date: str | None = None, days: int | None = 7, limit: int = 50) -> str:
    try:
        return _ok(analytics.get_token_inflows(token, start_date, end_date, days, limit))
    except Exception as e:
        return _err(str(e), hint="Token can be symbol (USDe, USDtb, USDC, USDT, WETH, AUSD) or 0x address.")


@server.tool(description="Get top USD token outflow transactions/events for a tracked token (Ethena burn-proxy transfers).")
def get_token_outflows(token: str, start_date: str | None = None, end_date: str | None = None, days: int | None = 7, limit: int = 50) -> str:
    try:
        return _ok(analytics.get_token_outflows(token, start_date, end_date, days, limit))
    except Exception as e:
        return _err(str(e), hint="Token can be symbol (USDe, USDtb, USDC, USDT, WETH, AUSD) or 0x address.")


@server.tool(description="Get liquidity movement events (Uniswap V3 Mint/Burn or Ethena mint/burn-proxy) with USD values and tx evidence.")
def get_liquidity_movements(
    protocol: str = "uniswap_v3",
    start_date: str | None = None,
    end_date: str | None = None,
    days: int | None = 7,
    entity_address: str | None = None,
    limit: int = 100,
) -> str:
    try:
        return _ok(analytics.get_liquidity_movements(protocol, start_date, end_date, days, entity_address, limit))
    except Exception as e:
        return _err(str(e), hint="Use protocol in [uniswap_v3, ethena_usde, ethena_usdtb, all].")


@server.tool(description="Compare DefiLlama TVL for Ethena (total protocol) vs Uniswap V3 (Ethereum chain) over a period.")
def compare_protocol_tvl(start_date: str | None = None, end_date: str | None = None, days: int = 30) -> str:
    try:
        return _ok(analytics.compare_protocol_tvl(start_date, end_date, days))
    except Exception as e:
        return _err(str(e), hint="Use YYYY-MM-DD dates; if start_date omitted, days is used (data-relative window).")


@server.tool(description="USDC-focused capital flows for tracked Uniswap V3 pools containing USDC, with 7d vs previous-30d comparison.")
def get_usdc_capital_flows(
    start_date: str | None = None,
    end_date: str | None = None,
    days: int | None = 7,
    compare_previous_days: int | None = 30,
    limit: int = 20,
) -> str:
    try:
        return _ok(analytics.get_usdc_capital_flows(start_date, end_date, days, compare_previous_days, limit))
    except Exception as e:
        return _err(str(e), hint="Use YYYY-MM-DD dates, or omit dates and set days/compare_previous_days for data-relative windows.")


@server.tool(description="Top USDC-pool outflow transactions (Uniswap V3 burn events) with tx hash/date/amount/USD.")
def get_usdc_outflow_transactions(
    start_date: str | None = None,
    end_date: str | None = None,
    days: int | None = 7,
    limit: int = 20,
    min_usd: float | None = None,
) -> str:
    try:
        return _ok(analytics.get_usdc_outflow_transactions(start_date, end_date, days, limit, min_usd))
    except Exception as e:
        return _err(str(e), hint="Use YYYY-MM-DD dates or days for a data-relative window.")


@server.tool(description="Detect unusual capital movements using deterministic z-score rule vs previous N-day baseline.")
def detect_unusual_capital_movements(
    protocol: str = "all",
    metric: str = "outflow_usd",
    lookback_days: int = 30,
    min_history_days: int = 14,
    zscore_threshold: float = 2.0,
    min_usd: float = 1000.0,
    limit: int = 50,
) -> str:
    try:
        return _ok(analytics.detect_unusual_capital_movements(protocol, metric, lookback_days, min_history_days, zscore_threshold, min_usd, limit))
    except Exception as e:
        return _err(str(e), hint="metric must be one of outflow_usd,inflow_usd,net_outflow_usd,gross_flow_usd")


# Resources
@server.resource("flowwatch://registry/protocols", description="Supported FlowWatch protocol identifiers and source mapping.")
def protocols_resource() -> str:
    return json.dumps({"protocols": PROTOCOLS, "pools": POOL_REGISTRY}, ensure_ascii=False, indent=2)


@server.resource("flowwatch://registry/tokens", description="Token addresses/decimals used by FlowWatch.")
def tokens_resource() -> str:
    return json.dumps({"tokens": TOKEN_REGISTRY}, ensure_ascii=False, indent=2)


@server.resource("flowwatch://docs/metric-definitions", description="FlowWatch metric definitions and interpretation notes.")
def metric_definitions_resource() -> str:
    return """
FlowWatch metric definitions
- Gross transfer volume (USD): total USD movement counted without netting direction. Not same as net capital flow. Wallet-to-wallet transfers can double-count economic activity.
- Net capital flow (USD): inflow_usd - outflow_usd.
  - Uniswap V3: inflow = Mint USD value, outflow = Burn USD value (selected pools).
  - Ethena USDe/USDtb: inflow = Transfer from zero address (mint proxy), outflow = Transfer to zero address (burn proxy).
- TVL change (USD): end_tvl - start_tvl from DefiLlama daily TVL series. TVL change is NOT interchangeable with net flow (price moves, yield/fees, scope differences).

All USD valuations are deterministic SQL calculations using token_prices joined by UTC day.
""".strip()


@server.resource("flowwatch://status/data-freshness", description="Current max timestamps/dates and row counts for key FlowWatch tables.")
def data_freshness_resource() -> str:
    try:
        return json.dumps(analytics.get_data_freshness(), ensure_ascii=False, indent=2)
    except Exception as e:
        return _err(str(e), hint="Check DATABASE_URL and that bootstrap_db.sh has been run after any DB reset.")


# Prompts
@server.prompt(name="seven_day_outflow_investigation", description="Workflow prompt to investigate large outflows over the last 7 days.")
def seven_day_outflow_investigation(protocol: str = "all", min_usd: str = "100000") -> str:
    return f"""You are investigating FlowWatch capital outflows for protocol={protocol} over the last 7 data days.

Follow this workflow (use MCP tools; do not do ad-hoc SQL):
1. Call `detect_unusual_capital_movements` with protocol="{protocol}", metric="outflow_usd", lookback_days=30, zscore_threshold=2.
2. Call `get_protocol_capital_flows` for the same protocol over the recent 7-day window (use returned date range context) to see net flow.
3. For USDC-specific questions, call `get_usdc_capital_flows` (days=7, compare_previous_days=30) and `get_usdc_outflow_transactions` (days=7).
4. For other top entities/days flagged, call `get_liquidity_movements` (and/or token inflow/outflow tools for Ethena tokens) with days=7 and review results >= {min_usd} USD.
5. Call `compare_protocol_tvl` for days=7 and days=30 to separate TVL change from net flow.
6. Return a concise report: what moved, when, which tx hashes/events drove it, whether movement is unusual vs 30-day baseline, and caveats (mint/burn proxy, TVL != flow)."""


@server.prompt(name="compare_to_previous_30_day_baseline", description="Workflow prompt to compare recent activity to previous 30-day baseline.")
def compare_to_previous_30_day_baseline(protocol: str = "all", recent_days: str = "7") -> str:
    return f"""Compare recent FlowWatch activity to a previous 30-day baseline (protocol={protocol}, recent_days={recent_days}).

Workflow (tools only):
1. Call `get_protocol_capital_flows` for protocol="{protocol}" and inspect recent {recent_days} days vs the prior 30-day period.
2. Call `detect_unusual_capital_movements` with protocol="{protocol}", metric="net_outflow_usd", lookback_days=30.
3. Call `detect_unusual_capital_movements` with protocol="{protocol}", metric="gross_flow_usd", lookback_days=30.
4. Call `compare_protocol_tvl` for days={recent_days} and days=30.
5. Summarize: net flow delta vs baseline, unusual days/entities, major transactions (hashes), and interpretation limits."""
