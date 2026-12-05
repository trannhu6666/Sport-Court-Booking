from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, Integer, create_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import Court, CourtMedia, HoldSession, HoldSessionSlot, SportCategory, TimeSlot, Venue
from app.routers import admin, owner, public
from app.security import get_current_user


@compiles(BigInteger, "sqlite")
def compile_big_int_for_sqlite(_type, _compiler, **_kwargs):
    return "INTEGER"


def make_client(monkeypatch, tmp_path, role="ADMIN"):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'admin-court.sqlite3'}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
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
    app.include_router(admin.router)
    app.include_router(owner.router)
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: {"user_id": 1, "role": role}
    monkeypatch.setattr(admin, "settings", SimpleNamespace(AUTH_SERVICE_URL="http://auth-service:8001", INTERNAL_TOKEN="test-token"))
    with factory() as db:
        db.add(SportCategory(name="Tennis", status="ACTIVE"))
        db.commit()
    return TestClient(app), factory, engine


def test_admin_can_create_and_edit_venue_and_court_after_auth_owner_verification(monkeypatch, tmp_path):
    calls = []

    class Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"user_id": 8, "role": "OWNER", "is_active": True}

    monkeypatch.setattr(admin.httpx, "get", lambda url, **kwargs: calls.append((url, kwargs)) or Response())
    client, factory, engine = make_client(monkeypatch, tmp_path)
    try:
        venue = client.post("/api/v1/admin/venues", json={"owner_id": 8, "name": "North Court", "address": "Central", "status": "ACTIVE"})
        assert venue.status_code == 201, venue.text
        venue_id = venue.json()["id"]
        assert venue.json()["owner_id"] == 8
        assert calls[0][0] == "http://auth-service:8001/internal/users/8/role"
        assert calls[0][1]["headers"] == {"X-Internal-Token": "test-token"}

        updated_venue = client.put(f"/api/v1/admin/venues/{venue_id}", json={"name": "North Courts", "address": "Updated address"})
        assert updated_venue.status_code == 200
        assert updated_venue.json()["name"] == "North Courts"

        court = client.post(f"/api/v1/admin/venues/{venue_id}/courts", json={
            "venue_id": venue_id, "sport_category_id": 1, "name": "Court A", "price_per_hour": "150000", "status": "ACTIVE"
        })
        assert court.status_code == 201, court.text
        updated_court = client.put(f"/api/v1/admin/courts/{court.json()['id']}", json={"name": "Court A1", "price_per_hour": "175000"})
        assert updated_court.status_code == 200
        assert updated_court.json()["name"] == "Court A1"
    finally:
        client.close()
        engine.dispose()


def test_admin_cannot_assign_missing_or_non_owner_identity(monkeypatch, tmp_path):
    class Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"user_id": 8, "role": "CUSTOMER", "is_active": True}

    monkeypatch.setattr(admin.httpx, "get", lambda *_args, **_kwargs: Response())
    client, _factory, engine = make_client(monkeypatch, tmp_path)
    try:
        response = client.post("/api/v1/admin/venues", json={"owner_id": 8, "name": "Invalid", "address": "Nowhere", "status": "ACTIVE"})
        assert response.status_code == 422
    finally:
        client.close()
        engine.dispose()


def test_owner_cannot_call_admin_create_venue(monkeypatch, tmp_path):
    client, _factory, engine = make_client(monkeypatch, tmp_path, role="OWNER")
    try:
        response = client.post("/api/v1/admin/venues", json={"owner_id": 8, "name": "No", "address": "Access", "status": "ACTIVE"})
        assert response.status_code == 403
    finally:
        client.close()
        engine.dispose()


def test_admin_can_create_edit_deactivate_and_reactivate_sport(monkeypatch, tmp_path):
    client, _factory, engine = make_client(monkeypatch, tmp_path)
    try:
        created = client.post("/api/v1/admin/sports", json={"name": "Badminton", "status": "ACTIVE"})
        assert created.status_code == 201, created.text
        sport_id = created.json()["id"]
        assert created.json()["status"] == "ACTIVE"

        duplicate = client.post("/api/v1/admin/sports", json={"name": "badminton"})
        assert duplicate.status_code == 409

        deactivated = client.put(f"/api/v1/admin/sports/{sport_id}", json={"status": "INACTIVE"})
        assert deactivated.status_code == 200
        assert deactivated.json()["status"] == "INACTIVE"
        public_sports = client.get("/api/v1/sports")
        assert public_sports.status_code == 200
        assert all(item["id"] != sport_id for item in public_sports.json())

        reactivated = client.put(f"/api/v1/admin/sports/{sport_id}", json={"status": "ACTIVE"})
        assert reactivated.status_code == 200
        assert reactivated.json()["status"] == "ACTIVE"
        assert any(item["id"] == sport_id for item in client.get("/api/v1/sports").json())
    finally:
        client.close()
        engine.dispose()


