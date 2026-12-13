-- FlowWatch bootstrap for manual analytics objects in envio-dev
-- Run this after a local DB reset / envio dev --restart if manual tables/views disappeared.

\echo 'Bootstrapping FlowWatch metric views...'
\i scripts/create_flowwatch_metrics_views.sql

\echo 'Refreshing materialized daily flow tables (optional but useful for SQL browsing)...'
\i scripts/refresh_flow_tables.sql

\echo 'Done. If token_prices / ethena_daily_tvl_usd / uniswap_v3_ethereum_daily_tvl_usd are missing, reload them from CSV first.'
