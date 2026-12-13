# FlowWatch MCP Tools / Resources / Prompts

MCP server: `04_mcp_server/app/server.py` (stdio, deterministic DB-backed tools)

## Tools

### `get_protocol_capital_flows`
Daily USD inflow/outflow/net/gross by tracked protocol/entity.
- Args: `protocol` (`all|uniswap_v3|ethena_usde|ethena_usdtb`), `start_date` (`YYYY-MM-DD`), `end_date`, `entity_address`, `limit`
- Source: `public.flowwatch_daily_net_flows_usd` (+ underlying net-flow views)
- Use for: daily/period net flow by pool/token entity

### `get_token_inflows`
Top USD inflow transactions/events for a tracked token (Ethena mint-proxy transfers).
- Args: `token` (symbol or 0x address), `start_date`, `end_date`, `days`, `limit`
- Source: `public.flowwatch_major_flow_txs_usd`
- Notes: token scope currently practical for Ethena USDe/USDtb (mint/burn proxy events)

### `get_token_outflows`
Top USD outflow transactions/events for a tracked token (Ethena burn-proxy transfers).
- Args: `token`, `start_date`, `end_date`, `days`, `limit`
- Source: `public.flowwatch_major_flow_txs_usd`

### `get_liquidity_movements`
Liquidity movement events with tx evidence and USD values.
- Args: `protocol` (`all|uniswap_v3|ethena_usde|ethena_usdtb`), `start_date`, `end_date`, `days`, `entity_address`, `limit`
- Source: `public.flowwatch_major_flow_txs_usd`
- Use for: major tx hashes/events driving flows

### `compare_protocol_tvl`
Compare DefiLlama TVL change for Ethena (total protocol) vs Uniswap V3 (Ethereum chain).
- Args: `start_date`, `end_date`, `days`
- Sources: `public.ethena_daily_tvl_usd`, `public.uniswap_v3_ethereum_daily_tvl_usd`
- Returns: summary rows (start/end TVL, delta, % change)

### `get_usdc_capital_flows`
USDC-focused Uniswap V3 pool flow summary with 7d vs previous-period comparison.
- Args: `start_date`, `end_date`, `days`, `compare_previous_days`, `limit`
- Sources: `public.uniswap_v3_daily_net_flow_usd` (+ inflow/outflow tables)
- Use for: sample prompt about largest USDC capital outflows (within tracked USDC pools)

### `get_usdc_outflow_transactions`
Top USDC-pool outflow transactions (Uniswap V3 burns) with tx hashes.
- Args: `start_date`, `end_date`, `days`, `limit`, `min_usd`
- Sources: `public.flowwatch_major_flow_txs_usd`, `public.uniswap_v3_burn_usd_tx`

### `detect_unusual_capital_movements`
Deterministic anomaly detector for daily movements.
- Args: `protocol`, `metric` (`outflow_usd|inflow_usd|net_outflow_usd|gross_flow_usd`), `lookback_days`, `min_history_days`, `zscore_threshold`, `min_usd`, `limit`
- Source: `public.flowwatch_daily_net_flows_usd`
- Rule: flag when `metric_value > mean(previous N days) + z * stddev(previous N days)`

## Resources
- `flowwatch://registry/protocols` — protocol IDs + tracked pool registry
- `flowwatch://registry/tokens` — token addresses/decimals/symbols
- `flowwatch://docs/metric-definitions` — metric semantics and caveats
- `flowwatch://status/data-freshness` — table max timestamps/dates + row counts

## Prompts
- `seven_day_outflow_investigation` (args: `protocol`, `min_usd`)
- `compare_to_previous_30_day_baseline` (args: `protocol`, `recent_days`)

## Safety / determinism
- No ad-hoc SQL by the model.
- Tools call fixed Python functions with parameterized SQL.
- Input validation returns clear JSON errors (unknown protocol/token/date format).
- Responses include `meta.source_tables` and `meta.calculation_notes` for auditability.
