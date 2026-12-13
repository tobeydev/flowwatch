-- FlowWatch metrics layer (views)
-- Creates tx-level USD flow views, daily net-flow views, and period summary views.
-- Safe to rerun (CREATE OR REPLACE VIEW).

BEGIN;

-- ============================================================
-- 1) TX-LEVEL USD FLOWS (evidence layer for "major txs responsible")
-- ============================================================

CREATE OR REPLACE VIEW public.uniswap_v3_mint_usd_tx AS
SELECT
  m.id,
  m."chainId" AS chain_id,
  m."blockNumber" AS block_number,
  m."blockTimestamp" AS block_timestamp,
  date_trunc('day', to_timestamp(m."blockTimestamp"))::date AS day_utc,
  m."txHash" AS tx_hash,
  m."logIndex" AS log_index,
  m.pool,
  d.symbol0,
  d.symbol1,
  m.sender,
  m.owner,
  m."tickLower" AS tick_lower,
  m."tickUpper" AS tick_upper,
  m.amount  AS liquidity_amount,
  m.amount0 AS amount0_raw,
  m.amount1 AS amount1_raw,
  (m.amount0 / power(10::numeric, d.decimals_token0)) AS amount0,
  (m.amount1 / power(10::numeric, d.decimals_token1)) AS amount1,
  p0.price AS token0_price_usd,
  p1.price AS token1_price_usd,
  (m.amount0 / power(10::numeric, d.decimals_token0)) * p0.price AS amount0_usd,
  (m.amount1 / power(10::numeric, d.decimals_token1)) * p1.price AS amount1_usd,
  ((m.amount0 / power(10::numeric, d.decimals_token0)) * p0.price
   + (m.amount1 / power(10::numeric, d.decimals_token1)) * p1.price) AS usd_value,
  'uniswap_v3_liquidity_mint'::text AS flow_type,
  'inflow'::text AS direction
FROM public."Uniswap_V3_mint" m
JOIN public."Uniswap_V3_pools_dim" d ON d.pool = m.pool
LEFT JOIN public.token_prices p0
  ON p0.address = d.token0
 AND p0.date = date_trunc('day', to_timestamp(m."blockTimestamp"))::date
LEFT JOIN public.token_prices p1
  ON p1.address = d.token1
 AND p1.date = date_trunc('day', to_timestamp(m."blockTimestamp"))::date;

CREATE OR REPLACE VIEW public.uniswap_v3_burn_usd_tx AS
SELECT
  b.id,
  b."chainId" AS chain_id,
  b."blockNumber" AS block_number,
  b."blockTimestamp" AS block_timestamp,
  date_trunc('day', to_timestamp(b."blockTimestamp"))::date AS day_utc,
  b."txHash" AS tx_hash,
  b."logIndex" AS log_index,
  b.pool,
  d.symbol0,
  d.symbol1,
  NULL::text AS sender,
  b.owner,
  b."tickLower" AS tick_lower,
  b."tickUpper" AS tick_upper,
  b.amount  AS liquidity_amount,
  b.amount0 AS amount0_raw,
  b.amount1 AS amount1_raw,
  (b.amount0 / power(10::numeric, d.decimals_token0)) AS amount0,
  (b.amount1 / power(10::numeric, d.decimals_token1)) AS amount1,
  p0.price AS token0_price_usd,
  p1.price AS token1_price_usd,
  (b.amount0 / power(10::numeric, d.decimals_token0)) * p0.price AS amount0_usd,
  (b.amount1 / power(10::numeric, d.decimals_token1)) * p1.price AS amount1_usd,
  ((b.amount0 / power(10::numeric, d.decimals_token0)) * p0.price
   + (b.amount1 / power(10::numeric, d.decimals_token1)) * p1.price) AS usd_value,
  'uniswap_v3_liquidity_burn'::text AS flow_type,
  'outflow'::text AS direction
FROM public."Uniswap_V3_burn" b
JOIN public."Uniswap_V3_pools_dim" d ON d.pool = b.pool
LEFT JOIN public.token_prices p0
  ON p0.address = d.token0
 AND p0.date = date_trunc('day', to_timestamp(b."blockTimestamp"))::date
LEFT JOIN public.token_prices p1
  ON p1.address = d.token1
 AND p1.date = date_trunc('day', to_timestamp(b."blockTimestamp"))::date;

CREATE OR REPLACE VIEW public.ethena_usde_mint_usd_tx AS
SELECT
  t.id,
  t."chainId" AS chain_id,
  t."blockNumber" AS block_number,
  t."blockTimestamp" AS block_timestamp,
  date_trunc('day', to_timestamp(t."blockTimestamp"))::date AS day_utc,
  t."txHash" AS tx_hash,
  t."logIndex" AS log_index,
  t.token,
  'USDe'::text AS symbol,
  t."from" AS from_address,
  t."to" AS to_address,
  t.value AS amount_raw,
  (t.value / 1e18) AS amount,
  p.price AS token_price_usd,
  ((t.value / 1e18) * p.price) AS usd_value,
  'ethena_usde_mint_proxy'::text AS flow_type,
  'inflow'::text AS direction
