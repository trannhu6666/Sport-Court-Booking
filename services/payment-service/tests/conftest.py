from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.security import Principal, current_principal, require_internal
from main import app


class FakeBooking:
    def __init__(self):
        self.context = {"booking_id": 91, "customer_id": 7, "total_amount": Decimal("25.00"), "status": "PENDING_PAYMENT"}

    def payment_context(self, booking_id):
        return {**self.context, "booking_id": booking_id}


@pytest.fixture
def identity():
    return {"principal": Principal(7, "CUSTOMER")}


@pytest.fixture
def db_engine(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'payment-tests.sqlite3'}", connect_args={"check_same_thread": False, "timeout": 10})
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def client(db_engine, identity, monkeypatch):
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    def override_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()
    fake_booking = FakeBooking()
    monkeypatch.setattr("app.api.booking_gateway", fake_booking)
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_principal] = lambda: identity["principal"]
    app.dependency_overrides[require_internal] = lambda: None
    with TestClient(app) as test_client:
        yield test_client, fake_booking, factory, identity
    app.dependency_overrides.clear()