def test_admin_can_deactivate_and_reactivate_venue_and_court_without_deleting_them(monkeypatch, tmp_path):
    client, factory, engine = make_client(monkeypatch, tmp_path)
    try:
        with factory() as db:
            venue = Venue(owner_id=8, name="Managed Venue", address="Local", status="ACTIVE")
            db.add(venue)
            db.flush()
            court = Court(venue_id=venue.id, sport_category_id=1, name="Managed Court", price_per_hour=150000, status="ACTIVE")
            db.add(court)
            db.commit()
            venue_id, court_id = venue.id, court.id

        deactivated_venue = client.patch(f"/api/v1/admin/venues/{venue_id}/status", json={"status": "INACTIVE"})
        assert deactivated_venue.status_code == 200
        assert deactivated_venue.json()["status"] == "INACTIVE"
        assert all(item["id"] != venue_id for item in client.get("/api/v1/venues").json())
        assert client.patch(f"/api/v1/admin/venues/{venue_id}/status", json={"status": "ACTIVE"}).json()["status"] == "ACTIVE"
        assert client.patch(f"/api/v1/admin/venues/{venue_id}/status", json={"status": "DELETED"}).status_code == 400

        deactivated_court = client.patch(f"/api/v1/admin/courts/{court_id}/status", json={"status": "MAINTENANCE"})
        assert deactivated_court.status_code == 200
        assert deactivated_court.json()["status"] == "MAINTENANCE"
        active_venue = client.get(f"/api/v1/venues/{venue_id}/courts")
        assert active_venue.status_code == 200
        assert all(item["id"] != court_id for item in active_venue.json()["courts"])
        assert client.patch(f"/api/v1/admin/courts/{court_id}/status", json={"status": "ACTIVE"}).json()["status"] == "ACTIVE"
        with factory() as db:
            assert db.get(Venue, venue_id) is not None
            assert db.get(Court, court_id) is not None
    finally:
        client.close()
        engine.dispose()


def test_status_routes_reject_wrong_roles_and_missing_resources(monkeypatch, tmp_path):
    owner_path = tmp_path / "owner"
    owner_path.mkdir()
    owner_client, _factory, owner_engine = make_client(monkeypatch, owner_path, role="OWNER")
    try:
        assert owner_client.patch("/api/v1/admin/venues/999/status", json={"status": "INACTIVE"}).status_code == 403
        assert owner_client.patch("/api/v1/admin/courts/999/status", json={"status": "MAINTENANCE"}).status_code == 403
        assert owner_client.put("/api/v1/owner/venues/999", json={"status": "INACTIVE"}).status_code == 404
    finally:
        owner_client.close()
        owner_engine.dispose()

    customer_path = tmp_path / "customer"
    customer_path.mkdir()
    customer_client, _factory, customer_engine = make_client(monkeypatch, customer_path, role="CUSTOMER")
    try:
        assert customer_client.put("/api/v1/owner/venues/999", json={"status": "INACTIVE"}).status_code == 403
    finally:
        customer_client.close()
        customer_engine.dispose()

    admin_path = tmp_path / "admin"
    admin_path.mkdir()
    admin_client, _factory, admin_engine = make_client(monkeypatch, admin_path)
    try:
        assert admin_client.patch("/api/v1/admin/venues/999/status", json={"status": "INACTIVE"}).status_code == 404
        assert admin_client.patch("/api/v1/admin/courts/999/status", json={"status": "MAINTENANCE"}).status_code == 404
    finally:
        admin_client.close()
        admin_engine.dispose()


def test_owner_cannot_create_sport(monkeypatch, tmp_path):
    client, _factory, engine = make_client(monkeypatch, tmp_path, role="OWNER")
    try:
        response = client.post("/api/v1/admin/sports", json={"name": "Badminton"})
        assert response.status_code == 403
    finally:
        client.close()
        engine.dispose()


def test_owner_can_deactivate_and_reactivate_only_owned_venue_and_court(monkeypatch, tmp_path):
    client, factory, engine = make_client(monkeypatch, tmp_path, role="OWNER")
    try:
        with factory() as db:
            own_venue = Venue(owner_id=1, name="Owner Venue", address="Local", status="ACTIVE")
            other_venue = Venue(owner_id=2, name="Other Venue", address="Elsewhere", status="ACTIVE")
            db.add_all([own_venue, other_venue])
            db.flush()
            own_court = Court(venue_id=own_venue.id, sport_category_id=1, name="Owner Court", price_per_hour=100000, status="ACTIVE")
            other_court = Court(venue_id=other_venue.id, sport_category_id=1, name="Other Court", price_per_hour=100000, status="ACTIVE")
            db.add_all([own_court, other_court])
            db.commit()
            own_venue_id, other_venue_id = own_venue.id, other_venue.id
            own_court_id, other_court_id = own_court.id, other_court.id

        deactivated_venue = client.put(f"/api/v1/owner/venues/{own_venue_id}", json={"status": "INACTIVE"})
        assert deactivated_venue.status_code == 200
        assert deactivated_venue.json()["status"] == "INACTIVE"
        assert all(item["id"] != own_venue_id for item in client.get("/api/v1/venues").json())
        reactivated_venue = client.put(f"/api/v1/owner/venues/{own_venue_id}", json={"status": "ACTIVE"})
        assert reactivated_venue.status_code == 200

        deactivated_court = client.put(f"/api/v1/owner/courts/{own_court_id}", json={"status": "MAINTENANCE"})
        assert deactivated_court.status_code == 200
        assert deactivated_court.json()["status"] == "MAINTENANCE"
        public_venue = client.get(f"/api/v1/venues/{own_venue_id}/courts")
        assert public_venue.status_code == 200
        assert all(item["id"] != own_court_id for item in public_venue.json()["courts"])
        reactivated_court = client.put(f"/api/v1/owner/courts/{own_court_id}", json={"status": "ACTIVE"})
        assert reactivated_court.status_code == 200

        assert client.put(f"/api/v1/owner/venues/{other_venue_id}", json={"status": "INACTIVE"}).status_code == 403
        assert client.put(f"/api/v1/owner/courts/{other_court_id}", json={"status": "MAINTENANCE"}).status_code == 403
        # Status changes preserve the records and historical references; these routes never delete rows.
        with factory() as db:
            assert db.get(Venue, own_venue_id) is not None
            assert db.get(Court, own_court_id) is not None
    finally:
        client.close()
        engine.dispose()