FROM public."Ethena_usde_Transfer" t
LEFT JOIN public.token_prices p
  ON lower(p.address) = lower(t.token)
 AND p.date = date_trunc('day', to_timestamp(t."blockTimestamp"))::date
WHERE lower(t."from") = '0x0000000000000000000000000000000000000000';

CREATE OR REPLACE VIEW public.ethena_usde_burn_usd_tx AS
SELECT
  t.id,
  t."chainId" AS chain_id,
  t."blockNumber" AS block_number,
  t."blockTimestamp" AS block_timestamp,
  date_trunc('day', to_timestamp(t."blockTimestamp"))::date AS day_utc,
  t."txHash" AS tx_hash,
  t."logIndex" AS log_index,
  t.token,
  'USDe'::text AS symbol,
  t."from" AS from_address,
  t."to" AS to_address,
  t.value AS amount_raw,
  (t.value / 1e18) AS amount,
  p.price AS token_price_usd,
  ((t.value / 1e18) * p.price) AS usd_value,
  'ethena_usde_burn_proxy'::text AS flow_type,
  'outflow'::text AS direction
FROM public."Ethena_usde_Transfer" t
LEFT JOIN public.token_prices p
  ON lower(p.address) = lower(t.token)
 AND p.date = date_trunc('day', to_timestamp(t."blockTimestamp"))::date
WHERE lower(t."to") = '0x0000000000000000000000000000000000000000';

CREATE OR REPLACE VIEW public.ethena_usdtb_mint_usd_tx AS
SELECT
  t.id,
  t."chainId" AS chain_id,
  t."blockNumber" AS block_number,
  t."blockTimestamp" AS block_timestamp,
  date_trunc('day', to_timestamp(t."blockTimestamp"))::date AS day_utc,
  t."txHash" AS tx_hash,
  t."logIndex" AS log_index,
  t.token,
  'USDTb'::text AS symbol,
  t."from" AS from_address,
  t."to" AS to_address,
  t.value AS amount_raw,
  (t.value / 1e18) AS amount,
  p.price AS token_price_usd,
  ((t.value / 1e18) * p.price) AS usd_value,
  'ethena_usdtb_mint_proxy'::text AS flow_type,
  'inflow'::text AS direction
FROM public."Ethena_usdtb_Transfer" t
LEFT JOIN public.token_prices p
  ON lower(p.address) = lower(t.token)
 AND p.date = date_trunc('day', to_timestamp(t."blockTimestamp"))::date
WHERE lower(t."from") = '0x0000000000000000000000000000000000000000';

CREATE OR REPLACE VIEW public.ethena_usdtb_burn_usd_tx AS
SELECT
  t.id,
  t."chainId" AS chain_id,
  t."blockNumber" AS block_number,
  t."blockTimestamp" AS block_timestamp,
  date_trunc('day', to_timestamp(t."blockTimestamp"))::date AS day_utc,
  t."txHash" AS tx_hash,
  t."logIndex" AS log_index,
  t.token,
  'USDTb'::text AS symbol,
  t."from" AS from_address,
  t."to" AS to_address,
  t.value AS amount_raw,
  (t.value / 1e18) AS amount,
  p.price AS token_price_usd,
  ((t.value / 1e18) * p.price) AS usd_value,
  'ethena_usdtb_burn_proxy'::text AS flow_type,
  'outflow'::text AS direction
FROM public."Ethena_usdtb_Transfer" t
LEFT JOIN public.token_prices p
  ON lower(p.address) = lower(t.token)
 AND p.date = date_trunc('day', to_timestamp(t."blockTimestamp"))::date
WHERE lower(t."to") = '0x0000000000000000000000000000000000000000';

-- Unified "major transactions responsible" layer (all currently tracked flow event types)
CREATE OR REPLACE VIEW public.flowwatch_major_flow_txs_usd AS
SELECT
  chain_id, block_number, block_timestamp, day_utc, tx_hash, log_index,
  'uniswap_v3'::text AS protocol,
  pool AS entity_address,
  (COALESCE(symbol0,'') || '/' || COALESCE(symbol1,'')) AS entity_label,
  flow_type, direction, usd_value,
  amount0::text AS amount_leg0,
  symbol0 AS symbol_leg0,
  amount1::text AS amount_leg1,
  symbol1 AS symbol_leg1
