from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import hashlib

import pytest
from sqlalchemy import select

from app.models import Booking, BookingQRToken, BookingSlot, CheckinLog, EmailLog
from app.security import Principal
from app.api import router as booking_router


def test_owner_qr_issuance_route_is_registered_once():
    matching = [route for route in booking_router.routes if getattr(route, "path", None) == "/api/v1/owner/bookings/{booking_id}/qr"]
    assert len(matching) == 1


def seed_booking(factory, *, status="CONFIRMED", venue_id=3, start_delta=20, end_delta=80, customer_email="user@example.test"):
    now = datetime.utcnow()
    booking = Booking(
        booking_code=f"BK-QR-{start_delta}-{end_delta}-{venue_id}-{status}", customer_id=7,
        customer_email=customer_email, venue_id=venue_id, court_id=4, slot_id=700 + venue_id,
        hold_id=f"hold-qr-{start_delta}-{end_delta}-{venue_id}-{status}",
        start_time=now + timedelta(minutes=start_delta), end_time=now + timedelta(minutes=end_delta),
        total_amount=25, status=status, hold_expires_at=now + timedelta(minutes=10),
        paid_at=now, confirmed_at=now if status == "CONFIRMED" else None,
    )
    with factory() as db:
        db.add(booking)
        db.commit()
        db.refresh(booking)
        return booking.id


def issue_qr(api, booking_id):
    response = api.post(f"/api/v1/bookings/{booking_id}/qr")
    assert response.status_code == 200, response.text
    return response.json()["qr_payload"]


def test_qr_only_issued_for_confirmed_and_only_hash_is_stored(client, context):
    api, _, factory = client
    pending_id = seed_booking(factory, status="PENDING_PAYMENT")
    assert api.post(f"/api/v1/bookings/{pending_id}/qr").status_code == 409
    booking_id = seed_booking(factory)
    token = issue_qr(api, booking_id)
    with factory() as db:
        qr = db.scalar(select(BookingQRToken).where(BookingQRToken.booking_id == booking_id))
        assert qr.token_hash == hashlib.sha256(token.encode()).hexdigest()
        assert token not in qr.token_hash
        assert len(list(db.scalars(select(BookingQRToken).where(BookingQRToken.booking_id == booking_id)))) == 1


def test_owner_can_issue_qr_only_for_confirmed_booking_in_owned_venue(client, context):
    api, _, factory = client
    booking_id = seed_booking(factory)
    context["principal"] = Principal(8, "OWNER")
    response = api.post(f"/api/v1/owner/bookings/{booking_id}/qr")
    assert response.status_code == 200, response.text
    token = response.json()["qr_payload"]
    assert response.json()["booking_id"] == booking_id
    with factory() as db:
        qr = db.scalar(select(BookingQRToken).where(BookingQRToken.booking_id == booking_id))
        assert qr.token_hash == hashlib.sha256(token.encode()).hexdigest()

    other_id = seed_booking(factory, venue_id=4)
    assert api.post(f"/api/v1/owner/bookings/{other_id}/qr").status_code == 403
    pending_id = seed_booking(factory, status="PENDING_PAYMENT")
    assert api.post(f"/api/v1/owner/bookings/{pending_id}/qr").status_code == 409


def test_customer_cannot_use_owner_qr_issuance_route(client, context):
    api, _, factory = client
    booking_id = seed_booking(factory)
    context["principal"] = Principal(7, "CUSTOMER")
    assert api.post(f"/api/v1/owner/bookings/{booking_id}/qr").status_code == 403


def test_reissuing_qr_rotates_single_active_hash(client):
    api, _, factory = client
    booking_id = seed_booking(factory)
    first = issue_qr(api, booking_id)
    second = issue_qr(api, booking_id)
    assert first != second
    # The first payload no longer matches the only persisted hash.
    with factory() as db:
        qr = db.scalar(select(BookingQRToken).where(BookingQRToken.booking_id == booking_id))
        assert qr.token_hash == hashlib.sha256(second.encode()).hexdigest()