def test_owner_can_edit_only_an_available_slot_in_their_venue(monkeypatch, tmp_path):
    from datetime import datetime, time, timedelta
    from zoneinfo import ZoneInfo

    client, factory, engine = make_client(monkeypatch, tmp_path, role="OWNER")
    try:
        future_date = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date() + timedelta(days=1)
        with factory() as db:
            venue = Venue(owner_id=1, name="Owner Venue", address="Address", status="ACTIVE")
            db.add(venue)
            db.flush()
            court = Court(venue_id=venue.id, sport_category_id=1, name="Court A", price_per_hour=100000, status="ACTIVE")
            db.add(court)
            db.flush()
            available = TimeSlot(court_id=court.id, slot_date=future_date, start_time=time(8), end_time=time(9), status="AVAILABLE", version=1)
            held = TimeSlot(court_id=court.id, slot_date=future_date, start_time=time(10), end_time=time(11), status="HOLD", version=1)
            other_owner_venue = Venue(owner_id=2, name="Other Venue", address="Address", status="ACTIVE")
            db.add_all([available, held, other_owner_venue])
            db.flush()
            foreign_court = Court(venue_id=other_owner_venue.id, sport_category_id=1, name="Foreign Court", price_per_hour=100000, status="ACTIVE")
            db.add(foreign_court)
            db.flush()
            foreign_slot = TimeSlot(court_id=foreign_court.id, slot_date=future_date, start_time=time(8), end_time=time(9), status="AVAILABLE", version=1)
            db.add(foreign_slot)
            db.commit()
            available_id, held_id, foreign_id = available.id, held.id, foreign_slot.id

        updated = client.put(f"/api/v1/owner/slots/{available_id}", json={
            "slot_date": future_date.isoformat(), "start_time": "08:30:00", "end_time": "09:30:00"
        })
        assert updated.status_code == 200, updated.text
        assert updated.json()["start_time"].startswith("08:30")
        assert updated.json()["version"] == 2

        overlap_response = client.put(f"/api/v1/owner/slots/{available_id}", json={
            "slot_date": future_date.isoformat(), "start_time": "10:00:00", "end_time": "11:00:00"
        })
        assert overlap_response.status_code == 409

        held_response = client.put(f"/api/v1/owner/slots/{held_id}", json={
            "slot_date": future_date.isoformat(), "start_time": "11:00:00", "end_time": "12:00:00"
        })
        assert held_response.status_code == 409

        foreign_response = client.put(f"/api/v1/owner/slots/{foreign_id}", json={
            "slot_date": future_date.isoformat(), "start_time": "09:00:00", "end_time": "10:00:00"
        })
        assert foreign_response.status_code == 403
    finally:
        client.close()
        engine.dispose()


