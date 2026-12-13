# FlowWatch UI (Streamlit)

Minimal dashboard for the FlowWatch API.

## Run

```bash
cd /home/tobey/flowwatch/05_ui
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
FLOWWATCH_API_URL=http://localhost:8000 .venv/bin/streamlit run app.py
```

Prerequisites:
- FastAPI running (`03_api`) on `localhost:8000`
- Postgres/Envio DB populated and manual analytics bootstrapped (`envio_extraction/scripts/bootstrap_db.sh` after reset)
