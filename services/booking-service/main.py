"""ASGI entry point for the Booking service."""

from fastapi import FastAPI

from app.api import router

app = FastAPI(title="Booking Service", version="0.1.0")
app.include_router(router)
