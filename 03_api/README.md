# FlowWatch FastAPI (deterministic analytics)

Small DB-backed API for FlowWatch analytics. **No LLM math**: endpoints execute deterministic SQL over Envio/derived Postgres tables and views.

## Setup

```bash
cd /home/tobey/flowwatch/03_api
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env  # adjust if needed
```

Default DB target is the local Envio Postgres (`envio-dev` on `localhost:5434`).

## Run

```bash
cd /home/tobey/flowwatch
PYTHONPATH=03_api DATABASE_URL=postgresql://postgres:testing@localhost:5434/envio-dev \
  03_api/.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open docs: `http://localhost:8000/docs`

## Endpoints

- `GET /health`
- `GET /flows/protocol` — daily inflow/outflow/net USD by protocol/pool/token
  - filters: `protocol`, `start_date`, `end_date`, `entity_address`, `limit`
- `GET /flows/top-outflows` — largest outflows in last N available data days
  - filters: `days`, `protocol`, `limit`
- `GET /transactions/major` — top txs/events driving flows (evidence)
  - filters: `start_date`, `end_date`, `days`, `protocol`, `direction`, `entity_address`, `min_usd`, `limit`
- `GET /tvl/compare` — Ethena vs Uniswap V3 Ethereum TVL (DefiLlama), period + % change
  - filters: `start_date`, `end_date`, `days`
- `GET /alerts/unusual-movements` — simple rule-based anomaly detection
  - rule: `metric_value > mean(prev N days) + z*stddev(prev N days)`
  - filters: `protocol`, `metric`, `lookback_days`, `min_history_days`, `zscore_threshold`, `min_usd`, `limit`

## Response shape

Endpoints return structured JSON with:
- `data` (rows or summary+series)
- `meta` (filters/date range, `source_tables`, `calculation_notes`)

## Notes

- Uses manual analytics tables/views created by `envio_extraction/scripts/bootstrap_db.sh`.
- If DB was reset (`envio dev --restart`), run the bootstrap in `envio_extraction` before querying.
- TVL change is DefiLlama-sourced and is **not** the same as net capital flow.