def test_owner_can_deactivate_and_reactivate_unheld_slot_without_deleting_history(monkeypatch, tmp_path):
    from datetime import datetime, time, timedelta, timezone
    from zoneinfo import ZoneInfo

    client, factory, engine = make_client(monkeypatch, tmp_path, role="OWNER")
    try:
        future_date = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date() + timedelta(days=1)
        with factory() as db:
            venue = Venue(owner_id=1, name="Owner Venue", address="Address", status="ACTIVE")
            db.add(venue)
            db.flush()
            court = Court(venue_id=venue.id, sport_category_id=1, name="Court A", price_per_hour=100000, status="ACTIVE")
            db.add(court)
            db.flush()
            slot = TimeSlot(court_id=court.id, slot_date=future_date, start_time=time(8), end_time=time(9), status="AVAILABLE", version=1)
            db.add(slot)
            db.flush()
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            session = HoldSession(id="released-history-session", customer_id=10, court_id=court.id, slot_date=future_date, status="RELEASED", created_at=now, expires_at=now, version=2)
            db.add(session)
            db.add(HoldSessionSlot(session_id=session.id, slot_id=slot.id, active_slot_id=None, state="RELEASED", court_id=court.id, venue_id=venue.id, slot_date=future_date, start_time=time(8), end_time=time(9), price_per_hour=100000, total_amount=100000, created_at=now, updated_at=now))
            db.commit()
            slot_id, court_id = slot.id, court.id

        deactivated = client.patch(f"/api/v1/owner/slots/{slot_id}/status", json={"status": "INACTIVE"})
        assert deactivated.status_code == 200, deactivated.text
        assert deactivated.json()["status"] == "INACTIVE"
        assert deactivated.json()["version"] == 2
        with factory() as db:
            history = db.get(HoldSessionSlot, ("released-history-session", slot_id))
            assert history is not None
            assert history.state == "RELEASED"
            assert history.active_slot_id is None
        listed = client.get(f"/api/v1/courts/{court_id}/slots", params={"date": future_date.isoformat()})
        assert listed.status_code == 200
        assert next(row for row in listed.json() if row["id"] == slot_id)["status"] == "INACTIVE"

        reactivated = client.patch(f"/api/v1/owner/slots/{slot_id}/status", json={"status": "AVAILABLE"})
        assert reactivated.status_code == 200, reactivated.text
        assert reactivated.json()["status"] == "AVAILABLE"
        assert reactivated.json()["version"] == 3
        with factory() as db:
            persisted = db.get(TimeSlot, slot_id)
            assert persisted is not None
            assert persisted.status == "AVAILABLE"
            assert persisted.version == 3
            history = db.get(HoldSessionSlot, ("released-history-session", slot_id))
            assert history is not None
            assert history.state == "RELEASED"
    finally:
        client.close()
        engine.dispose()


def test_slot_status_change_enforces_owner_role_and_refuses_held_slots(monkeypatch, tmp_path):
    from datetime import datetime, time, timedelta
    from zoneinfo import ZoneInfo

    client, factory, engine = make_client(monkeypatch, tmp_path, role="OWNER")
    try:
        future_date = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date() + timedelta(days=1)
        with factory() as db:
            venue = Venue(owner_id=1, name="Owner Venue", address="Address", status="ACTIVE")
            db.add(venue)
            db.flush()
            court = Court(venue_id=venue.id, sport_category_id=1, name="Court A", price_per_hour=100000, status="ACTIVE")
            db.add(court)
            db.flush()
            other_venue = Venue(owner_id=2, name="Other Venue", address="Address", status="ACTIVE")
            db.add(other_venue)
            db.flush()
            other_court = Court(venue_id=other_venue.id, sport_category_id=1, name="Other Court", price_per_hour=100000, status="ACTIVE")
            db.add(other_court)
            db.flush()
            held = TimeSlot(court_id=court.id, slot_date=future_date, start_time=time(8), end_time=time(9), status="HOLD", version=1)
            confirmed = TimeSlot(court_id=court.id, slot_date=future_date, start_time=time(9), end_time=time(10), status="CONFIRMED", version=1)
            foreign = TimeSlot(court_id=other_court.id, slot_date=future_date, start_time=time(8), end_time=time(9), status="AVAILABLE", version=1)
            db.add_all([held, confirmed, foreign])
            db.commit()
            held_id, confirmed_id, foreign_id = held.id, confirmed.id, foreign.id

        assert client.patch(f"/api/v1/owner/slots/{held_id}/status", json={"status": "INACTIVE"}).status_code == 409
        assert client.patch(f"/api/v1/owner/slots/{confirmed_id}/status", json={"status": "INACTIVE"}).status_code == 409
        assert client.patch(f"/api/v1/owner/slots/{foreign_id}/status", json={"status": "INACTIVE"}).status_code == 403
        with factory() as db:
            assert db.get(TimeSlot, confirmed_id).status == "CONFIRMED"
    finally:
        client.close()
        engine.dispose()


def test_admin_cannot_use_owner_slot_status_endpoint(monkeypatch, tmp_path):
    from datetime import datetime, time, timedelta
    from zoneinfo import ZoneInfo

    client, factory, engine = make_client(monkeypatch, tmp_path, role="ADMIN")
    try:
        future_date = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date() + timedelta(days=1)
        with factory() as db:
            venue = Venue(owner_id=1, name="Owner Venue", address="Address", status="ACTIVE")
            db.add(venue)
            db.flush()
            court = Court(venue_id=venue.id, sport_category_id=1, name="Court A", price_per_hour=100000, status="ACTIVE")
            db.add(court)
            db.flush()
            slot = TimeSlot(court_id=court.id, slot_date=future_date, start_time=time(8), end_time=time(9), status="AVAILABLE", version=1)
            db.add(slot)
            db.commit()
            slot_id = slot.id
        response = client.patch(f"/api/v1/owner/slots/{slot_id}/status", json={"status": "INACTIVE"})
        assert response.status_code == 403
    finally:
        client.close()
        engine.dispose()


