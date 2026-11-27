from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api import court_gateway, ownership_gateway
from app.database import Base, get_db
from main import app
from app.security import Principal, current_principal, require_internal


class FakeCourt:
    def __init__(self):
        self.holds = 0
        self.held_slots = []
        self.releases = []
        self.confirmations = []
        self.confirm_fails = False

    def hold(self, slot_id):
        self.holds += 1
        self.held_slots.append(slot_id)
        now = datetime.utcnow()
        return {"venue_id": 3, "court_id": 4, "slot_id": slot_id, "court_name": "Court 4",
                "start_time": now + timedelta(hours=2), "end_time": now + timedelta(hours=3),
                "total_amount": Decimal("25.00"), "hold_expires_at": now + timedelta(minutes=15)}

    def release(self, slot_id):
        self.releases.append(slot_id)

    def confirm(self, slot_id):
        self.confirmations.append(slot_id)
        if self.confirm_fails:
            from fastapi import HTTPException
            raise HTTPException(503, "Court unavailable")
        return True


class FakeOwnership:
    def owns(self, owner_id, venue_id):
        return owner_id == 8 and venue_id == 3


@pytest.fixture
def context():
    return {"principal": Principal(7, "CUSTOMER")}


@pytest.fixture
def db_engine(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'booking-tests.sqlite3'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def client(db_engine, context, monkeypatch):
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    def override_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_principal] = lambda: context["principal"]
    app.dependency_overrides[require_internal] = lambda: None
    fake_court = FakeCourt()
    monkeypatch.setattr("app.api.court_gateway", fake_court)
    monkeypatch.setattr("app.api.ownership_gateway", FakeOwnership())
    with TestClient(app) as test_client:
        yield test_client, fake_court, factory
    app.dependency_overrides.clear()