def test_valid_qr_checks_in_and_qr_cannot_be_reused(client, context):
    api, _, factory = client
    booking_id = seed_booking(factory)
    token = issue_qr(api, booking_id)
    context["principal"] = Principal(8, "OWNER")
    payload = {"venue_id": 3, "qr_token": token}
    first = api.post("/api/v1/owner/check-ins", json=payload)
    assert first.status_code == 200
    assert first.json()["status"] == "CHECKED_IN"
    second = api.post("/api/v1/owner/check-ins", json=payload)
    assert second.status_code == 409
    with factory() as db:
        assert db.get(Booking, booking_id).status == "CHECKED_IN"
        logs = list(db.scalars(select(CheckinLog).where(CheckinLog.booking_id == booking_id)))
        assert [log.result for log in logs].count("SUCCESS") == 1
        assert all(token not in (log.reason or "") for log in logs)


def test_invalid_qr_is_logged_without_raw_token(client, context):
    api, _, factory = client
    context["principal"] = Principal(8, "OWNER")
    raw = "x" * 43
    response = api.post("/api/v1/owner/check-ins", json={"venue_id": 3, "qr_token": raw})
    assert response.status_code == 404
    with factory() as db:
        log = db.scalar(select(CheckinLog).order_by(CheckinLog.id.desc()))
        assert log.booking_id is None and log.result == "FAILED" and log.reason == "INVALID_QR"
        assert raw not in (log.reason or "")


@pytest.mark.parametrize(("start_delta", "end_delta"), [(60, 120), (-120, -60)])
def test_qr_rejected_outside_checkin_window(client, context, start_delta, end_delta):
    api, _, factory = client
    booking_id = seed_booking(factory, start_delta=start_delta, end_delta=end_delta)
    token = issue_qr(api, booking_id)
    context["principal"] = Principal(8, "OWNER")
    response = api.post("/api/v1/owner/check-ins", json={"venue_id": 3, "qr_token": token})
    assert response.status_code == 409
    with factory() as db:
        assert db.get(Booking, booking_id).status == "CONFIRMED"
        assert db.scalar(select(CheckinLog).where(CheckinLog.booking_id == booking_id)).reason == "OUTSIDE_CHECKIN_WINDOW"


@pytest.mark.parametrize(("end_offset", "expected_status"), [(1, 200), (0, 409)])
def test_qr_checkin_end_time_boundary(client, context, monkeypatch, end_offset, expected_status):
    import app.api

    api, _, factory = client
    booking_id = seed_booking(factory)
    token = issue_qr(api, booking_id)
    observed_at = datetime(2030, 1, 1, 12, 0, 0)
    with factory() as db:
        booking = db.get(Booking, booking_id)
        booking.start_time = observed_at - timedelta(minutes=10)
        booking.end_time = observed_at + timedelta(microseconds=end_offset)
        db.commit()
    monkeypatch.setattr(app.api, "utcnow", lambda: observed_at)
    context["principal"] = Principal(8, "OWNER")

    response = api.post("/api/v1/owner/check-ins", json={"venue_id": 3, "qr_token": token})
    assert response.status_code == expected_status, response.text
    with factory() as db:
        booking = db.get(Booking, booking_id)
        if expected_status == 200:
            assert booking.status == "CHECKED_IN"
        else:
            assert booking.status == "CONFIRMED"
            log = db.scalar(select(CheckinLog).where(CheckinLog.booking_id == booking_id))
            assert log.reason == "OUTSIDE_CHECKIN_WINDOW"


def test_multi_slot_qr_window_closes_at_end_of_first_slot(client, context, monkeypatch):
    import app.api

    api, _, factory = client
    booking_id = seed_booking(factory)
    observed_at = datetime(2030, 1, 1, 12, 0, 0)
    with factory() as db:
        booking = db.get(Booking, booking_id)
        booking.start_time = observed_at - timedelta(minutes=20)
        booking.end_time = observed_at + timedelta(hours=2)
        db.add_all([
            BookingSlot(
                booking_id=booking_id, slot_id=901, venue_id=3, court_id=4,
                slot_date=observed_at.date(), start_time=observed_at - timedelta(minutes=20),
                end_time=observed_at - timedelta(minutes=10), price_per_hour=25,
                total_amount=25, status="CONFIRMED",
            ),
            BookingSlot(
                booking_id=booking_id, slot_id=902, venue_id=3, court_id=4,
                slot_date=observed_at.date(), start_time=observed_at - timedelta(minutes=10),
                end_time=observed_at + timedelta(hours=2), price_per_hour=25,
                total_amount=25, status="CONFIRMED",
            ),
        ])
        db.commit()
    token = issue_qr(api, booking_id)
    monkeypatch.setattr(app.api, "utcnow", lambda: observed_at)
    context["principal"] = Principal(8, "OWNER")

    response = api.post("/api/v1/owner/check-ins", json={"venue_id": 3, "qr_token": token})

    assert response.status_code == 409
    with factory() as db:
        assert db.get(Booking, booking_id).status == "CONFIRMED"
        log = db.scalar(select(CheckinLog).where(CheckinLog.booking_id == booking_id))
        assert log.reason == "OUTSIDE_CHECKIN_WINDOW"


