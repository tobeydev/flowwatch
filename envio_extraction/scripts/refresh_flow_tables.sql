BEGIN;

-- Drop dependent metric views first (recreated by scripts/create_flowwatch_metrics_views.sql / bootstrap_db.sh)
DROP VIEW IF EXISTS public.flowwatch_period_net_flows_usd;
DROP VIEW IF EXISTS public.flowwatch_daily_net_flows_usd;
DROP VIEW IF EXISTS public.uniswap_v3_daily_net_flow_usd;
DROP VIEW IF EXISTS public.ethena_usde_daily_net_flow_usd;
DROP VIEW IF EXISTS public.ethena_usdtb_daily_net_flow_usd;

DROP TABLE IF EXISTS public.uniswap_v3_daily_inflow_usd;
DROP TABLE IF EXISTS public.uniswap_v3_daily_outflow_usd;
DROP TABLE IF EXISTS public.ethena_daily_inflow_usd;
DROP TABLE IF EXISTS public.ethena_daily_outflow_usd;
DROP TABLE IF EXISTS public."Ethena_usde_Inflow";
DROP TABLE IF EXISTS public."Ethena_usde_Outflow";
DROP TABLE IF EXISTS public."Ethena_usdtb_Inflow";
DROP TABLE IF EXISTS public."Ethena_usdtb_Outflow";

CREATE TABLE public.uniswap_v3_daily_inflow_usd AS
SELECT
  date_trunc('day', to_timestamp(m."blockTimestamp"))::date AS date,
  m.pool,
  d.symbol0,
  d.symbol1,
  COUNT(*) AS mint_events,
  SUM(m.amount0 / power(10::numeric, d.decimals_token0)) AS amount0,
  SUM(m.amount1 / power(10::numeric, d.decimals_token1)) AS amount1,
  SUM((m.amount0 / power(10::numeric, d.decimals_token0)) * p0.price
    + (m.amount1 / power(10::numeric, d.decimals_token1)) * p1.price) AS inflow_usd
FROM public."Uniswap_V3_mint" m
JOIN public."Uniswap_V3_pools_dim" d ON d.pool = m.pool
LEFT JOIN public.token_prices p0 ON p0.address = d.token0 AND p0.date = date_trunc('day', to_timestamp(m."blockTimestamp"))::date
LEFT JOIN public.token_prices p1 ON p1.address = d.token1 AND p1.date = date_trunc('day', to_timestamp(m."blockTimestamp"))::date
GROUP BY 1,2,3,4;

CREATE TABLE public.uniswap_v3_daily_outflow_usd AS
SELECT
  date_trunc('day', to_timestamp(b."blockTimestamp"))::date AS date,
  b.pool,
  d.symbol0,
  d.symbol1,
  COUNT(*) AS burn_events,
  SUM(b.amount0 / power(10::numeric, d.decimals_token0)) AS amount0,
  SUM(b.amount1 / power(10::numeric, d.decimals_token1)) AS amount1,
  SUM((b.amount0 / power(10::numeric, d.decimals_token0)) * p0.price
    + (b.amount1 / power(10::numeric, d.decimals_token1)) * p1.price) AS outflow_usd
FROM public."Uniswap_V3_burn" b
JOIN public."Uniswap_V3_pools_dim" d ON d.pool = b.pool
LEFT JOIN public.token_prices p0 ON p0.address = d.token0 AND p0.date = date_trunc('day', to_timestamp(b."blockTimestamp"))::date
LEFT JOIN public.token_prices p1 ON p1.address = d.token1 AND p1.date = date_trunc('day', to_timestamp(b."blockTimestamp"))::date
GROUP BY 1,2,3,4;

CREATE TABLE public."Ethena_usde_Inflow" AS
SELECT
  date_trunc('day', to_timestamp(t."blockTimestamp"))::date AS date,
  t.token,
  'USDe'::text AS symbol,
  COUNT(*) AS transfer_events,
  SUM(t.value / 1e18) AS amount,
  SUM((t.value / 1e18) * p.price) AS inflow_usd
FROM public."Ethena_usde_Transfer" t
LEFT JOIN public.token_prices p
  ON lower(p.address) = lower(t.token)
 AND p.date = date_trunc('day', to_timestamp(t."blockTimestamp"))::date
WHERE lower(t."from") = '0x0000000000000000000000000000000000000000'
GROUP BY 1,2,3;

CREATE TABLE public."Ethena_usde_Outflow" AS
SELECT
  date_trunc('day', to_timestamp(t."blockTimestamp"))::date AS date,
  t.token,
  'USDe'::text AS symbol,
  COUNT(*) AS transfer_events,
  SUM(t.value / 1e18) AS amount,
  SUM((t.value / 1e18) * p.price) AS outflow_usd
FROM public."Ethena_usde_Transfer" t
LEFT JOIN public.token_prices p
  ON lower(p.address) = lower(t.token)
 AND p.date = date_trunc('day', to_timestamp(t."blockTimestamp"))::date
WHERE lower(t."to") = '0x0000000000000000000000000000000000000000'
GROUP BY 1,2,3;

CREATE TABLE public."Ethena_usdtb_Inflow" AS
SELECT
  date_trunc('day', to_timestamp(t."blockTimestamp"))::date AS date,
  t.token,
  'USDTb'::text AS symbol,
  COUNT(*) AS transfer_events,
  SUM(t.value / 1e18) AS amount,
  SUM((t.value / 1e18) * p.price) AS inflow_usd
FROM public."Ethena_usdtb_Transfer" t
LEFT JOIN public.token_prices p
  ON lower(p.address) = lower(t.token)
 AND p.date = date_trunc('day', to_timestamp(t."blockTimestamp"))::date
WHERE lower(t."from") = '0x0000000000000000000000000000000000000000'
GROUP BY 1,2,3;

CREATE TABLE public."Ethena_usdtb_Outflow" AS
SELECT
  date_trunc('day', to_timestamp(t."blockTimestamp"))::date AS date,
  t.token,
  'USDTb'::text AS symbol,
  COUNT(*) AS transfer_events,
  SUM(t.value / 1e18) AS amount,
  SUM((t.value / 1e18) * p.price) AS outflow_usd
FROM public."Ethena_usdtb_Transfer" t
LEFT JOIN public.token_prices p
  ON lower(p.address) = lower(t.token)
 AND p.date = date_trunc('day', to_timestamp(t."blockTimestamp"))::date
WHERE lower(t."to") = '0x0000000000000000000000000000000000000000'
GROUP BY 1,2,3;

ALTER TABLE public.uniswap_v3_daily_inflow_usd ADD PRIMARY KEY (date, pool);
ALTER TABLE public.uniswap_v3_daily_outflow_usd ADD PRIMARY KEY (date, pool);
ALTER TABLE public."Ethena_usde_Inflow" ADD PRIMARY KEY (date, token);
ALTER TABLE public."Ethena_usde_Outflow" ADD PRIMARY KEY (date, token);
ALTER TABLE public."Ethena_usdtb_Inflow" ADD PRIMARY KEY (date, token);
ALTER TABLE public."Ethena_usdtb_Outflow" ADD PRIMARY KEY (date, token);

COMMIT;
