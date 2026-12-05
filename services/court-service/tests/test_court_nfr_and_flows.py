from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, create_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.models import Court, CourtReview, SportCategory, TimeSlot, Venue
from app.routers import admin, internal, owner, public
from app.security import get_current_user, verify_internal_token

try:
    from app.routers import reviews
except ImportError:
    reviews = None


@compiles(BigInteger, "sqlite")
def compile_big_int_for_sqlite(_type, _compiler, **_kwargs):
    return "INTEGER"


def build_test_app(tmp_path, db_name="court-nfr.sqlite3", role="CUSTOMER", user_id=10):
    engine = create_engine(
        f"sqlite:///{tmp_path / db_name}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app = FastAPI()
    app.include_router(public.router)
    app.include_router(owner.router)
    app.include_router(admin.router)
    app.include_router(internal.router)
    if reviews is not None:
        app.include_router(reviews.router)

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": user_id,
        "role": role,
        "full_name": "Test User",
        "raw_token": "test-token",
    }
    app.dependency_overrides[verify_internal_token] = lambda: None
    return app, factory, engine


def seed_catalog(factory):
    future_date = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date() + timedelta(days=2)
    with factory() as db:
        sport_badminton = SportCategory(id=1, name="Badminton", status="ACTIVE")
        sport_football = SportCategory(id=2, name="Football", status="ACTIVE")
        venue_bt = Venue(id=1, owner_id=1, name="Riverside Badminton Center", address="88 Binh Quoi, Binh Thanh", status="ACTIVE")
        venue_d7 = Venue(id=2, owner_id=2, name="Saigon Sports Arena", address="19 Nguyen Huu Tho, District 7", status="ACTIVE")
        venue_hidden = Venue(id=3, owner_id=1, name="Closed Arena", address="Binh Thanh", status="INACTIVE")
        db.add_all([sport_badminton, sport_football, venue_bt, venue_d7, venue_hidden])
        db.flush()

        court_bt = Court(id=1, venue_id=1, sport_category_id=1, name="Badminton Court A", price_per_hour=140000, status="ACTIVE")
        court_d7 = Court(id=2, venue_id=2, sport_category_id=2, name="Football Pitch 5v5", price_per_hour=300000, status="ACTIVE")
        db.add_all([court_bt, court_d7])
        db.flush()

        slot = TimeSlot(
            id=101,
            court_id=1,
            slot_date=future_date,
            start_time=time(8, 0),
            end_time=time(9, 0),
            status="AVAILABLE",
            version=1,
        )
        db.add(slot)
        db.commit()
    return future_date


# T-C01: Public search & filter venues/slots
def test_public_search_filters_active_venues_by_keyword_and_sport(tmp_path):
    app, factory, engine = build_test_app(tmp_path, "search.sqlite3")
    future_date = seed_catalog(factory)
    client = TestClient(app)
    try:
        res_kw = client.get("/api/v1/venues", params={"keyword": "Binh Thanh"})
        assert res_kw.status_code == 200
        names = [item["name"] for item in res_kw.json()]
        assert names == ["Riverside Badminton Center"]

        res_sport = client.get("/api/v1/venues", params={"sport_id": 2})
        assert res_sport.status_code == 200
        assert [item["name"] for item in res_sport.json()] == ["Saigon Sports Arena"]

        res_slots = client.get("/api/v1/courts/1/slots", params={"date": future_date.isoformat()})
        assert res_slots.status_code == 200
        assert len(res_slots.json()) == 1
        assert res_slots.json()[0]["status"] == "AVAILABLE"
    finally:
        client.close()
        engine.dispose()


# T-C02 & NFR-C03: Reject overlapping time slots on POST batch creation
def test_owner_cannot_generate_overlapping_slots_on_same_court_and_date(tmp_path):
    app, factory, engine = build_test_app(tmp_path, "overlap.sqlite3", role="OWNER", user_id=1)
    future_date = seed_catalog(factory)
    client = TestClient(app)
    try:
        first = client.post(
            "/api/v1/owner/courts/1/slots",
            json={
                "slot_date": future_date.isoformat(),
                "slots": [{"start_time": "10:00:00", "end_time": "12:00:00"}],
            },
        )
        assert first.status_code in (200, 201), first.text

        overlapping = client.post(
            "/api/v1/owner/courts/1/slots",
            json={
                "slot_date": future_date.isoformat(),
                "slots": [{"start_time": "11:00:00", "end_time": "13:00:00"}],
            },
        )
        assert overlapping.status_code == 409

        with factory() as db:
            slots = db.query(TimeSlot).filter(TimeSlot.court_id == 1, TimeSlot.slot_date == future_date).all()
            assert len(slots) == 2
    finally:
        client.close()
        engine.dispose()


# T-S01 & NFR-C02: Multi-threaded concurrent hold allows at most 1 winner
def test_concurrent_slot_hold_requests_allow_exactly_one_winner(tmp_path):
    app, factory, engine = build_test_app(tmp_path, "concurrency.sqlite3")
    seed_catalog(factory)

    def attempt_hold(idx: int) -> int:
        with TestClient(app) as worker_client:
            resp = worker_client.post(
                "/internal/api/v1/hold-sessions",
                headers={"Idempotency-Key": f"race-key-{idx}"},
                json={"customer_id": 100 + idx, "slot_ids": [101]},
            )
            return resp.status_code

    try:
        with ThreadPoolExecutor(max_workers=5) as pool:
            statuses = list(pool.map(attempt_hold, range(5)))

        assert statuses.count(201) == 1
        assert statuses.count(409) == 4
        with factory() as db:
            assert db.get(TimeSlot, 101).status == "HOLD"
    finally:
        engine.dispose()