def test_multi_slot_qr_accepts_checkin_during_first_slot(client, context, monkeypatch):
    import app.api

    api, _, factory = client
    booking_id = seed_booking(factory)
    observed_at = datetime(2030, 1, 1, 12, 0, 0)
    with factory() as db:
        booking = db.get(Booking, booking_id)
        booking.start_time = observed_at - timedelta(minutes=10)
        booking.end_time = observed_at + timedelta(hours=2)
        db.add_all([
            BookingSlot(
                booking_id=booking_id, slot_id=911, venue_id=3, court_id=4,
                slot_date=observed_at.date(), start_time=observed_at - timedelta(minutes=10),
                end_time=observed_at + timedelta(minutes=30), price_per_hour=25,
                total_amount=25, status="CONFIRMED",
            ),
            BookingSlot(
                booking_id=booking_id, slot_id=912, venue_id=3, court_id=4,
                slot_date=observed_at.date(), start_time=observed_at + timedelta(minutes=30),
                end_time=observed_at + timedelta(hours=2), price_per_hour=25,
                total_amount=25, status="CONFIRMED",
            ),
        ])
        db.commit()
    token = issue_qr(api, booking_id)
    monkeypatch.setattr(app.api, "utcnow", lambda: observed_at)
    context["principal"] = Principal(8, "OWNER")

    response = api.post("/api/v1/owner/check-ins", json={"venue_id": 3, "qr_token": token})

    assert response.status_code == 200, response.text
    with factory() as db:
        assert db.get(Booking, booking_id).status == "CHECKED_IN"


def test_demo_checkin_mode_bypasses_only_time_window(client, context, monkeypatch):
    from types import SimpleNamespace
    import app.api

    api, _, factory = client
    booking_id = seed_booking(factory, start_delta=60, end_delta=120)
    token = issue_qr(api, booking_id)
    monkeypatch.setattr(app.api, "get_settings", lambda: SimpleNamespace(demo_checkin_mode=True))
    context["principal"] = Principal(8, "OWNER")

    response = api.post("/api/v1/owner/check-ins", json={"venue_id": 3, "qr_token": token})

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "CHECKED_IN"
    assert api.post("/api/v1/owner/check-ins", json={"venue_id": 3, "qr_token": token}).status_code == 409


def test_demo_checkin_mode_still_requires_paid_booking_and_venue_ownership(client, context, monkeypatch):
    from types import SimpleNamespace
    import app.api

    api, _, factory = client
    booking_id = seed_booking(factory, venue_id=3, start_delta=60, end_delta=120)
    token = issue_qr(api, booking_id)
    with factory() as db:
        db.get(Booking, booking_id).paid_at = None
        db.commit()
    monkeypatch.setattr(app.api, "get_settings", lambda: SimpleNamespace(demo_checkin_mode=True))
    context["principal"] = Principal(8, "OWNER")

    unpaid = api.post("/api/v1/owner/check-ins", json={"venue_id": 3, "qr_token": token})
    assert unpaid.status_code == 409
    assert unpaid.json()["detail"] == "Booking is not paid and confirmed"

    with factory() as db:
        booking = db.get(Booking, booking_id)
        booking.paid_at = datetime.utcnow()
        db.commit()
    context["principal"] = Principal(9, "OWNER")
    wrong_owner = api.post("/api/v1/owner/check-ins", json={"venue_id": 3, "qr_token": token})
    assert wrong_owner.status_code == 403


def test_qr_cannot_be_issued_for_confirmed_booking_without_paid_at(client):
    api, _, factory = client
    booking_id = seed_booking(factory)
    with factory() as db:
        booking = db.get(Booking, booking_id)
        booking.paid_at = None
        db.commit()

    assert api.post(f"/api/v1/bookings/{booking_id}/qr").status_code == 409


