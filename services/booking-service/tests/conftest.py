from datetime import date, datetime, time, timedelta
from decimal import Decimal
from copy import deepcopy
from uuid import uuid4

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
        self.confirmed_cancellations = []
        self.confirm_fails = False
        self.sessions = {}
        self.idempotency_responses = {}
        self.idempotency_payloads = {}

    def _snapshot(self, session_id):
        return self.sessions[session_id]

    def create_session(self, customer_id, slot_ids, idempotency_key, enforce_customer_limits=True):
        replay = self.idempotency_responses.get(("create", idempotency_key))
        if replay is not None:
            return deepcopy(replay)
        self.holds += 1
        self.held_slots.extend(slot_ids)
        now = datetime.utcnow()
        session_id = str(uuid4())
        day = date.today() + timedelta(days=1)
        slots = []
        for index, slot_id in enumerate(sorted(slot_ids)):
            start = time(13 + index, 0)
            end = time(14 + index, 0)
            slots.append({"slot_id": slot_id, "court_id": 4, "venue_id": 3,
                          "slot_date": day, "start_time": datetime.combine(day, start),
                          "end_time": datetime.combine(day, end), "price_per_hour": Decimal("25.00"),
                          "total_amount": Decimal("25.00"), "status": "HELD"})
        self.sessions[session_id] = {"hold_session_id": session_id, "customer_id": customer_id,
            "status": "ACTIVE", "created_at": now, "expires_at": now + timedelta(minutes=10),
            "slots": slots, "held_slot_ids": sorted(slot_ids), "active_slot_ids": sorted(slot_ids),
            "total_amount": Decimal("25.00") * len(slot_ids)}
        response = deepcopy(self._snapshot(session_id))
        self.idempotency_responses[("create", idempotency_key)] = response
        return deepcopy(response)

    def get_session(self, session_id, customer_id):
        session = self._snapshot(session_id)
        assert session["customer_id"] == customer_id
        return deepcopy(session)

    def add_session_slots(self, session_id, customer_id, slot_ids, idempotency_key):
        replay = self.idempotency_responses.get(("add", idempotency_key))
        if replay is not None:
            if self.idempotency_payloads[("add", idempotency_key)] != sorted(slot_ids):
                from fastapi import HTTPException
                raise HTTPException(409, "Idempotency-Key payload conflict")
            return deepcopy(replay)
        session = self._snapshot(session_id)
        self.holds += 1
        self.held_slots.extend(slot_ids)
        day = session["slots"][0]["slot_date"]
        index = len(session["slots"])
        for slot_id in sorted(slot_ids):
            start = time(13 + index, 0)
            end = time(14 + index, 0)
            session["slots"].append({"slot_id": slot_id, "court_id": 4, "venue_id": 3,
                "slot_date": day, "start_time": datetime.combine(day, start),
                "end_time": datetime.combine(day, end), "price_per_hour": Decimal("25.00"),
                "total_amount": Decimal("25.00"), "status": "HELD"})
            index += 1
        session["held_slot_ids"] = sorted(item["slot_id"] for item in session["slots"] if item["status"] == "HELD")
        session["active_slot_ids"] = session["held_slot_ids"]
        session["total_amount"] = Decimal("25.00") * len(session["held_slot_ids"])
        response = deepcopy(session)
        self.idempotency_responses[("add", idempotency_key)] = response
        self.idempotency_payloads[("add", idempotency_key)] = sorted(slot_ids)
        return deepcopy(response)

    def release_session_slot(self, session_id, slot_id, customer_id, idempotency_key):
        replay = self.idempotency_responses.get(("release_slot", idempotency_key))
        if replay is not None:
            return deepcopy(replay)
        session = self._snapshot(session_id)
        self.releases.append(slot_id)
        next(item for item in session["slots"] if item["slot_id"] == slot_id)["status"] = "RELEASED"
        session["held_slot_ids"] = sorted(item["slot_id"] for item in session["slots"] if item["status"] == "HELD")
        session["active_slot_ids"] = session["held_slot_ids"]
        session["total_amount"] = Decimal("25.00") * len(session["held_slot_ids"])
        if not session["held_slot_ids"]:
            session["status"] = "RELEASED"
        response = deepcopy(session)
        self.idempotency_responses[("release_slot", idempotency_key)] = response
        return deepcopy(response)

    def release_session(self, session_id, customer_id, idempotency_key):
        replay = self.idempotency_responses.get(("release", idempotency_key))
        if replay is not None:
            return deepcopy(replay)
        session = self._snapshot(session_id)
        for item in session["slots"]:
            if item["status"] == "HELD":
                item["status"] = "RELEASED"
                self.releases.append(item["slot_id"])
        session["held_slot_ids"] = []
        session["active_slot_ids"] = []
        session["total_amount"] = Decimal("0.00")
        session["status"] = "RELEASED"
        response = deepcopy(session)
        self.idempotency_responses[("release", idempotency_key)] = response
        return deepcopy(response)

    def cancel_confirmed_session(self, session_id, customer_id, idempotency_key):
        replay = self.idempotency_responses.get(("cancel_confirmed", idempotency_key))
        if replay is not None:
            return deepcopy(replay)
        session = self._snapshot(session_id)
        if session["customer_id"] != customer_id or session["status"] != "CONFIRMED":
            from fastapi import HTTPException
            raise HTTPException(409, "session is not cancellable")
        self.confirmed_cancellations.append((session_id, customer_id, idempotency_key))
        for item in session["slots"]:
            if item["status"] == "CONFIRMED":
                item["status"] = "RELEASED"
                self.releases.append(item["slot_id"])
        session["status"] = "RELEASED"
        session["held_slot_ids"] = []
        session["active_slot_ids"] = []
        session["total_amount"] = Decimal("0.00")
        response = deepcopy(session)
        self.idempotency_responses[("cancel_confirmed", idempotency_key)] = response
        return deepcopy(response)

    def claim_session(self, session_id, customer_id, slot_ids, idempotency_key):
        replay = self.idempotency_responses.get(("claim", idempotency_key))
        if replay is not None:
            return deepcopy(replay)
        session = self._snapshot(session_id)
        if session["held_slot_ids"] != sorted(slot_ids):
            from fastapi import HTTPException
            raise HTTPException(409, "mismatched slots")
        session["status"] = "CHECKOUT"
        response = deepcopy(session)
        self.idempotency_responses[("claim", idempotency_key)] = response
        return deepcopy(response)

    def confirm_session(self, session_id, customer_id, slot_ids, idempotency_key):
        replay = self.idempotency_responses.get(("confirm", idempotency_key))
        if replay is not None:
            return deepcopy(replay)
        self.confirmations.extend(slot_ids)
        if self.confirm_fails:
            from fastapi import HTTPException
            raise HTTPException(503, "Court unavailable")
        session = self._snapshot(session_id)
        for item in session["slots"]:
            if item["slot_id"] in slot_ids:
                item["status"] = "CONFIRMED"
        session["status"] = "CONFIRMED"
        session["held_slot_ids"] = []
        session["active_slot_ids"] = sorted(slot_ids)
        response = deepcopy(session)
        self.idempotency_responses[("confirm", idempotency_key)] = response
        return deepcopy(response)

    def hold(self, slot_id):
        self.holds += 1
        self.held_slots.append(slot_id)
        now = datetime.utcnow()
        return {"venue_id": 3, "court_id": 4, "slot_id": slot_id, "court_name": "Court 4",
                "start_time": now + timedelta(hours=2), "end_time": now + timedelta(hours=3),
                "total_amount": Decimal("25.00"), "hold_expires_at": now + timedelta(minutes=15)}

    def release(self, slot_id, idempotency_key=None):
        self.releases.append(slot_id)

    def confirm(self, slot_id, idempotency_key=None):
        self.confirmations.append(slot_id)
        if self.confirm_fails:
            from fastapi import HTTPException
            raise HTTPException(503, "Court unavailable")
        return True


class FakeOwnership:
    def owns(self, owner_id, venue_id):
        return owner_id == 8 and venue_id == 3

    def owner_for_venue(self, venue_id):
        return 8 if venue_id == 3 else 9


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
    monkeypatch.setattr("main.SessionLocal", factory)
    fake_court = FakeCourt()
    monkeypatch.setattr("app.api.court_gateway", fake_court)
    monkeypatch.setattr("app.api.ownership_gateway", FakeOwnership())
    with TestClient(app) as test_client:
        yield test_client, fake_court, factory
    app.dependency_overrides.clear()
