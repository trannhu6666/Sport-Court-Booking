import os
import asyncio
import threading
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.config import settings
from app.database import Base, engine
from app.models import HoldOperation, HoldSession, HoldSessionSlot
from app.metrics import setup_metrics
from app.hold_sessions import expiry_worker_loop
from app.routers import admin, internal, owner, public, reviews

Base.metadata.create_all(bind=engine)
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

@asynccontextmanager
async def lifespan(app: FastAPI):
    stop_event = threading.Event()
    worker = threading.Thread(
        target=expiry_worker_loop,
        args=(stop_event,),
        name="court-hold-expiry",
        daemon=True,
    )
    worker.start()
    try:
        yield
    finally:
        stop_event.set()
        await asyncio.to_thread(worker.join, 5)


app = FastAPI(
    title="Court Service",
    version="1.0.0",
    description="Sports Court, Schedule, Availability, and Review Microservice",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")

app.include_router(public.router)
app.include_router(reviews.router)
app.include_router(owner.router)
app.include_router(admin.router)
app.include_router(internal.router)


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok", "service": "court-service"}


setup_metrics(app)