def test_wrong_venue_customer_and_cancelled_booking_are_rejected(client, context):
    api, _, factory = client
    booking_id = seed_booking(factory, venue_id=3)
    token = issue_qr(api, booking_id)
    context["principal"] = Principal(8, "OWNER")
    assert api.post("/api/v1/owner/check-ins", json={"venue_id": 4, "qr_token": token}).status_code == 403
    with factory() as db:
        assert db.scalar(select(CheckinLog).where(CheckinLog.booking_id == booking_id)).reason == "WRONG_VENUE"
    context["principal"] = Principal(7, "CUSTOMER")
    assert api.post("/api/v1/owner/check-ins", json={"venue_id": 3, "qr_token": token}).status_code == 403
    context["principal"] = Principal(8, "OWNER")
    with factory() as db:
        booking = db.get(Booking, booking_id)
        booking.status = "CANCELLED"
        db.commit()
    assert api.post("/api/v1/owner/check-ins", json={"venue_id": 3, "qr_token": token}).status_code == 409
    with factory() as db:
        assert db.get(Booking, booking_id).status == "CANCELLED"
        reasons = {x.reason for x in db.scalars(select(CheckinLog).where(CheckinLog.booking_id == booking_id))}
        assert "WRONG_VENUE" in reasons


def test_concurrent_qr_scan_has_at_most_one_success(client, context):
    api, _, factory = client
    booking_id = seed_booking(factory)
    token = issue_qr(api, booking_id)
    context["principal"] = Principal(8, "OWNER")
    payload = {"venue_id": 3, "qr_token": token}
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: api.post("/api/v1/owner/check-ins", json=payload), range(2)))
    assert sum(response.status_code == 200 for response in responses) == 1
    assert all(response.status_code in {200, 409} for response in responses), [(x.status_code, x.text) for x in responses]
    with factory() as db:
        assert db.get(Booking, booking_id).status == "CHECKED_IN"


def test_confirmation_sends_email_only_after_court_confirmation_and_deduplicates(client, monkeypatch):
    import app.api
    api, court, factory = client
    booking_id = seed_booking(factory, status="CONFIRMATION_PENDING")
    calls = []
    monkeypatch.setattr(app.api, "send_confirmation_email", lambda booking, settings: calls.append(booking.booking_code))
    court.confirm_fails = True
    body = {"payment_id": 10, "status": "SUCCESS"}
    assert api.post(f"/internal/bookings/{booking_id}/payment-result", json=body).json()["status"] == "CONFIRMATION_PENDING"
    with factory() as db:
        assert db.scalar(select(EmailLog).where(EmailLog.booking_id == booking_id)) is None
    court.confirm_fails = False
    first = api.post(f"/internal/bookings/{booking_id}/payment-result", json=body)
    second = api.post(f"/internal/bookings/{booking_id}/payment-result", json=body)
    assert first.json()["status"] == second.json()["status"] == "CONFIRMED"
    assert len(calls) == 1
    with factory() as db:
        log = db.scalar(select(EmailLog).where(EmailLog.booking_id == booking_id))
        assert log.status == "SUCCESS" and log.recipient_email == "user@example.test"


def test_email_failure_does_not_rollback_booking_and_duplicate_callback_retries(client, monkeypatch):
    import app.api
    api, _, factory = client
    booking_id = seed_booking(factory, status="CONFIRMATION_PENDING")
    calls = []
    def flaky_sender(booking, settings):
        calls.append(booking.booking_code)
        if len(calls) == 1:
            raise RuntimeError("SMTP unavailable")
    monkeypatch.setattr(app.api, "send_confirmation_email", flaky_sender)
    body = {"payment_id": 11, "status": "SUCCESS"}
    first = api.post(f"/internal/bookings/{booking_id}/payment-result", json=body)
    with factory() as db:
        assert db.get(Booking, booking_id).status == "CONFIRMED"
        assert db.scalar(select(EmailLog).where(EmailLog.booking_id == booking_id)).status == "FAILED"
    second = api.post(f"/internal/bookings/{booking_id}/payment-result", json=body)
    assert second.json()["email_status"] == "SUCCESS"
    assert len(calls) == 2
    with factory() as db:
        assert db.scalar(select(EmailLog).where(EmailLog.booking_id == booking_id)).status == "SUCCESS"