def test_owner_cannot_generate_or_move_slots_to_a_past_date(monkeypatch, tmp_path):
    from datetime import datetime, time, timedelta
    from zoneinfo import ZoneInfo

    client, factory, engine = make_client(monkeypatch, tmp_path, role="OWNER")
    try:
        today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
        past_date = today - timedelta(days=1)
        with factory() as db:
            venue = Venue(owner_id=1, name="Owner Venue", address="Address", status="ACTIVE")
            db.add(venue)
            db.flush()
            court = Court(venue_id=venue.id, sport_category_id=1, name="Court A", price_per_hour=100000, status="ACTIVE")
            db.add(court)
            db.flush()
            slot = TimeSlot(court_id=court.id, slot_date=today, start_time=time(8), end_time=time(9), status="AVAILABLE", version=1)
            db.add(slot)
            db.commit()
            court_id, slot_id = court.id, slot.id

        created = client.post(f"/api/v1/owner/courts/{court_id}/slots", json={
            "slot_date": past_date.isoformat(), "slots": [{"start_time": "10:00:00", "end_time": "11:00:00"}]
        })
        moved = client.put(f"/api/v1/owner/slots/{slot_id}", json={
            "slot_date": past_date.isoformat(), "start_time": "10:00:00", "end_time": "11:00:00"
        })

        assert created.status_code == 400
        assert moved.status_code == 400
    finally:
        client.close()
        engine.dispose()


def test_owner_image_upload_persists_only_cloudinary_secure_url_and_replaces_primary(monkeypatch, tmp_path):
    from app.routers import owner

    client, factory, engine = make_client(monkeypatch, tmp_path, role="OWNER")
    monkeypatch.setattr(owner, "settings", SimpleNamespace(
        CLOUDINARY_CLOUD_NAME="test-cloud", CLOUDINARY_API_KEY="test-key",
        CLOUDINARY_API_SECRET="test-secret", MAX_UPLOAD_SIZE=1024,
    ))
    monkeypatch.setattr(owner.cloudinary, "config", lambda **_kwargs: None)
    uploads = []

    def upload(_stream, **kwargs):
        uploads.append(kwargs)
        return {"secure_url": f"https://res.cloudinary.com/test-cloud/image/upload/{len(uploads)}.png"}

    monkeypatch.setattr(owner.cloudinary.uploader, "upload", upload)
    try:
        with factory() as db:
            venue = Venue(owner_id=1, name="Owner Venue", address="Address", status="ACTIVE")
            db.add(venue)
            db.flush()
            court = Court(venue_id=venue.id, sport_category_id=1, name="Court A", price_per_hour=100000, status="ACTIVE")
            db.add(court)
            other_venue = Venue(owner_id=2, name="Other Owner Venue", address="Address", status="ACTIVE")
            db.add(other_venue)
            db.flush()
            other_court = Court(venue_id=other_venue.id, sport_category_id=1, name="Other Court", price_per_hour=100000, status="ACTIVE")
            db.add(other_court)
            db.commit()
            court_id, other_court_id = court.id, other_court.id

        png = b"\x89PNG\r\n\x1a\n" + b"test-image-bytes"
        first = client.post(
            f"/api/v1/owner/courts/{court_id}/media",
            files={"file": ("court.png", png, "image/png")},
            data={"is_primary": "true"},
        )
        assert first.status_code == 201, first.text
        assert first.json()["media_url"] == "https://res.cloudinary.com/test-cloud/image/upload/1.png"
        assert first.json()["is_primary"] is True
        assert uploads[0]["resource_type"] == "image"

        second = client.post(
            f"/api/v1/owner/courts/{court_id}/media",
            files={"file": ("court-new.png", png, "image/png")},
            data={"is_primary": "true"},
        )
        assert second.status_code == 201, second.text
        forbidden = client.post(
            f"/api/v1/owner/courts/{other_court_id}/media",
            files={"file": ("court.png", png, "image/png")},
        )
        assert forbidden.status_code == 403
        assert len(uploads) == 2
        with factory() as db:
            media = db.query(CourtMedia).order_by(CourtMedia.id).all()
            assert [(item.media_url, item.is_primary) for item in media] == [
                ("https://res.cloudinary.com/test-cloud/image/upload/1.png", False),
                ("https://res.cloudinary.com/test-cloud/image/upload/2.png", True),
            ]
    finally:
        client.close()
        engine.dispose()


def test_cloudinary_url_validation_requires_secure_matching_delivery_url(monkeypatch):
    from app.routers import owner

    monkeypatch.setattr(owner, "settings", SimpleNamespace(CLOUDINARY_CLOUD_NAME="test-cloud"))
    assert owner._read_cloudinary_url(
        {"secure_url": "https://res.cloudinary.com/test-cloud/image/upload/venue.png"}, "image"
    ) == "https://res.cloudinary.com/test-cloud/image/upload/venue.png"
    for url, resource_type in (
        ("http://res.cloudinary.com/test-cloud/image/upload/venue.png", "image"),
        ("https://example.test/test-cloud/image/upload/venue.png", "image"),
        ("https://res.cloudinary.com/other-cloud/image/upload/venue.png", "image"),
        ("https://res.cloudinary.com/test-cloud/video/upload/court.mp4", "image"),
        ("https://res.cloudinary.com/test-cloud/image/upload", "image"),
        ("https://user@res.cloudinary.com/test-cloud/image/upload/venue.png", "image"),
        ("https://[invalid/test-cloud/image/upload/venue.png", "image"),
    ):
        assert owner._read_cloudinary_url({"secure_url": url}, resource_type) is None
    assert owner._read_cloudinary_url({"secure_url": "https://res.cloudinary.com:invalid/test-cloud/image/upload/a.png"}, "image") is None


