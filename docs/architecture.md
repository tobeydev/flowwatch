# FlowWatch Architecture

## Overview

FlowWatch is a local-first analytics stack that turns selected onchain events into deterministic capital-flow metrics and exposes them via API + MCP.

```text
                         +-----------------------------+
Ethereum RPC -----------> | Envio HyperIndex (Node/TS)  |
                         | envio_extraction/           |
                         +-------------+---------------+
                                       |
                                       | writes indexed entities
                                       v
                         +-----------------------------+
                         | Postgres (envio-dev)        |
                         | - Envio raw/event tables    |
                         | - token_prices (CSV load)   |
                         | - TVL tables (DefiLlama)    |
                         | - daily flow tables/views   |
                         +------+---------------+------+
                                |               |
                    SQL queries |               | SQL queries
                                v               v
                  +-------------------+   +----------------------+
                  | FastAPI (03_api)  |   | MCP Server (04_mcp)  |
                  | deterministic REST|   | deterministic tools  |
                  +---------+---------+   +----------+-----------+
                            |                        |
                            v                        v
                  +-------------------+   +----------------------+
                  | Streamlit (05_ui) |   | MCP AI client        |
                  | dashboard         |   | (Claude/Cursor/etc.) |
                  +-------------------+   +----------------------+
```

## Components

### 1) Indexing (`envio_extraction/`)
- HyperIndex indexer (`config.yaml`, `schema.graphql`, `src/EventHandlers.ts`)
- Indexes:
  - Uniswap V3 `Mint` / `Burn` for 5 selected Ethereum pools
  - Ethena `Transfer` for USDe/USDtb (used as mint/burn proxy via zero address)
- Produces raw indexed tables in Postgres.

### 2) Deterministic analytics layer (Postgres)
Manual (reproducible) objects built by scripts:
- `public.token_prices` (daily USD prices; CoinGecko CSV snapshot/load)
- `public.ethena_daily_tvl_usd`, `public.uniswap_v3_ethereum_daily_tvl_usd` (DefiLlama snapshots)
- daily flow tables (`scripts/refresh_flow_tables.sql`)
- net-flow and tx-evidence views (`scripts/create_flowwatch_metrics_views.sql`)

`envio_extraction/scripts/bootstrap_db.sh` rebuilds this layer after DB reset.

### 3) API (`03_api/`)
FastAPI service with deterministic SQL endpoints (no LLM math):
- `/flows/protocol`
- `/flows/top-outflows`
- `/transactions/major`
- `/tvl/compare`
- `/alerts/unusual-movements`

### 4) MCP server (`04_mcp_server/`)
MCP stdio server exposing deterministic tools/resources/prompts. Tools call Python functions that execute fixed SQL queries.

### 5) UI (`05_ui/`)
Streamlit dashboard consuming the FastAPI endpoints.

## Design choices
- **Deterministic calculations** in SQL/Python, not in the LLM.
- **MCP tools wrap fixed functions** (safe/consistent) instead of model-written SQL.
- **Manual analytics objects are reproducible** via bootstrap script because local Envio DB resets can wipe them.
- **TVL and flow are separated** (different sources and semantics).
