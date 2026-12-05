"""ASGI entry point for the Booking service."""

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import process_abandoned_checkouts, process_overdue_notifications, router
from app.database import SessionLocal
from app.metrics import setup_metrics

logger = logging.getLogger(__name__)
CHECKOUT_POLL_SECONDS = 10
OVERDUE_POLL_SECONDS = 60


def _run_periodic_job(stop_event: threading.Event, interval: int, job, job_name: str) -> None:
    while not stop_event.is_set():
        try:
            with SessionLocal() as db:
                job(db)
        except Exception:
            logger.exception("%s failed", job_name)
        stop_event.wait(interval)


def checkout_cleanup_worker(stop_event: threading.Event) -> None:
    _run_periodic_job(stop_event, CHECKOUT_POLL_SECONDS, process_abandoned_checkouts, "Checkout cleanup")


def overdue_notification_worker(stop_event: threading.Event) -> None:
    _run_periodic_job(stop_event, OVERDUE_POLL_SECONDS, process_overdue_notifications, "Owner overdue-notification scan")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    stop_event = threading.Event()
    workers = [
        threading.Thread(target=checkout_cleanup_worker, args=(stop_event,), name="checkout-cleanup-worker", daemon=True),
        threading.Thread(target=overdue_notification_worker, args=(stop_event,), name="overdue-notification-worker", daemon=True),
    ]
    for worker in workers:
        worker.start()
    try:
        yield
    finally:
        stop_event.set()
        for worker in workers:
            worker.join(timeout=5)


app = FastAPI(title="Booking Service", version="0.1.0", lifespan=lifespan)
app.include_router(router)
setup_metrics(app)