FROM public.uniswap_v3_mint_usd_tx
UNION ALL
SELECT
  chain_id, block_number, block_timestamp, day_utc, tx_hash, log_index,
  'uniswap_v3'::text AS protocol,
  pool AS entity_address,
  (COALESCE(symbol0,'') || '/' || COALESCE(symbol1,'')) AS entity_label,
  flow_type, direction, usd_value,
  amount0::text AS amount_leg0,
  symbol0 AS symbol_leg0,
  amount1::text AS amount_leg1,
  symbol1 AS symbol_leg1
FROM public.uniswap_v3_burn_usd_tx
UNION ALL
SELECT
  chain_id, block_number, block_timestamp, day_utc, tx_hash, log_index,
  'ethena_usde'::text AS protocol,
  token AS entity_address,
  symbol AS entity_label,
  flow_type, direction, usd_value,
  amount::text AS amount_leg0,
  symbol AS symbol_leg0,
  NULL::text AS amount_leg1,
  NULL::text AS symbol_leg1
FROM public.ethena_usde_mint_usd_tx
UNION ALL
SELECT
  chain_id, block_number, block_timestamp, day_utc, tx_hash, log_index,
  'ethena_usde'::text AS protocol,
  token AS entity_address,
  symbol AS entity_label,
  flow_type, direction, usd_value,
  amount::text AS amount_leg0,
  symbol AS symbol_leg0,
  NULL::text AS amount_leg1,
  NULL::text AS symbol_leg1
FROM public.ethena_usde_burn_usd_tx
UNION ALL
SELECT
  chain_id, block_number, block_timestamp, day_utc, tx_hash, log_index,
  'ethena_usdtb'::text AS protocol,
  token AS entity_address,
  symbol AS entity_label,
  flow_type, direction, usd_value,
  amount::text AS amount_leg0,
  symbol AS symbol_leg0,
  NULL::text AS amount_leg1,
  NULL::text AS symbol_leg1
FROM public.ethena_usdtb_mint_usd_tx
UNION ALL
SELECT
  chain_id, block_number, block_timestamp, day_utc, tx_hash, log_index,
  'ethena_usdtb'::text AS protocol,
  token AS entity_address,
  symbol AS entity_label,
  flow_type, direction, usd_value,
  amount::text AS amount_leg0,
  symbol AS symbol_leg0,
  NULL::text AS amount_leg1,
  NULL::text AS symbol_leg1
FROM public.ethena_usdtb_burn_usd_tx;

-- ============================================================
-- 2) DAILY NET FLOW VIEWS (inflow - outflow)
-- ============================================================

CREATE OR REPLACE VIEW public.uniswap_v3_daily_net_flow_usd AS
SELECT
  COALESCE(i.date, o.date) AS date,
  COALESCE(i.pool, o.pool) AS pool,
  COALESCE(i.symbol0, o.symbol0) AS symbol0,
  COALESCE(i.symbol1, o.symbol1) AS symbol1,
  COALESCE(i.mint_events, 0) AS mint_events,
  COALESCE(o.burn_events, 0) AS burn_events,
  COALESCE(i.inflow_usd, 0) AS inflow_usd,
  COALESCE(o.outflow_usd, 0) AS outflow_usd,
  (COALESCE(i.inflow_usd, 0) - COALESCE(o.outflow_usd, 0)) AS net_flow_usd,
  (COALESCE(i.inflow_usd, 0) + COALESCE(o.outflow_usd, 0)) AS gross_liquidity_flow_usd
FROM public.uniswap_v3_daily_inflow_usd i
FULL OUTER JOIN public.uniswap_v3_daily_outflow_usd o
  ON o.date = i.date AND o.pool = i.pool;

CREATE OR REPLACE VIEW public.ethena_usde_daily_net_flow_usd AS
SELECT
  COALESCE(i.date, o.date) AS date,
  COALESCE(i.token, o.token) AS token,
  COALESCE(i.symbol, o.symbol, 'USDe') AS symbol,
  COALESCE(i.transfer_events, 0) AS inflow_transfer_events,
  COALESCE(o.transfer_events, 0) AS outflow_transfer_events,
  COALESCE(i.amount, 0) AS inflow_amount,
  COALESCE(o.amount, 0) AS outflow_amount,
  COALESCE(i.inflow_usd, 0) AS inflow_usd,
  COALESCE(o.outflow_usd, 0) AS outflow_usd,
  (COALESCE(i.inflow_usd, 0) - COALESCE(o.outflow_usd, 0)) AS net_flow_usd,
  (COALESCE(i.inflow_usd, 0) + COALESCE(o.outflow_usd, 0)) AS gross_mint_burn_flow_usd
FROM public."Ethena_usde_Inflow" i
FULL OUTER JOIN public."Ethena_usde_Outflow" o
  ON o.date = i.date AND o.token = i.token;

