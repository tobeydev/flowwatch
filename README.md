# FlowWatch (Capstone Project 4)

FlowWatch is a minimal onchain **capital-flow / liquidity intelligence** stack for Ethereum:
- **Envio HyperIndex** indexes onchain events into Postgres
- **SQL views/tables** compute deterministic flow metrics (USD)
- **FastAPI** exposes deterministic analytics endpoints
- **MCP server** exposes those analytics as MCP tools/resources/prompts (no ad-hoc LLM SQL)
- **Streamlit** provides a simple dashboard

## Current scope (explicit)
- Chain: Ethereum mainnet
- Uniswap V3 pools (Mint/Burn liquidity events):
  - `0x8ad599c3A0ff1De082011EFDDc58f1908eb6e6D8` (USDC/WETH 0.3%)
  - `0x88e6A0c2dDD26FEEb64F039a2c41296FcB3f5640` (USDC/WETH 0.05%)
  - `0x4e68Ccd3E89f51C3074ca5072bbAC773960dFa36` (WETH/USDT 0.3%)
  - `0x3416cF6C708Da44DB2624D63ea0AAef7113527C6` (USDC/USDT 0.01%)
  - `0xbAFeAd7c60Ea473758ED6c6021505E8BBd7e8E5d` (AUSD/USDC 0.01%)
- Ethena token transfers (mint/burn proxy via zero-address Transfer):
  - USDe `0x4c9EDD5852cd905f086C759E8383e09bff1E68B3`
  - USDtb `0xC139190F447e929f090Edeb554D95AbB8b18aC1C`
- TVL source (separate from flows): DefiLlama (Ethena protocol TVL, Uniswap V3 Ethereum TVL)

## Architecture

```text
Ethereum RPC
  -> Envio HyperIndex (envio_extraction)
     -> Postgres (envio-dev)
        -> Raw indexed tables (Uniswap_V3_*, Ethena_*_Transfer)
        -> Manual analytics tables/views (token_prices, flow tables, net-flow views, TVL tables)
           -> FastAPI (03_api)  -----------------------> Streamlit UI (05_ui)
           -> MCP server (04_mcp_server, tools/resources/prompts)
                 -> MCP-capable AI client (Claude Desktop / Cursor etc.)
```

## Repo layout
- `envio_extraction/` — Envio indexer, schema/config/handlers, SQL/scripts for prices/flows/TVL/bootstrap
- `03_api/` — FastAPI deterministic analytics API
- `04_mcp_server/` — MCP server exposing FlowWatch tools/resources/prompts
- `05_ui/` — Streamlit dashboard
- `docs/` — architecture, schema/data dictionary, sources/limitations, MCP tool docs
- `envio_extraction/docs/` — metric definitions + DB bootstrap notes

## One-command local run (API + UI)

### 0) Prereqs
- Docker (for local Envio Postgres)
- Node/pnpm (for Envio)
- Python 3.11+

### 1) Start indexer / DB (Envio local dev)
In one terminal:

```bash
cd /home/tobey/flowwatch/envio_extraction
pnpm dev
```

If ports conflict (common on this machine), use:

```bash
cd /home/tobey/flowwatch/envio_extraction
ENVIO_PG_PORT=5434 HASURA_EXTERNAL_PORT=8081 pnpm dev
```

### 2) Bootstrap manual analytics objects (after reset/restart)
After Envio tables exist (and especially after `--restart` / DB reset):

```bash
cd /home/tobey/flowwatch/envio_extraction
./scripts/bootstrap_db.sh
```

### 3) Run API + UI
In a second terminal:

```bash
cd /home/tobey/flowwatch
./scripts/run_local.sh
```

- API: `http://localhost:8000` (docs: `/docs`)
- UI: `http://localhost:8501`

## Manual run (separate terminals)

### API
```bash
cd /home/tobey/flowwatch
PYTHONPATH=03_api DATABASE_URL=postgresql://postgres:testing@localhost:5434/envio-dev \
  03_api/.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### UI
```bash
cd /home/tobey/flowwatch/05_ui
FLOWWATCH_API_URL=http://localhost:8000 ../03_api/.venv/bin/streamlit run app.py
```

## MCP server (for AI demo)
The MCP server is a **stdio** MCP server (it waits for an MCP client).

- Command: `/home/tobey/flowwatch/04_mcp_server/.venv/bin/python`
- Args: `["-m", "app.server"]`
- CWD: `/home/tobey/flowwatch/04_mcp_server`
- Env: `DATABASE_URL=postgresql://postgres:testing@localhost:5434/envio-dev`

See `04_mcp_server/README.md` and `docs/mcp_tools.md`.

## Deployment (public URL)

FlowWatch is deployed as:

- **Render**: Postgres + FastAPI (`render.yaml` blueprint)
- **Streamlit Community Cloud**: dashboard from `05_ui/app.py`, with `FLOWWATCH_API_URL` set to the Render API URL

Result: a public URL like `https://flowwatch.streamlit.app` instead of `localhost:8501`.

Full step-by-step guide (including database export/restore and troubleshooting):
`docs/deployment.md`.

Quick version:

```bash
# 1. push to GitHub, then apply render.yaml in Render (New -> Blueprint)
# 2. export local DB and restore into Render Postgres
./scripts/export_local_db.sh
DATABASE_URL='postgresql://...?sslmode=require' ./scripts/load_remote_db.sh
# 3. Streamlit Cloud -> New app -> repo, main file 05_ui/app.py
#    secret: FLOWWATCH_API_URL = "https://<your-api>.onrender.com"
```

## Key docs
- `docs/architecture.md` — architecture + data flow
- `docs/schema.md` — schema / data dictionary
- `docs/sources_and_limitations.md` — sources, assumptions, limitations
- `docs/mcp_tools.md` — MCP tools/resources/prompts
- `docs/deployment.md` — deploy API/DB on Render + UI on Streamlit Cloud
- `envio_extraction/docs/flowwatch_metric_definitions.md` — metric semantics
- `envio_extraction/docs/db_bootstrap.md` — DB reset/bootstrap procedure

## Demo prompt (MCP)
Use an MCP-capable client connected to the FlowWatch MCP server:

> Which DeFi protocols experienced the largest USDC capital outflows over the last seven days? Identify the major transactions responsible and compare them with their previous 30-day activity.
> Use FlowWatch MCP tools only. Be explicit about dataset scope. Include tx hashes/dates and the computed 7d vs previous-30d numbers.
