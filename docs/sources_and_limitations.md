# Sources and Limitations

## Data sources

### Onchain event data (indexed)
- **Envio HyperIndex** indexes Ethereum logs from RPC into Postgres.
- Contracts/events in scope:
  - Uniswap V3 pool `Mint` / `Burn` events (5 selected pools)
  - Ethena USDe / USDtb ERC-20 `Transfer` events

### Price data (USD valuation)
- **CoinGecko** daily market chart API (`market_chart`, `vs_currency=usd`, `interval=daily`) via `envio_extraction/scripts/extract_token_prices.mjs`.
- Stored in `public.token_prices` (UTC day, token address, symbol, price).

### TVL data
- **DefiLlama** protocol TVL endpoints via:
  - `envio_extraction/scripts/extract_ethena_tvl.mjs` -> `public.ethena_daily_tvl_usd`
  - `envio_extraction/scripts/extract_uniswap_v3_tvl.mjs` -> `public.uniswap_v3_ethereum_daily_tvl_usd`

## Metric interpretation (important)

- **Gross transfer volume**: total movement without netting; can double-count economic activity.
- **Net capital flow**: `inflow_usd - outflow_usd` (directional). Deterministic and scope-specific.
- **TVL change**: `end_tvl - start_tvl` from DefiLlama; **not the same** as net flow.

See `envio_extraction/docs/flowwatch_metric_definitions.md`.

## Current implementation limitations

1. **Scope is partial (not full DeFi coverage)**
   - Only 5 Uniswap V3 pools and 2 Ethena tokens are indexed.
   - “USDC outflows” answers are therefore limited to tracked USDC pools unless scope is expanded.

2. **Ethena flows use mint/burn proxy**
   - Inflow = `Transfer` where `from` is zero address.
   - Outflow = `Transfer` where `to` is zero address.
   - This excludes regular wallet-to-wallet transfers and does not represent all protocol/economic activity.

3. **Uniswap V3 flow is liquidity-event based**
   - Uses `Mint`/`Burn` USD values (liquidity added/removed), not swap volume and not total TVL.
   - Gross outflow can be large even when net flow is positive.

4. **Price alignment is daily (UTC)**
   - USD valuation joins on UTC day (`token_prices.date`), not exact intraday price at tx time.
   - This is sufficient for daily analytics but introduces approximation.

5. **TVL is external-source aggregate**
   - DefiLlama TVL is protocol/chain-level aggregate and may differ in scope/timing from indexed event flows.
   - TVL changes can be driven by price moves, yield/fees, or methodology differences.

6. **Local DB reset risk (operational)**
   - Envio local DB resets can wipe manual analytics tables/views (`token_prices`, TVL tables, flow tables/views).
   - Rebuild with `envio_extraction/scripts/bootstrap_db.sh` after Envio tables exist.

7. **Not production-hardened**
   - No auth/rate limiting on API.
   - Minimal UI and minimal error handling.
   - Local deployment assumptions (`localhost:5434`, Docker container `envio-postgres`).

## Reproducibility notes
- Bootstrap order after DB reset is documented in `envio_extraction/docs/db_bootstrap.md`.
- SQL metric logic is versioned in `envio_extraction/scripts/`.
- API/MCP calculations are deterministic and query fixed SQL.
