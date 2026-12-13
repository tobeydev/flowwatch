# FlowWatch Schema / Data Dictionary

This documents the main Postgres objects used by FlowWatch (Envio-indexed raw tables + manual analytics tables/views).

## 1) Envio-indexed raw tables (source events)

### `public."Uniswap_V3_mint"`
Liquidity added events (Uniswap V3 `Mint`) for selected pools.
- `id` (text, PK): `<chainId>-<blockNumber>-<logIndex>`
- `chainId` (int)
- `blockNumber` (int)
- `blockTimestamp` (int, Unix seconds)
- `txHash` (text)
- `logIndex` (int)
- `pool` (text, pool address, lowercase)
- `sender` (text)
- `owner` (text)
- `tickLower` (int)
- `tickUpper` (int)
- `amount` (numeric, liquidity amount)
- `amount0` (numeric, raw token0 amount)
- `amount1` (numeric, raw token1 amount)

### `public."Uniswap_V3_burn"`
Liquidity removed events (Uniswap V3 `Burn`) for selected pools.
- Same core columns as mint, plus `owner`, `tickLower`, `tickUpper`, `amount`, `amount0`, `amount1`
- No `sender` in raw mint schema? (handler stores burn event fields; view outputs `sender` as NULL)

### `public."Uniswap_V3_pools_dim"`
Pool dimension / token metadata for tracked Uniswap V3 pools.
- `pool` (text, PK)
- `token0` (text)
- `token1` (text)
- `symbol0` (text)
- `symbol1` (text)
- `decimals_token0` (int)
- `decimals_token1` (int)

### `public."Ethena_usde_Transfer"`
ERC-20 Transfer events for USDe token.
- `id` (text, PK)
- `chainId`, `blockNumber`, `blockTimestamp`, `txHash`, `logIndex`
- `token` (text)
- `from` (text)
- `to` (text)
- `value` (numeric, raw token amount; 18 decimals)

### `public."Ethena_usdtb_Transfer"`
ERC-20 Transfer events for USDtb token (same schema as USDe transfer table).

## 2) Manual reference / snapshot tables

### `public.token_prices`
Daily token USD prices (CoinGecko snapshot/load).
- `date` (date, PK part)
- `address` (text, PK part; token address lowercase)
- `symbol` (text)
- `price` (numeric, USD)

Used for USD valuation by UTC day + token address.

### `public.ethena_daily_tvl_usd`
DefiLlama Ethena total protocol TVL snapshot.
- `date` (date, PK)
- `protocol` (text, `ethena`)
- `tvl_usd` (numeric)
- `source` (text, `defillama`)

### `public.uniswap_v3_ethereum_daily_tvl_usd`
DefiLlama Uniswap V3 Ethereum-chain TVL snapshot.
- `date` (date, PK)
- `protocol` (text, `uniswap-v3`)
- `chain` (text, `Ethereum`)
- `tvl_usd` (numeric)
- `source` (text, `defillama`)

## 3) Derived daily flow tables (materialized by SQL script)

### `public.uniswap_v3_daily_inflow_usd`
Daily Uniswap V3 mint (liquidity add) USD inflow by pool.
- `date`, `pool` (PK)
- `symbol0`, `symbol1`
- `mint_events`
- `amount0` (decimal-adjusted)
- `amount1` (decimal-adjusted)
- `inflow_usd`

### `public.uniswap_v3_daily_outflow_usd`
Daily Uniswap V3 burn (liquidity remove) USD outflow by pool.
- `date`, `pool` (PK)
- `symbol0`, `symbol1`
- `burn_events`
- `amount0`, `amount1`
- `outflow_usd`

### `public."Ethena_usde_Inflow"` / `public."Ethena_usdtb_Inflow"`
Daily mint-proxy inflows (Transfer `from = zero address`).
- `date`, `token` (PK)
- `symbol`
- `transfer_events`
- `amount` (token units, `value/1e18`)
- `inflow_usd`

### `public."Ethena_usde_Outflow"` / `public."Ethena_usdtb_Outflow"`
Daily burn-proxy outflows (Transfer `to = zero address`).
- `date`, `token` (PK)
- `symbol`
- `transfer_events`
- `amount`
- `outflow_usd`

## 4) Analytics views (metric/evidence layer)

### Tx-level evidence views
- `public.uniswap_v3_mint_usd_tx`
- `public.uniswap_v3_burn_usd_tx`
- `public.ethena_usde_mint_usd_tx`
- `public.ethena_usde_burn_usd_tx`
- `public.ethena_usdtb_mint_usd_tx`
- `public.ethena_usdtb_burn_usd_tx`

Purpose: per-event USD valuation + tx evidence (`tx_hash`, block/time, amounts, USD).

### Unified evidence view
`public.flowwatch_major_flow_txs_usd`
Union of all tx-level flow views (used by API/MCP for “major transactions responsible”).

Key columns: `day_utc`, `block_number`, `block_timestamp`, `tx_hash`, `log_index`, `protocol`, `entity_address`, `entity_label`, `flow_type`, `direction`, `usd_value`, `amount_leg0/1`, `symbol_leg0/1`.

### Net-flow views
- `public.uniswap_v3_daily_net_flow_usd`
- `public.ethena_usde_daily_net_flow_usd`
- `public.ethena_usdtb_daily_net_flow_usd`
- `public.flowwatch_daily_net_flows_usd` (unified)

Net flow formula: `net_flow_usd = inflow_usd - outflow_usd`.

### Helper views
- `public.flowwatch_period_net_flows_usd` (aggregate over selected date range)
- `public.flowwatch_tvl_daily_changes_usd` (DefiLlama TVL day-over-day change)
