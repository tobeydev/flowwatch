# Deploying FlowWatch

FlowWatch deploys as three pieces:

| Piece | Host | Result |
|---|---|---|
| Postgres (indexed + analytics tables) | Render Postgres | managed DB |
| FastAPI backend (`03_api`) | Render web service | `https://flowwatch-api-0a3f.onrender.com` |
| Streamlit UI (`05_ui`) | Streamlit Community Cloud | `https://flowwatch.streamlit.app` |

The MCP server (`04_mcp_server`) stays local: it is a **stdio** server that an MCP client launches, so it is not deployed.

This guide uses **Render for the API + Postgres** and **Streamlit Community Cloud for the UI**.

---

## 0) Prerequisites

- The repo is pushed to GitHub (`https://github.com/tobeydev/flowwatch`).
- A Render account (GitHub login).
- A Streamlit Community Cloud account (GitHub login).
- The local FlowWatch DB is populated and bootstrapped:
  ```bash
  cd envio_extraction
  ./scripts/bootstrap_db.sh
  ```

> Deploy platforms build from GitHub, so commit and push before starting.

---

## 1) Deploy the API + Postgres on Render

The repo contains `render.yaml`, a Render Blueprint that creates:

- `flowwatch-db` — Postgres database
- `flowwatch-api` — FastAPI service (`03_api`), health check `/health`

### Steps

1. Open the Render Dashboard → **New** → **Blueprint**.
2. Connect the `tobeydev/flowwatch` repo.
3. Render detects `render.yaml` → **Apply**.
4. Wait for both resources to become live.
5. Copy the API URL (e.g. `https://flowwatch-api-0a3f.onrender.com`).
6. Check:
   - `https://<api-url>/health` → `{"status":"ok"}`
   - `https://<api-url>/docs` → Swagger UI

If the API returns 500s at this point, that is expected: the hosted database is still empty. Continue to step 2.

### Notes

- Free Render web services sleep after inactivity; the first request can take 30–60s. The UI retries automatically (3 attempts, 60s timeout).
- Free Render Postgres is fine for a demo, but check Render's current free-tier expiry. For a long-lived deployment, use a persistent Postgres (Neon/Supabase/Render paid) and set `DATABASE_URL` manually on the API service.
- The API reads `DATABASE_URL` from the environment. The blueprint wires it from `flowwatch-db` automatically.

---

## 2) Load the indexed data into the hosted database

The local DB is ~108 MB (raw events + analytics tables). Export the `public` schema and restore it into Render.

1. In Render → `flowwatch-db` → **Connect** → copy the **External Database URL**.
2. Add `?sslmode=require` if it is not already present.
3. Export locally:
   ```bash
   cd /home/tobey/flowwatch
   ./scripts/export_local_db.sh
   ```
   This writes `flowwatch_public.sql.gz` (gitignored).
4. Restore into Render:
   ```bash
   DATABASE_URL='postgresql://flowwatch:...@....render.com/flowwatch?sslmode=require' \
     ./scripts/load_remote_db.sh
   ```
5. Verify the API now returns data:
   ```bash
   curl -s 'https://<api-url>/flows/protocol?protocol=all&limit=1'
   curl -s 'https://<api-url>/tvl/compare?days=30'
   ```

The loader filters `SET transaction_timeout` so a Postgres 18 `pg_dump` also restores into Postgres 16/17.

### Updating the hosted data later

The hosted database is a **snapshot**, not a live replica: it does not update by itself.
Two scripts do the work:

- `scripts/daily_refresh.sh` — waits for the indexer to reach chain head, refreshes
  prices/TVL, rebuilds the derived flow tables and metric views, then calls the sync
- `scripts/sync_hosted_db.sh` — exports local Postgres and replaces the hosted `public` schema

`refresh_token_prices.sh` rebuilds the metric views after reloading prices
(`refresh_flow_tables.sql` drops them); without that step the API loses
`flowwatch_daily_net_flows_usd` after every refresh.

#### Automated (recommended)

`scripts/install_schedule.sh` links systemd **user** units from `deploy/systemd/`:

| Unit | What it does |
| --- | --- |
| `flowwatch-indexer.service` | keeps `envio start` running, restarts on failure, resumes from its checkpoint after sleep |
| `flowwatch-refresh.timer` | runs `daily_refresh.sh` daily at 06:30 with `Persistent=true` |
| `flowwatch-keepalive.timer` | pings `/health` every 10 minutes so the free Render service stays warm |

```bash
./scripts/install_schedule.sh 'postgresql://...:5432/flowwatch_xxx?sslmode=require'
```

The connection string is written to `~/.config/flowwatch/hosted.env` (mode `0600`) and read
at run time. Omit the argument to leave the hosted sync disabled and only refresh locally.

`Persistent=true` is the important part: cron silently skips jobs that fall inside a suspend
or power-off window, which is why the old 01:15 cron entries never ran on this machine.

The refresh is also resilient to flaky upstreams: each step is retried up to 3 times, and the
price extractor retries DNS/network failures (e.g. `getaddrinfo EAI_AGAIN` while the host network
is coming up) before falling back to cached prices (forward-filled up to 7 days, with a warning)
so the hosted snapshot still advances. If a step ultimately fails, the log says so explicitly —
check it rather than assuming the timer fired successfully.

Check/observe:

