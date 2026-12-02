"""ASGI entry point for the Booking service."""

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import process_abandoned_checkouts, process_overdue_notifications, router
from app.database import SessionLocal
from app.metrics import setup_metrics

logger = logging.getLogger(__name__)
OVERDUE_POLL_SECONDS = 60
CHECKOUT_POLL_SECONDS = 10


def overdue_notification_worker(stop_event: threading.Event) -> None:
    while not stop_event.is_set():
        try:
            with SessionLocal() as db:
                process_overdue_notifications(db)
                process_abandoned_checkouts(db)
        except Exception:
            logger.exception("Owner overdue-notification scan failed")
        stop_event.wait(CHECKOUT_POLL_SECONDS)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    stop_event = threading.Event()
    worker = threading.Thread(
        target=overdue_notification_worker,
        args=(stop_event,),
        name="booking-background-worker",
        daemon=True,
    )
    worker.start()
    try:
        yield
    finally:
        stop_event.set()
        worker.join(timeout=5)


app = FastAPI(title="Booking Service", version="0.1.0", lifespan=lifespan)
app.include_router(router)
setup_metrics(app)
