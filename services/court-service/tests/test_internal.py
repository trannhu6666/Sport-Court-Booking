from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.database import get_db
from app.models import Court, SportCategory, TimeSlot, Venue
from app.routers import internal
from app.schemas import SlotHoldRequest
from app.security import verify_internal_token


VN_TZ = timezone(timedelta(hours=7))


@pytest.fixture
def court_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        sport = SportCategory(id=1, name="Badminton", status="ACTIVE")
        venue = Venue(id=2, owner_id=8, name="Venue", status="ACTIVE", address="Address")
        court = Court(
            id=3, venue_id=2, sport_category_id=1, name="Court",
            price_per_hour=Decimal("100.00"), status="ACTIVE",
        )
        db.add_all([sport, venue, court])
        db.commit()
        yield db
    Base.metadata.drop_all(engine)
    engine.dispose()


def add_slot(db, slot_id, start, end):
    slot = TimeSlot(
        id=slot_id, court_id=3, slot_date=start.date(), start_time=start.time(),
        end_time=end.time(), status="AVAILABLE", version=1,
    )
    db.add(slot)
    db.commit()
    return slot


def test_hold_duration_is_fixed_at_ten_minutes():
    assert SlotHoldRequest().hold_minutes == 10
    assert SlotHoldRequest(hold_minutes=10).hold_minutes == 10

    for hold_minutes in (1, 9, 11, 60):
        with pytest.raises(ValidationError):
            SlotHoldRequest(hold_minutes=hold_minutes)


@pytest.mark.parametrize("hold_minutes", (9, 11))
def test_hold_endpoint_rejects_non_ten_minute_requests(hold_minutes):
    app = FastAPI()
    app.include_router(internal.router)
    app.dependency_overrides[verify_internal_token] = lambda: None
    app.dependency_overrides[get_db] = lambda: None

    response = TestClient(app).post(
        "/internal/api/v1/slots/5/hold",
        json={"hold_minutes": hold_minutes},
    )

    assert response.status_code == 422


def test_internal_owner_lookup_returns_owner_id_only_to_internal_caller(court_db):
    app = FastAPI()
    app.include_router(internal.router)
    app.dependency_overrides[verify_internal_token] = lambda: None
    app.dependency_overrides[get_db] = lambda: court_db

    response = TestClient(app).get("/internal/api/v1/venues/2/owner")

    assert response.status_code == 200
    assert response.json() == {"venue_id": 2, "owner_id": 8}


def test_hold_returns_explicit_vietnam_timezone_and_prevents_second_hold(court_db, monkeypatch):
    now = datetime(2026, 11, 28, 10, 0)
    slot = add_slot(court_db, 5, now + timedelta(hours=1), now + timedelta(hours=2))
    monkeypatch.setattr(internal, "now_vn", lambda: now)

    result = internal.internal_hold_slot(5, SlotHoldRequest(hold_minutes=10), court_db)

    assert result.status == "HOLD"
    assert result.hold_expires_at == now.replace(tzinfo=VN_TZ) + timedelta(minutes=10)
    assert court_db.get(TimeSlot, slot.id).status == "HOLD"
    with pytest.raises(HTTPException) as error:
        internal.internal_hold_slot(5, SlotHoldRequest(hold_minutes=10), court_db)
    assert error.value.status_code == 409


def test_hold_rejects_slot_that_has_already_started(court_db, monkeypatch):
    now = datetime(2026, 11, 28, 10, 0)
    slot = add_slot(court_db, 6, now - timedelta(minutes=1), now + timedelta(minutes=59))
    monkeypatch.setattr(internal, "now_vn", lambda: now)

    with pytest.raises(HTTPException) as error:
        internal.internal_hold_slot(6, SlotHoldRequest(hold_minutes=10), court_db)

    assert error.value.status_code == 409
    assert court_db.get(TimeSlot, slot.id).status == "AVAILABLE"


def test_confirmed_slot_can_be_released_for_booking_cancellation(court_db, monkeypatch):
    now = datetime(2026, 11, 28, 10, 0)
    add_slot(court_db, 7, now + timedelta(hours=1), now + timedelta(hours=2))
    monkeypatch.setattr(internal, "now_vn", lambda: now)

    internal.internal_hold_slot(7, SlotHoldRequest(hold_minutes=10), court_db)
    confirmed = internal.internal_confirm_slot(7, court_db)
    released = internal.internal_release_slot(7, court_db)

    assert confirmed.status == "CONFIRMED"
    assert released.status == "AVAILABLE"