def test_owner_media_upload_rejects_invalid_signature_and_cloudinary_failures(monkeypatch, tmp_path):
    from app.routers import owner

    client, factory, engine = make_client(monkeypatch, tmp_path, role="OWNER")
    monkeypatch.setattr(owner, "settings", SimpleNamespace(
        CLOUDINARY_CLOUD_NAME="test-cloud", CLOUDINARY_API_KEY="test-key",
        CLOUDINARY_API_SECRET="test-secret", MAX_UPLOAD_SIZE=1024,
    ))
    monkeypatch.setattr(owner.cloudinary, "config", lambda **_kwargs: None)
    calls = []
    cleanup_calls = []
    monkeypatch.setattr(owner.cloudinary.uploader, "destroy", lambda public_id, **kwargs: cleanup_calls.append((public_id, kwargs)))

    def fail_upload(*_args, **_kwargs):
        calls.append(True)
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(owner.cloudinary.uploader, "upload", fail_upload)
    try:
        with factory() as db:
            venue = Venue(owner_id=1, name="Owner Venue", address="Address", status="ACTIVE")
            db.add(venue)
            db.flush()
            court = Court(venue_id=venue.id, sport_category_id=1, name="Court A", price_per_hour=100000, status="ACTIVE")
            db.add(court)
            db.commit()
            court_id = court.id

        invalid = client.post(
            f"/api/v1/owner/courts/{court_id}/media",
            files={"file": ("not-image.png", b"not a PNG", "image/png")},
        )
        assert invalid.status_code == 400
        assert calls == []

        oversized = client.post(
            f"/api/v1/owner/courts/{court_id}/media",
            files={"file": ("court.png", b"\x89PNG\r\n\x1a\n" + b"x" * 1025, "image/png")},
        )
        assert oversized.status_code == 400
        assert calls == []

        failed = client.post(
            f"/api/v1/owner/courts/{court_id}/media",
            files={"file": ("court.png", b"\x89PNG\r\n\x1a\nvalid-signature", "image/png")},
        )
        assert failed.status_code == 502
        assert "provider unavailable" not in failed.text
        with factory() as db:
            assert db.query(CourtMedia).count() == 0
        assert calls == [True]

        monkeypatch.setattr(owner.cloudinary.uploader, "upload", lambda *_args, **_kwargs: {
            "url": "insecure-url-only", "public_id": "soa_courts/invalid-upload"
        })
        missing_secure_url = client.post(
            f"/api/v1/owner/courts/{court_id}/media",
            files={"file": ("court.png", b"\x89PNG\r\n\x1a\nvalid-signature", "image/png")},
        )
        assert missing_secure_url.status_code == 502
        assert cleanup_calls[-1][0] == "soa_courts/invalid-upload"
        assert cleanup_calls and cleanup_calls[-1][1]["resource_type"] == "image"
        with factory() as db:
            assert db.query(CourtMedia).count() == 0
    finally:
        client.close()
        engine.dispose()


def test_cloudinary_upload_failures_log_sanitized_provider_diagnostics(monkeypatch, tmp_path, caplog):
    client, factory, engine = make_client(monkeypatch, tmp_path, role="OWNER")
    monkeypatch.setattr(owner, "settings", SimpleNamespace(
        CLOUDINARY_CLOUD_NAME="test-cloud", CLOUDINARY_API_KEY="test-key",
        CLOUDINARY_API_SECRET="test-secret", MAX_UPLOAD_SIZE=1024,
    ))
    monkeypatch.setattr(owner.cloudinary, "config", lambda **_kwargs: None)

    class ProviderError(RuntimeError):
        http_code = 401

    def fail_upload(*_args, **_kwargs):
        raise ProviderError(
            "Unauthorized api_secret=test-secret api_key=test-key signature=signed-value "
            "authorization: Bearer bearer-secret; vnp_SecureHash=hash-value"
        )

    monkeypatch.setattr(owner.cloudinary.uploader, "upload", fail_upload)
    try:
        with factory() as db:
            venue = Venue(owner_id=1, name="Upload test venue", address="Address", status="ACTIVE")
            db.add(venue)
            db.flush()
            court = Court(venue_id=venue.id, sport_category_id=1, name="Upload test court", price_per_hour=100000, status="ACTIVE")
            db.add(court)
            db.commit()
            venue_id, court_id = venue.id, court.id

        png = b"\x89PNG\r\n\x1a\nvalid-image-content"
        venue_response = client.post(
            f"/api/v1/owner/venues/{venue_id}/image",
            files={"file": ("venue.png", png, "image/png")},
        )
        court_response = client.post(
            f"/api/v1/owner/courts/{court_id}/media",
            files={"file": ("court.png", png, "image/png")},
        )

        assert venue_response.status_code == 502
        assert court_response.status_code == 502
        assert "http_status=401" in caplog.text
        assert "exception_type=ProviderError" in caplog.text
        assert "Unauthorized" in caplog.text
        assert "test-secret" not in caplog.text
        assert "test-key" not in caplog.text
        assert "signed-value" not in caplog.text
        assert "bearer-secret" not in caplog.text
        assert "hash-value" not in caplog.text
        with factory() as db:
            assert db.get(Venue, venue_id).image_url is None
            assert db.query(CourtMedia).count() == 0
    finally:
        client.close()
        engine.dispose()