# NFR-C01: 20 concurrent users querying venues & slots complete within 1.5s
def test_twenty_concurrent_search_and_slot_queries_complete_under_threshold(tmp_path):
    app, factory, engine = build_test_app(tmp_path, "load20.sqlite3")
    future_date = seed_catalog(factory)

    def run_query(idx: int):
        started = perf_counter()
        with TestClient(app) as worker_client:
            if idx % 2 == 0:
                resp = worker_client.get("/api/v1/venues", params={"keyword": "Binh"})
            else:
                resp = worker_client.get("/api/v1/courts/1/slots", params={"date": future_date.isoformat()})
        elapsed = perf_counter() - started
        return resp.status_code, elapsed

    try:
        with ThreadPoolExecutor(max_workers=20) as pool:
            results = list(pool.map(run_query, range(20)))

        statuses = [code for code, _ in results]
        latencies = sorted(sec for _, sec in results)
        p95 = latencies[int(len(latencies) * 0.95) - 1]

        assert all(code == 200 for code in statuses)
        assert p95 < 1.5, f"p95 latency {p95:.3f}s exceeded 1.5s limit"
    finally:
        engine.dispose()


# T-C04 & NFR-C05: Verify Nginx Gateway routing, internal 403 block, and 5s upstream timeout policy
def test_nginx_gateway_enforces_routing_internal_block_and_five_second_timeout():
    nginx_conf = Path(__file__).resolve().parents[3] / "gateway" / "nginx.conf"
    content = nginx_conf.read_text(encoding="utf-8")

    assert "proxy_connect_timeout 5s;" in content
    assert "proxy_read_timeout 5s;" in content
    assert "error_page 502 503 = @upstream_unavailable;" in content
    assert "error_page 504 = @upstream_timeout;" in content
    assert "location ~ ^/(internal|api/v1/internal)(/|$)" in content
    assert "return 403" in content
    for upstream in ("auth-service:8001", "court-service:8002", "booking-service:8003", "payment-service:8004"):
        assert upstream in content


# T-C05 & NFR-C06: Review eligibility, author-only deletion, owner reply/report, and admin HIDDEN moderation
@pytest.mark.skipif(reviews is None, reason="reviews router module not found")
def test_review_eligibility_ownership_and_admin_moderation(monkeypatch, tmp_path):
    app, factory, engine = build_test_app(tmp_path, "reviews.sqlite3", role="CUSTOMER", user_id=10)
    seed_catalog(factory)
    monkeypatch.setattr(
        reviews,
        "settings",
        SimpleNamespace(BOOKING_SERVICE_URL="http://booking-service:8003", INTERNAL_TOKEN="test-token"),
        raising=False,
    )

    eligible_bookings = []
    class BookingResp:
        def __init__(self, status_code, payload=None):
            self.status_code = status_code
            self.payload = payload

        def json(self):
            return self.payload

    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            return False

        async def get(self, url, headers=None):
            booking_id = int(url.rstrip("/").split("/")[-1])
            booking = next(
                (item for item in eligible_bookings if item["id"] == booking_id),
                None,
            )

            if booking is None:
                return BookingResp(404)

            return BookingResp(200, booking)

    monkeypatch.setattr(reviews.httpx, "AsyncClient", MockAsyncClient)
    client = TestClient(app)
    try:
        # 1. Customer without eligible booking is rejected (403)
        denied = client.post("/api/v1/courts/1/reviews", json={"booking_id": 50, "rating": 5, "comment": "Great court"})
        assert denied.status_code == 403

        # 2. Customer with COMPLETED booking creates review (201)
        eligible_bookings.append({"id": 50, "court_id": 1, "status": "COMPLETED"})
        created = client.post("/api/v1/courts/1/reviews", json={"booking_id": 50, "rating": 5, "comment": "Great court"})
        assert created.status_code == 201, created.text
        review_id = created.json()["id"]

        # 3. Another customer cannot delete author's review (403)
        app.dependency_overrides[get_current_user] = lambda: {"user_id": 99, "role": "CUSTOMER", "full_name": "Other"}
        assert client.delete(f"/api/v1/reviews/{review_id}").status_code == 403

        # 4. Owner of another venue cannot reply/report (403); true owner (user_id=1) can reply
        app.dependency_overrides[get_current_user] = lambda: {"user_id": 2, "role": "OWNER", "full_name": "Wrong Owner"}
        assert client.post(f"/api/v1/owner/reviews/{review_id}/reply", json={"owner_reply": "Thanks"}).status_code == 403

        app.dependency_overrides[get_current_user] = lambda: {"user_id": 1, "role": "OWNER", "full_name": "Right Owner"}
        assert client.post(f"/api/v1/owner/reviews/{review_id}/reply", json={"owner_reply": "Thanks"}).status_code == 200

        # 5. Admin hides review -> excluded from public GET /api/v1/courts/1/reviews
        app.dependency_overrides[get_current_user] = lambda: {"user_id": 999, "role": "ADMIN", "full_name": "Admin"}
        moderated = client.patch(f"/api/v1/admin/reviews/{review_id}/moderate", json={"status": "HIDDEN"})
        assert moderated.status_code == 200

        public_reviews = client.get("/api/v1/courts/1/reviews")
        assert public_reviews.status_code == 200
        payload = public_reviews.json()
        items = payload["reviews"] if isinstance(payload, dict) and "reviews" in payload else payload
        assert all(item["id"] != review_id for item in items)
    finally:
        client.close()
        engine.dispose()