CREATE OR REPLACE VIEW public.ethena_usdtb_daily_net_flow_usd AS
SELECT
  COALESCE(i.date, o.date) AS date,
  COALESCE(i.token, o.token) AS token,
  COALESCE(i.symbol, o.symbol, 'USDTb') AS symbol,
  COALESCE(i.transfer_events, 0) AS inflow_transfer_events,
  COALESCE(o.transfer_events, 0) AS outflow_transfer_events,
  COALESCE(i.amount, 0) AS inflow_amount,
  COALESCE(o.amount, 0) AS outflow_amount,
  COALESCE(i.inflow_usd, 0) AS inflow_usd,
  COALESCE(o.outflow_usd, 0) AS outflow_usd,
  (COALESCE(i.inflow_usd, 0) - COALESCE(o.outflow_usd, 0)) AS net_flow_usd,
  (COALESCE(i.inflow_usd, 0) + COALESCE(o.outflow_usd, 0)) AS gross_mint_burn_flow_usd
FROM public."Ethena_usdtb_Inflow" i
FULL OUTER JOIN public."Ethena_usdtb_Outflow" o
  ON o.date = i.date AND o.token = i.token;

-- Unified daily net flow view across tracked entities
CREATE OR REPLACE VIEW public.flowwatch_daily_net_flows_usd AS
SELECT
  date,
  'uniswap_v3'::text AS protocol,
  pool AS entity_address,
  (COALESCE(symbol0,'') || '/' || COALESCE(symbol1,'')) AS entity_label,
  inflow_usd,
  outflow_usd,
  net_flow_usd,
  gross_liquidity_flow_usd AS gross_flow_usd,
  mint_events AS inflow_event_count,
  burn_events AS outflow_event_count
FROM public.uniswap_v3_daily_net_flow_usd
UNION ALL
SELECT
  date,
  'ethena_usde'::text AS protocol,
  token AS entity_address,
  symbol AS entity_label,
  inflow_usd,
  outflow_usd,
  net_flow_usd,
  gross_mint_burn_flow_usd AS gross_flow_usd,
  inflow_transfer_events AS inflow_event_count,
  outflow_transfer_events AS outflow_event_count
FROM public.ethena_usde_daily_net_flow_usd
UNION ALL
SELECT
  date,
  'ethena_usdtb'::text AS protocol,
  token AS entity_address,
  symbol AS entity_label,
  inflow_usd,
  outflow_usd,
  net_flow_usd,
  gross_mint_burn_flow_usd AS gross_flow_usd,
  inflow_transfer_events AS inflow_event_count,
  outflow_transfer_events AS outflow_event_count
FROM public.ethena_usdtb_daily_net_flow_usd;

-- ============================================================
-- 3) PERIOD SUMMARY VIEWS (pass start/end via WHERE on the daily view)
-- ============================================================

CREATE OR REPLACE VIEW public.flowwatch_period_net_flows_usd AS
SELECT
  protocol,
  entity_address,
  entity_label,
  MIN(date) AS period_start,
  MAX(date) AS period_end,
  SUM(inflow_usd) AS inflow_usd,
  SUM(outflow_usd) AS outflow_usd,
  SUM(net_flow_usd) AS net_flow_usd,
  SUM(gross_flow_usd) AS gross_flow_usd,
  SUM(inflow_event_count) AS inflow_event_count,
  SUM(outflow_event_count) AS outflow_event_count
FROM public.flowwatch_daily_net_flows_usd
GROUP BY protocol, entity_address, entity_label;

-- TVL change helper (daily deltas; use WHERE for period and aggregate in queries)
CREATE OR REPLACE VIEW public.flowwatch_tvl_daily_changes_usd AS
SELECT
  date,
  'ethena'::text AS protocol,
  'total_protocol'::text AS scope,
  tvl_usd,
  (tvl_usd - LAG(tvl_usd) OVER (ORDER BY date)) AS tvl_change_usd_1d,
  ((tvl_usd / NULLIF(LAG(tvl_usd) OVER (ORDER BY date), 0)) - 1) * 100 AS tvl_change_pct_1d,
  source
FROM public.ethena_daily_tvl_usd
UNION ALL
SELECT
  date,
  'uniswap_v3'::text AS protocol,
  'ethereum_chain'::text AS scope,
  tvl_usd,
  (tvl_usd - LAG(tvl_usd) OVER (ORDER BY date)) AS tvl_change_usd_1d,
  ((tvl_usd / NULLIF(LAG(tvl_usd) OVER (ORDER BY date), 0)) - 1) * 100 AS tvl_change_pct_1d,
  source
FROM public.uniswap_v3_ethereum_daily_tvl_usd;

COMMIT;
