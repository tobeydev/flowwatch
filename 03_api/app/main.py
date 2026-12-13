from fastapi import FastAPI

from app.routers.flows import router as flows_router
from app.routers.transactions import router as transactions_router
from app.routers.tvl import router as tvl_router
from app.routers.alerts import router as alerts_router

app = FastAPI(
    title="FlowWatch API",
    version="0.1.0",
    description="Deterministic FlowWatch analytics API backed by Postgres (Envio + derived tables/views).",
)

app.include_router(flows_router)
app.include_router(transactions_router)
app.include_router(tvl_router)
app.include_router(alerts_router)


@app.get("/health")
def health():
    return {"status": "ok"}