def test_cloudinary_assets_are_cleaned_when_database_persistence_fails(monkeypatch):
    import asyncio
    from io import BytesIO

    import pytest
    from fastapi import HTTPException, UploadFile
    from starlette.datastructures import Headers

    monkeypatch.setattr(owner, "settings", SimpleNamespace(
        CLOUDINARY_CLOUD_NAME="test-cloud", CLOUDINARY_API_KEY="test-key",
        CLOUDINARY_API_SECRET="test-secret", MAX_UPLOAD_SIZE=1024,
    ))
    monkeypatch.setattr(owner.cloudinary, "config", lambda **_kwargs: None)
    cleaned = []

    def upload(_stream, **kwargs):
        return {
            "secure_url": f"https://res.cloudinary.com/test-cloud/{kwargs['resource_type']}/upload/test.png",
            "public_id": f"test/{kwargs['folder']}",
        }

    monkeypatch.setattr(owner.cloudinary.uploader, "upload", upload)
    monkeypatch.setattr(
        owner.cloudinary.uploader,
        "destroy",
        lambda public_id, **kwargs: cleaned.append((public_id, kwargs)),
    )

    class FailingDatabase:
        def __init__(self):
            self.rollback_count = 0

        def add(self, _record):
            pass

        def commit(self):
            raise RuntimeError("database unavailable")

        def rollback(self):
            self.rollback_count += 1

    png = b"\x89PNG\r\n\x1a\nvalid-image-content"

    async def exercise_uploads():
        venue_db = FailingDatabase()
        venue_file = UploadFile(
            filename="venue.png", file=BytesIO(png), headers=Headers({"content-type": "image/png"})
        )
        with pytest.raises(HTTPException) as venue_error:
            await owner.save_venue_image(SimpleNamespace(id=1, image_url=None), venue_file, venue_db)
        assert venue_error.value.status_code == 500
        assert venue_db.rollback_count == 1

        court_db = FailingDatabase()
        court_file = UploadFile(
            filename="court.png", file=BytesIO(png), headers=Headers({"content-type": "image/png"})
        )
        with pytest.raises(HTTPException) as court_error:
            await owner.save_court_media(SimpleNamespace(id=2), court_file, False, court_db)
        assert court_error.value.status_code == 500
        assert court_db.rollback_count == 1

    asyncio.run(exercise_uploads())
    assert len(cleaned) == 2
    assert all(call[1]["invalidate"] is True for call in cleaned)
    assert {call[1]["resource_type"] for call in cleaned} == {"image"}


def test_owner_venue_image_upload_saves_and_returns_cloudinary_image(monkeypatch, tmp_path):
    client, factory, engine = make_client(monkeypatch, tmp_path, role="OWNER")
    monkeypatch.setattr(owner, "settings", SimpleNamespace(
        CLOUDINARY_CLOUD_NAME="test-cloud", CLOUDINARY_API_KEY="test-key",
        CLOUDINARY_API_SECRET="test-secret", MAX_UPLOAD_SIZE=1024,
    ))
    monkeypatch.setattr(owner.cloudinary, "config", lambda **_kwargs: None)
    uploads = []
    monkeypatch.setattr(owner.cloudinary.uploader, "upload", lambda _stream, **kwargs: uploads.append(kwargs) or {
        "secure_url": f"https://res.cloudinary.com/test-cloud/image/upload/venue-{len(uploads)}.png"
    })
    try:
        with factory() as db:
            venue = Venue(owner_id=1, name="Owner Venue", address="Address", status="ACTIVE")
            db.add(venue)
            db.commit()
            venue_id = venue.id

        image = b"\x89PNG\r\n\x1a\n" + b"valid-image-content"
        response = client.post(
            f"/api/v1/owner/venues/{venue_id}/image",
            files={"file": ("venue.png", image, "image/png")},
        )
        assert response.status_code == 200, response.text
        assert response.json()["image_url"] == "https://res.cloudinary.com/test-cloud/image/upload/venue-1.png"
        assert uploads[0]["folder"] == "soa_venues"
        assert uploads[0]["resource_type"] == "image"
        replacement = client.post(
            f"/api/v1/owner/venues/{venue_id}/image",
            files={"file": ("venue-replacement.png", image, "image/png")},
        )
        assert replacement.status_code == 200, replacement.text
        assert replacement.json()["image_url"] == "https://res.cloudinary.com/test-cloud/image/upload/venue-2.png"
        with factory() as db:
            assert db.get(Venue, venue_id).image_url == replacement.json()["image_url"]
        assert client.get("/api/v1/owner/venues").json()[0]["image_url"] == replacement.json()["image_url"]
    finally:
        client.close()
        engine.dispose()


