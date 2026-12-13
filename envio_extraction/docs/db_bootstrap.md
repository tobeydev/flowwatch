# FlowWatch DB Bootstrap (after reset)

This project uses Envio (HyperIndex) for onchain indexing plus a few **manual analytics objects** in Postgres (`token_prices`, TVL tables, daily flow tables, metric views).

When the local Envio DB is reset (for example `envio dev --restart` or a recreated `envio-postgres` volume), the **Envio-indexed tables** are rebuilt by the indexer, but the **manual** tables/views can disappear.

## One-command bootstrap (manual analytics layer)

From `/home/tobey/flowwatch/envio_extraction`:

```bash
./scripts/bootstrap_db.sh
```

What it does (in order):
1. Loads `token_prices.csv` into `public.token_prices`
2. Restores `ethena_daily_tvl.csv` into `public.ethena_daily_tvl_usd`
3. Restores `uniswap_v3_ethereum_daily_tvl.csv` into `public.uniswap_v3_ethereum_daily_tvl_usd`
4. Rebuilds daily flow tables via `scripts/refresh_flow_tables.sql`
5. Recreates metric views via `scripts/create_flowwatch_metrics_views.sql`
6. Prints row-count verification

## Expected order after a local reset

1. Start/restart the indexer (so Envio recreates indexed tables like `Uniswap_V3_mint`, `Ethena_usde_Transfer`, etc.)
   ```bash
   # use your working ports
   ENVIO_PG_PORT=5434 HASURA_EXTERNAL_PORT=8081 pnpm exec envio dev --restart
   ```
2. Wait until the indexer has created/indexed the Envio tables you need.
3. Re-run the bootstrap:
   ```bash
   ./scripts/bootstrap_db.sh
   ```

## Notes / assumptions

- Default DB target is the local Envio Postgres container:
  - container: `envio-postgres`
  - db: `envio-dev`
  - user: `postgres`
- Override with env vars if needed:
  - `PG_CONTAINER`, `PG_USER`, `PG_DB`
- The bootstrap requires these CSV files in `envio_extraction/`:
  - `token_prices.csv`
  - `ethena_daily_tvl.csv`
  - `uniswap_v3_ethereum_daily_tvl.csv`
- If CSVs are stale, refresh them first (then bootstrap):
  - `node scripts/extract_token_prices.mjs`
  - `node scripts/extract_ethena_tvl.mjs`
  - `node scripts/extract_uniswap_v3_tvl.mjs`

## Manual objects restored by bootstrap

Tables:
- `public.token_prices`
- `public.ethena_daily_tvl_usd`
- `public.uniswap_v3_ethereum_daily_tvl_usd`
- `public.uniswap_v3_daily_inflow_usd` / `public.uniswap_v3_daily_outflow_usd`
- `public."Ethena_usde_Inflow"` / `public."Ethena_usde_Outflow"`
- `public."Ethena_usdtb_Inflow"` / `public."Ethena_usdtb_Outflow"`

Views (metrics/evidence layer):
- `public.uniswap_v3_mint_usd_tx`, `public.uniswap_v3_burn_usd_tx`
- `public.ethena_usde_mint_usd_tx`, `public.ethena_usde_burn_usd_tx`
- `public.ethena_usdtb_mint_usd_tx`, `public.ethena_usdtb_burn_usd_tx`
- `public.flowwatch_major_flow_txs_usd`
- `public.uniswap_v3_daily_net_flow_usd`
- `public.ethena_usde_daily_net_flow_usd`
- `public.ethena_usdtb_daily_net_flow_usd`
- `public.flowwatch_daily_net_flows_usd`
- `public.flowwatch_period_net_flows_usd`
- `public.flowwatch_tvl_daily_changes_usd`
