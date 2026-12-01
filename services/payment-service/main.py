"""ASGI entry point for the Payment service."""

from fastapi import FastAPI

from app.api import router
from app.metrics import setup_metrics

app = FastAPI(title="Payment Service", version="0.1.0")
app.include_router(router)
setup_metrics(app)
