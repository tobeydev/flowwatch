# FlowWatch MCP Server

Deterministic MCP server for FlowWatch analytics. Tools call DB-backed Python functions (SQL is fixed inside code), not ad-hoc model-generated SQL.

## Setup

```bash
cd /home/tobey/flowwatch/04_mcp_server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

## Run (stdio MCP)

```bash
cd /home/tobey/flowwatch/04_mcp_server
DATABASE_URL=postgresql://postgres:testing@localhost:5434/envio-dev \
  .venv/bin/python -m app.server
```

If your MCP client launches commands by args, use:
- command: `/home/tobey/flowwatch/04_mcp_server/.venv/bin/python`
- args: `-m app.server`
- cwd: `/home/tobey/flowwatch/04_mcp_server`

## Tools

- `get_protocol_capital_flows` — daily USD inflow/outflow/net/gross by protocol/entity
- `get_token_inflows` — top inflow tx/events for a token (Ethena mint-proxy transfers)
- `get_token_outflows` — top outflow tx/events for a token (Ethena burn-proxy transfers)
- `get_liquidity_movements` — liquidity movement events with tx evidence (Uniswap mints/burns, Ethena mint/burn proxy)
- `compare_protocol_tvl` — Ethena vs Uniswap V3 Ethereum TVL change (DefiLlama)
- `detect_unusual_capital_movements` — deterministic z-score anomaly rule vs previous N-day baseline

All tools return JSON with `data` + `meta` (`source_tables`, `calculation_notes`, filters/date range).

## Resources

- `flowwatch://registry/protocols` — protocol/pool registry
- `flowwatch://registry/tokens` — token addresses/decimals
- `flowwatch://docs/metric-definitions` — metric definitions / caveats
- `flowwatch://status/data-freshness` — table freshness / row counts

## Prompts

- `seven_day_outflow_investigation`
- `compare_to_previous_30_day_baseline`

## Notes

- Requires the manual analytics tables/views in `envio-dev` (run `envio_extraction/scripts/bootstrap_db.sh` after DB reset).
- TVL change (DefiLlama) is not the same as net capital flow.