def test_owner_venue_image_upload_checks_ownership_signature_and_cloudinary_configuration(monkeypatch, tmp_path):
    client, factory, engine = make_client(monkeypatch, tmp_path, role="OWNER")
    monkeypatch.setattr(owner, "settings", SimpleNamespace(
        CLOUDINARY_CLOUD_NAME="", CLOUDINARY_API_KEY="", CLOUDINARY_API_SECRET="", MAX_UPLOAD_SIZE=1024,
    ))
    monkeypatch.setattr(owner.cloudinary, "config", lambda **_kwargs: None)
    uploads = []
    monkeypatch.setattr(owner.cloudinary.uploader, "upload", lambda *_args, **_kwargs: uploads.append(True))
    try:
        with factory() as db:
            venue = Venue(owner_id=2, name="Other Owner Venue", address="Address", status="ACTIVE")
            db.add(venue)
            db.commit()
            venue_id = venue.id

        invalid = client.post(
            f"/api/v1/owner/venues/{venue_id}/image",
            files={"file": ("fake.png", b"not-an-image", "image/png")},
        )
        assert invalid.status_code == 403
        with factory() as db:
            db.query(Venue).filter(Venue.id == venue_id).update({"owner_id": 1})
            db.commit()

        invalid = client.post(
            f"/api/v1/owner/venues/{venue_id}/image",
            files={"file": ("fake.png", b"not-an-image", "image/png")},
        )
        assert invalid.status_code == 400
        mismatched = client.post(
            f"/api/v1/owner/venues/{venue_id}/image",
            files={"file": ("venue.gif", b"\x89PNG\r\n\x1a\nvalid-image", "image/gif")},
        )
        assert mismatched.status_code == 400
        configured_missing = client.post(
            f"/api/v1/owner/venues/{venue_id}/image",
            files={"file": ("venue.png", b"\x89PNG\r\n\x1a\nvalid-image", "image/png")},
        )
        assert configured_missing.status_code == 503
        assert uploads == []
        with factory() as db:
            assert db.get(Venue, venue_id).image_url is None
    finally:
        client.close()
        engine.dispose()


def test_admin_can_upload_venue_image_and_court_media_but_owner_cannot_use_admin_routes(monkeypatch, tmp_path):
    client, factory, engine = make_client(monkeypatch, tmp_path, role="ADMIN")
    monkeypatch.setattr(owner, "settings", SimpleNamespace(
        CLOUDINARY_CLOUD_NAME="test-cloud", CLOUDINARY_API_KEY="test-key",
        CLOUDINARY_API_SECRET="test-secret", MAX_UPLOAD_SIZE=1024,
    ))
    monkeypatch.setattr(owner.cloudinary, "config", lambda **_kwargs: None)
    monkeypatch.setattr(owner.cloudinary.uploader, "upload", lambda _stream, **kwargs: {
        "secure_url": f"https://res.cloudinary.com/test-cloud/{kwargs['resource_type']}/upload/asset.png"
    })
    try:
        with factory() as db:
            venue = Venue(owner_id=2, name="Managed Venue", address="Address", status="ACTIVE")
            db.add(venue)
            db.flush()
            court = Court(venue_id=venue.id, sport_category_id=1, name="Managed Court", price_per_hour=100000, status="ACTIVE")
            db.add(court)
            db.commit()
            venue_id, court_id = venue.id, court.id

        png = b"\x89PNG\r\n\x1a\n" + b"valid-image"
        venue_response = client.post(
            f"/api/v1/admin/venues/{venue_id}/image",
            files={"file": ("venue.png", png, "image/png")},
        )
        media_response = client.post(
            f"/api/v1/admin/courts/{court_id}/media",
            files={"file": ("court.png", png, "image/png")},
            data={"is_primary": "true"},
        )
        assert venue_response.status_code == 200, venue_response.text
        assert media_response.status_code == 201, media_response.text
        assert venue_response.json()["image_url"].startswith("https://res.cloudinary.com/")
        assert media_response.json()["media_url"].startswith("https://res.cloudinary.com/")

        from app.security import get_current_user
        client.app.dependency_overrides[get_current_user] = lambda: {"user_id": 1, "role": "OWNER"}
        assert client.post(
            f"/api/v1/admin/venues/{venue_id}/image",
            files={"file": ("venue.png", png, "image/png")},
        ).status_code == 403
        assert client.post(
            f"/api/v1/admin/courts/{court_id}/media",
            files={"file": ("court.png", png, "image/png")},
        ).status_code == 403
    finally:
        client.close()
        engine.dispose()
