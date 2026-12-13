# FlowWatch Metric Definitions (v1)

This document locks the metric definitions used by the current FlowWatch implementation (Ethereum-focused, selected protocols/contracts).

## Scope (current implementation)

- Chain: Ethereum mainnet (`chain_id = 1`)
- Uniswap V3 pools (liquidity flow events): `Mint` and `Burn` from
  - `0x8ad599c3a0ff1de082011efddc58f1908eb6e6d8` (USDC/WETH 0.3%)
  - `0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640` (USDC/WETH 0.05%)
  - `0x4e68ccd3e89f51c3074ca5072bbac773960dfa36` (WETH/USDT 0.3%)
  - `0x3416cf6c708da44db2624d63ea0aaef7113527c6` (USDC/USDT 0.01%)
  - `0xbafead7c60ea473758ed6c6021505e8bbd7e8e5d` (AUSD/USDC 0.01%)
- Ethena tokens (transfer mint/burn proxy):
  - USDe `0x4c9edd5852cd905f086c759e8383e09bff1e68b3` (18 decimals)
  - USDTb `0xc139190f447e929f090edeb554d95abb8b18ac1c` (18 decimals)
- Price source: CoinGecko daily market chart (`vs_currency=usd`, `interval=daily`) stored in `public.token_prices` (UTC day)
- TVL source (protocol-level): DefiLlama protocol TVL endpoints stored in
  - `public.ethena_daily_tvl_usd` (Ethena total protocol TVL, DefiLlama)
  - `public.uniswap_v3_ethereum_daily_tvl_usd` (Uniswap V3 Ethereum-chain TVL, DefiLlama)

## Core metric definitions

### 1) Gross transfer volume (USD)
**Meaning:** Total USD value of token movement activity in a period, counted without netting direction.

**How FlowWatch uses it:**
- For **Ethena ERC-20 transfers**, gross transfer volume would mean the USD value of all `Transfer` events (including wallet-to-wallet transfers). This is **not** the same as protocol inflow/outflow or TVL change.
- For **Uniswap V3 pool events**, a gross liquidity-event volume analogue can be defined as `mint_usd + burn_usd` for a period (liquidity added plus liquidity removed).

**Important:** Gross transfer volume can double-count economic activity (e.g. transfers between intermediaries) and should not be interpreted as net capital entering/leaving a protocol.

### 2) Net capital flow (USD)
**Meaning:** Directional flow over a period: `net_flow_usd = inflow_usd - outflow_usd`.

**How FlowWatch uses it (current implementation):**
- **Uniswap V3 liquidity net flow (pool-level):**
  - `inflow_usd` = USD value of liquidity added via `Mint` events
  - `outflow_usd` = USD value of liquidity removed via `Burn` events
  - `net_flow_usd = inflow_usd - outflow_usd`
  - Source tables: `public.Uniswap_V3_mint`, `public.Uniswap_V3_burn`, `public.Uniswap_V3_pools_dim`, `public.token_prices`
  - Daily tables: `public.uniswap_v3_daily_inflow_usd`, `public.uniswap_v3_daily_outflow_usd`
- **Ethena net flow (token-level, mint/burn proxy):**
  - `inflow_usd` = USD value of `Transfer` events where `from = 0x0000000000000000000000000000000000000000` (mint proxy)
  - `outflow_usd` = USD value of `Transfer` events where `to = 0x0000000000000000000000000000000000000000` (burn proxy)
  - `net_flow_usd = inflow_usd - outflow_usd`
  - Source tables: `public."Ethena_usde_Transfer"`, `public."Ethena_usdtb_Transfer"`, `public.token_prices`
  - Daily tables: `public."Ethena_usde_Inflow"`, `public."Ethena_usde_Outflow"`, `public."Ethena_usdtb_Inflow"`, `public."Ethena_usdtb_Outflow"`

**Important:** This is a contract/protocol-specific flow metric based on selected events. It is not the same as all onchain transfers, and not the same as TVL change.

### 3) TVL change (USD)
**Meaning:** Change in total value locked over a period: `tvl_change_usd = tvl_end - tvl_start` (also expressible as % change).

**How FlowWatch uses it:**
- TVL is sourced from **DefiLlama daily protocol/chain TVL series** (source of truth for TVL in this project).
- `public.ethena_daily_tvl_usd` = Ethena total protocol TVL (DefiLlama)
- `public.uniswap_v3_ethereum_daily_tvl_usd` = Uniswap V3 Ethereum-chain TVL (DefiLlama)

**Important:** TVL change is **not interchangeable** with net capital flow because TVL can change due to:
- asset price movements
- fees/rewards/yield accrual
- scope differences (DefiLlama aggregates full protocol/chain; our flow tables cover selected contracts/pools)
- timing/valuation differences across sources

## USD valuation rules (current implementation)

- Timestamps are converted from block Unix seconds to UTC dates: `date_trunc('day', to_timestamp(blockTimestamp))::date`
- Token prices are joined by `token address + UTC date` from `public.token_prices`
- Uniswap V3 mint/burn USD value:
  - `amount0_usd = (amount0 / 10^decimals_token0) * token0_price_usd`
  - `amount1_usd = (amount1 / 10^decimals_token1) * token1_price_usd`
  - `event_usd = amount0_usd + amount1_usd`
- Ethena transfer mint/burn proxy USD value:
  - `token_amount = value / 1e18`
  - `event_usd = token_amount * token_price_usd`

## Evidence / traceability

All flow metrics are derived from onchain event rows and can be traced to:
- transaction hash (`txHash`)
- block number/timestamp (`blockNumber`, `blockTimestamp`)
- log index (`logIndex`)
- contract/pool/token address (`pool` / `token`)
- raw event amounts (`amount0/amount1/value`)

The tx-level USD views created by `scripts/create_flowwatch_metrics_views.sql` provide the “major transactions responsible” evidence layer (top USD events in a period).