```bash
systemctl --user list-timers flowwatch-refresh.timer
systemctl --user status flowwatch-indexer.service
journalctl --user -u flowwatch-indexer -u flowwatch-refresh
tail -f ~/.local/state/flowwatch/refresh.log
# per-step logs:
tail -f ~/.local/state/flowwatch/{token_prices_refresh,ethena_tvl_refresh,uniswap_v3_tvl_refresh}.log
```

Caveats:

- User units start when you log in. With `Linger=no` they stop at logout; run
  `sudo loginctl enable-linger tobey` to keep them running headless.
- `sync_hosted_db.sh` drops and recreates the hosted `public` schema, so the API returns
  errors for the few seconds the restore takes (the refresh log shows the row counts when
  it finishes). This also drops object grants; if you share read-only access (e.g. for the MCP
  server), add `FLOWWATCH_READONLY_ROLE=flowwatch_reader` to `~/.config/flowwatch/hosted.env`
  and `load_remote_db.sh` will re-grant `SELECT` after each restore. See
  `04_mcp_server/README.md` for the client config and role setup.

#### Manual

```bash
# 1. Local Envio indexer must be running and caught up
cd envio_extraction
ENVIO_PG_PORT=5434 HASURA_EXTERNAL_PORT=8081 pnpm exec envio start

# 2. In another terminal: prices, TVL, flow tables + metric views
./scripts/refresh_token_prices.sh
./scripts/refresh_ethena_tvl.sh
./scripts/refresh_uniswap_v3_tvl.sh

# 3. Export + replace the hosted public schema
cd ..
DATABASE_URL='postgresql://...:5432/flowwatch_xxx?sslmode=require' \
  ./scripts/sync_hosted_db.sh
```

TVL/prices refresh details are documented in `envio_extraction/docs/db_bootstrap.md`.

---

## 3) Deploy the UI on Streamlit Community Cloud

1. Go to <https://share.streamlit.io> → **Create app** → **Deploy a public app from GitHub**.
2. Repo: `tobeydev/flowwatch`
3. Branch: `main`
4. Main file path: `05_ui/app.py`
5. (Optional) In **Advanced settings**:
   - Python version: **3.12**
   - Secrets:
     ```toml
     FLOWWATCH_API_URL = "https://flowwatch-api-0a3f.onrender.com"
     # Optional: tune cold-start tolerance (defaults shown)
     FLOWWATCH_API_TIMEOUT = "120"
     FLOWWATCH_API_ATTEMPTS = "4"
     ```
6. Click **Deploy**.

Streamlit installs `05_ui/requirements.txt` and starts the dashboard. The UI reads the API URL from either the environment or Streamlit secrets.

### Choose the FlowWatch URL

After deploy: **Manage app** → **Settings** → **General** → **App URL**. Pick a subdomain such as:

- `flowwatch.streamlit.app`
- `flowwatch-dashboard.streamlit.app`
- `flowwatch-intel.streamlit.app`

If the name is taken, Streamlit will suggest alternatives.

---

## 4) Post-deploy checklist

- [ ] `https://<api-url>/health` returns ok.
- [ ] API `/flows/protocol` returns rows (database restored).
- [ ] `https://<app-name>.streamlit.app` loads without the "Cannot reach API" error.
- [ ] Sidebar API URL can be overwritten at runtime for debugging.
- [ ] MCP demo still runs locally with the local DB (`04_mcp_server`).

---

## Troubleshooting

**UI shows "Cannot reach API" / `Read timed out`**
- First check whether the API is actually responding:
  ```bash
  curl -m 120 -w '\nHTTP %{http_code} total=%{time_total}s\n' \
    https://flowwatch-api-0a3f.onrender.com/health
  ```
- A cold start can take 30–60s. A hang with **no response headers for 2–3 minutes** is not a normal cold start: the Render service is stuck or sleeping. Go to the Render dashboard → `flowwatch-api` → **Manual Restart** (or **Deploy Latest Commit**), then check the service logs.
- Check `FLOWWATCH_API_URL` in Streamlit secrets. It must include `https://` and no trailing slash.
- The UI now retries up to 4 times with a 120s timeout and exponential backoff, so ordinary cold starts no longer break the page.
- `flowwatch-keepalive.timer` pings `/health` every 10 minutes to prevent the free service from sleeping. It only runs while this machine is logged in (see `Linger=no` caveat above). For a guaranteed-always-on API, upgrade the Render plan or use an external uptime monitor with a deploy hook.

**API 500 / `relation "flowwatch_daily_net_flows_usd" does not exist`**
- The hosted DB is empty or the restore failed. Re-run step 2 and check the loader's verification counts.

**Restore fails with `unrecognized configuration parameter "transaction_timeout"`**
- Use `scripts/load_remote_db.sh` (it filters that line), or upgrade the Render Postgres major version.

**Streamlit build fails on pandas/numpy**
- Set the app's Python version to 3.12 in Streamlit Cloud settings and redeploy.

**Free-tier cold starts**
- First load after idle is slow. Upgrade the Render service or use a small always-on instance for a live demo.

---

## Alternative: one host with Docker

If you later move to Railway/Fly/a VPS, the same split applies: run `03_api` with `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, point `DATABASE_URL` at the managed Postgres, and run Streamlit with:

```bash
streamlit run app.py --server.address 0.0.0.0 --server.port $PORT --server.headless true
```

Set `FLOWWATCH_API_URL` to the public API URL. No code changes are required.
