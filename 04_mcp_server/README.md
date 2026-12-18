# FlowWatch MCP Server

Deterministic MCP server for FlowWatch analytics. Tools call DB-backed Python functions (SQL is fixed inside code), not ad-hoc model-generated SQL.

## Setup

```bash
cd /home/tobey/flowwatch/04_mcp_server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

## Run (stdio MCP)

```bash
cd /home/tobey/flowwatch/04_mcp_server
DATABASE_URL=postgresql://postgres:testing@localhost:5434/envio-dev \
  .venv/bin/python -m app.server
```

If your MCP client launches commands by args, use:
- command: `/home/tobey/flowwatch/04_mcp_server/.venv/bin/python`
- args: `-m app.server`
- cwd: `/home/tobey/flowwatch/04_mcp_server`

## Connect an MCP client

This is a **stdio** server: the client starts the Python process itself and talks to it over
stdin/stdout. There is no URL to connect to, and no authentication built in — it is intended to
run locally under your own account.

Any MCP-capable client works (Claude Desktop, Cursor, Claude Code, etc.). For Claude Desktop, add
this to `claude_desktop_config.json` and restart the app:

```json
{
  "mcpServers": {
    "flowwatch": {
      "command": "/home/tobey/flowwatch/04_mcp_server/.venv/bin/python",
      "args": ["-m", "app.server"],
      "cwd": "/home/tobey/flowwatch/04_mcp_server",
      "env": {
        "DATABASE_URL": "postgresql://postgres:testing@localhost:5434/envio-dev"
      }
    }
  }
}
```

Use the same `command` / `args` / `cwd` / `env` values in Cursor's MCP settings. Adjust the
absolute paths if the repo is cloned elsewhere. If your MCP client runs on Windows while the repo
lives in WSL, launch the command through WSL (`wsl.exe`) and use the WSL path to the venv python.

To sanity-check without a client, run the command above in a terminal: it should start and wait
quietly for stdio messages (no output means it launched successfully). `docs/demo_script.md` has
the demo prompt to use once the client shows the FlowWatch tools.

## Using the hosted database / sharing with another developer

The MCP process still runs on the developer's machine, but `DATABASE_URL` can point to any
reachable Postgres that contains the FlowWatch tables/views — including the hosted Render database.
Use its **External Database URL** with `?sslmode=require` (see `docs/deployment.md`).

Prefer a dedicated **read-only** role instead of sharing the sync credentials. Create it once as
the database owner:

```sql
CREATE ROLE flowwatch_reader WITH LOGIN PASSWORD '<strong-password>';
GRANT USAGE ON SCHEMA public TO flowwatch_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO flowwatch_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO flowwatch_reader;
```

Then give the other developer a URL like:

```text
postgresql://flowwatch_reader:<password>@<host>:5432/<database>?sslmode=require
```

The MCP tools only issue `SELECT`s, so a read-only role is sufficient. Never commit real
credentials — keep them in the local `.env` (or the client's `env` config).

> Important: `scripts/sync_hosted_db.sh` replaces the hosted `public` schema on every refresh,
> which drops object-level grants. To re-apply them automatically, add
> `FLOWWATCH_READONLY_ROLE=flowwatch_reader` to `~/.config/flowwatch/hosted.env`;
> `scripts/load_remote_db.sh` re-grants `SELECT` after each restore.

If you do not want to share database access at all, the public FastAPI endpoints are the safer
alternative; using them from MCP would require a thin wrapper around those endpoints instead of
`app/db.py`.

## Tools

- `get_protocol_capital_flows` — daily USD inflow/outflow/net/gross by protocol/entity
- `get_token_inflows` — top inflow tx/events for a token (Ethena mint-proxy transfers)
- `get_token_outflows` — top outflow tx/events for a token (Ethena burn-proxy transfers)
- `get_liquidity_movements` — liquidity movement events with tx evidence (Uniswap mints/burns, Ethena mint/burn proxy)
- `compare_protocol_tvl` — Ethena vs Uniswap V3 Ethereum TVL change (DefiLlama)
- `detect_unusual_capital_movements` — deterministic z-score anomaly rule vs previous N-day baseline

All tools return JSON with `data` + `meta` (`source_tables`, `calculation_notes`, filters/date range).

## Resources

- `flowwatch://registry/protocols` — protocol/pool registry
- `flowwatch://registry/tokens` — token addresses/decimals
- `flowwatch://docs/metric-definitions` — metric definitions / caveats
- `flowwatch://status/data-freshness` — table freshness / row counts

## Prompts

- `seven_day_outflow_investigation`
- `compare_to_previous_30_day_baseline`

## Notes

- Requires the manual analytics tables/views in `envio-dev` (run `envio_extraction/scripts/bootstrap_db.sh` after DB reset).
- TVL change (DefiLlama) is not the same as net capital flow.
