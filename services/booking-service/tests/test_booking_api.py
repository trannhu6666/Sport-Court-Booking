from datetime import datetime, timedelta

from app.models import Booking


def test_create_booking_uses_authenticated_customer_and_server_hold(client):
    api, court, _ = client
    response = api.post("/api/v1/bookings", json={"slot_id": 55, "customer_id": 999, "total_amount": 0, "status": "CONFIRMED"})
    assert response.status_code == 201
    data = response.json()
    assert data["customer_id"] == 7
    assert data["total_amount"] == "25.00"
    assert data["status"] == "PENDING_PAYMENT"
    assert court.holds == 1
    assert court.held_slots == [55]
    assert data["slot_id"] == 55
    assert "hold_id" not in data
    assert datetime.fromisoformat(data["hold_expires_at"]) <= datetime.utcnow() + timedelta(minutes=10, seconds=2)


def test_health_endpoint(client):
    api, *_ = client
    response = api.get('/health')
    assert response.status_code == 200 and response.json()['service'] == 'booking-service'


def test_duplicate_active_booking_is_rejected(client):
    api, court, _ = client
    assert api.post("/api/v1/bookings", json={"slot_id": 55}).status_code == 201
    response = api.post("/api/v1/bookings", json={"slot_id": 55})
    assert response.status_code == 409
    assert court.holds == 1


def test_history_and_booking_ownership(client, context):
    api, _, _ = client
    created = api.post("/api/v1/bookings", json={"slot_id": 55}).json()
    assert len(api.get("/api/v1/bookings/me").json()) == 1
    context["principal"] = type(context["principal"])(99, "CUSTOMER")
    assert api.get(f"/api/v1/bookings/{created['id']}").status_code == 403
    assert api.get("/api/v1/bookings/me").json() == []


def test_cancellation_policy_and_no_refund(client, context):
    api, court, factory = client
    booking = Booking(booking_code="BK-CANCEL", customer_id=7, venue_id=3, court_id=4, slot_id=55, hold_id="h-cancel",
                      start_time=datetime.utcnow()+timedelta(hours=2), end_time=datetime.utcnow()+timedelta(hours=3),
                      total_amount=25, status="CONFIRMED", hold_expires_at=datetime.utcnow()+timedelta(minutes=5), paid_at=datetime.utcnow())
    with factory() as db:
        db.add(booking); db.commit(); db.refresh(booking); booking_id=booking.id
    response = api.post(f"/api/v1/bookings/{booking_id}/cancel")
    assert response.status_code == 200
    assert response.json()["booking"]["status"] == "CANCELLED"
    assert response.json()["refund_issued"] is False
    assert court.releases == [55]


def test_cancellation_remains_confirmed_when_court_release_fails(client, monkeypatch):
    from fastapi import HTTPException
    import app.api

    api, _, factory = client
    booking = Booking(booking_code="BK-CANCEL-RELEASE-FAIL", customer_id=7, venue_id=3, court_id=4, slot_id=551,
                      hold_id="h-cancel-release-fail", start_time=datetime.utcnow()+timedelta(hours=2),
                      end_time=datetime.utcnow()+timedelta(hours=3), total_amount=25, status="CONFIRMED",
                      hold_expires_at=datetime.utcnow()+timedelta(minutes=5), paid_at=datetime.utcnow())
    with factory() as db:
        db.add(booking); db.commit(); db.refresh(booking); booking_id=booking.id

    def failed_release(_slot_id):
        raise HTTPException(503, "Court unavailable")

    monkeypatch.setattr(app.api.court_gateway, "release", failed_release)
    response = api.post(f"/api/v1/bookings/{booking_id}/cancel")
    assert response.status_code == 503
    with factory() as db:
        assert db.get(Booking, booking_id).status == "CONFIRMED"


def test_checked_in_booking_completes_when_read_after_end(client, monkeypatch):
    import app.api

    api, _, factory = client
    observed_at = datetime(2030, 1, 1, 12, 0, 0)
    booking = Booking(booking_code="BK-COMPLETE", customer_id=7, venue_id=3, court_id=4, slot_id=552,
                      hold_id="h-complete", start_time=observed_at-timedelta(hours=1),
                      end_time=observed_at-timedelta(seconds=1), total_amount=25, status="CHECKED_IN",
                      hold_expires_at=observed_at-timedelta(hours=1), paid_at=observed_at-timedelta(hours=2),
                      checked_in_at=observed_at-timedelta(minutes=30))
    with factory() as db:
        db.add(booking); db.commit(); db.refresh(booking); booking_id=booking.id
    monkeypatch.setattr(app.api, "utcnow", lambda: observed_at)

    response = api.get(f"/api/v1/bookings/{booking_id}")
    assert response.status_code == 200
    assert response.json()["status"] == "COMPLETED"
    with factory() as db:
        saved = db.get(Booking, booking_id)
        assert saved.status == "COMPLETED"
        assert saved.completed_at == observed_at


def test_checked_in_booking_is_not_completed_before_end(client, monkeypatch):
    import app.api

    api, _, factory = client
    observed_at = datetime(2030, 1, 1, 12, 0, 0)
    booking = Booking(booking_code="BK-NOT-COMPLETE", customer_id=7, venue_id=3, court_id=4, slot_id=553,
                      hold_id="h-not-complete", start_time=observed_at-timedelta(hours=1),
                      end_time=observed_at+timedelta(seconds=1), total_amount=25, status="CHECKED_IN",
                      hold_expires_at=observed_at-timedelta(hours=1), paid_at=observed_at-timedelta(hours=2),
                      checked_in_at=observed_at-timedelta(minutes=30))
    with factory() as db:
        db.add(booking); db.commit(); db.refresh(booking); booking_id=booking.id
    monkeypatch.setattr(app.api, "utcnow", lambda: observed_at)

    response = api.get(f"/api/v1/bookings/{booking_id}")
    assert response.status_code == 200
    assert response.json()["status"] == "CHECKED_IN"


def test_cancellation_rejected_after_window(client):
    api, _, factory = client
    booking = Booking(booking_code="BK-LATE", customer_id=7, venue_id=3, court_id=4, slot_id=56, hold_id="h-late",
                      start_time=datetime.utcnow()+timedelta(hours=2), end_time=datetime.utcnow()+timedelta(hours=3),
                      total_amount=25, status="CONFIRMED", hold_expires_at=datetime.utcnow(), paid_at=datetime.utcnow()-timedelta(minutes=31))
    with factory() as db:
        db.add(booking); db.commit(); db.refresh(booking); booking_id=booking.id
    assert api.post(f"/api/v1/bookings/{booking_id}/cancel").status_code == 409


def test_expired_hold_transitions_and_releases(client):
    api, court, factory = client
    booking = Booking(booking_code="BK-EXPIRE", customer_id=7, venue_id=3, court_id=4, slot_id=57, hold_id="h-expire",
                      start_time=datetime.utcnow()+timedelta(hours=2), end_time=datetime.utcnow()+timedelta(hours=3),
                      total_amount=25, status="PENDING_PAYMENT", hold_expires_at=datetime.utcnow()-timedelta(seconds=1))
    with factory() as db:
        db.add(booking); db.commit(); db.refresh(booking); booking_id=booking.id
    assert api.get(f"/internal/bookings/{booking_id}/payment-context").json()["status"] == "EXPIRED"
    assert court.releases == [57]


def test_expiration_release_failure_is_reported_and_retried(client, monkeypatch):
    from fastapi import HTTPException

    api, court, factory = client
    booking = Booking(booking_code="BK-EXPIRE-RETRY", customer_id=7, venue_id=3, court_id=4,
                      slot_id=570, hold_id="h-expire-retry", start_time=datetime.utcnow()+timedelta(hours=2),
                      end_time=datetime.utcnow()+timedelta(hours=3), total_amount=25, status="PENDING_PAYMENT",
                      hold_expires_at=datetime.utcnow()-timedelta(seconds=1))
    with factory() as db:
        db.add(booking); db.commit(); db.refresh(booking); booking_id=booking.id

    real_release = court.release
    attempts = []

    def flaky_release(slot_id):
        attempts.append(slot_id)
        if len(attempts) == 1:
            raise HTTPException(503, "Court unavailable")
        real_release(slot_id)

    monkeypatch.setattr(court, "release", flaky_release)
    failed = api.get(f"/internal/bookings/{booking_id}/payment-context")
    assert failed.status_code == 503
    with factory() as db:
        assert db.get(Booking, booking_id).status == "EXPIRED"
    assert api.get(f"/internal/bookings/{booking_id}/payment-context").json()["status"] == "EXPIRED"
    assert attempts == [570, 570]
    assert court.releases == [570]


def test_failed_payment_keeps_booking_pending(client):
    api, _, factory = client
    booking = Booking(booking_code="BK-FAIL", customer_id=7, venue_id=3, court_id=4, slot_id=58, hold_id="h-fail",
                      start_time=datetime.utcnow()+timedelta(hours=2), end_time=datetime.utcnow()+timedelta(hours=3),
                      total_amount=25, status="PENDING_PAYMENT", hold_expires_at=datetime.utcnow()+timedelta(minutes=5))
    with factory() as db:
        db.add(booking); db.commit(); db.refresh(booking); booking_id=booking.id
    assert api.post(f"/internal/bookings/{booking_id}/payment-result", json={"payment_id": 1, "status": "FAILED"}).json()["status"] == "PENDING_PAYMENT"


def test_court_confirm_failure_stays_pending_then_retry_confirms(client):
    api, court, factory = client
    booking = Booking(booking_code="BK-CONFIRM", customer_id=7, venue_id=3, court_id=4, slot_id=59, hold_id="h-confirm",
                      start_time=datetime.utcnow()+timedelta(hours=2), end_time=datetime.utcnow()+timedelta(hours=3),
                      total_amount=25, status="PENDING_PAYMENT", hold_expires_at=datetime.utcnow()+timedelta(minutes=5))
    with factory() as db:
        db.add(booking); db.commit(); db.refresh(booking); booking_id=booking.id
    court.confirm_fails = True
    body = {"payment_id": 3, "status": "SUCCESS"}
    assert api.post(f"/internal/bookings/{booking_id}/payment-result", json=body).json()["status"] == "CONFIRMATION_PENDING"
    assert court.confirmations == [59]
    court.confirm_fails = False
    assert api.post(f"/internal/bookings/{booking_id}/payment-result", json=body).json()["status"] == "CONFIRMED"
    assert court.confirmations == [59, 59]


def test_customer_cannot_call_internal_endpoint_without_internal_credential(client, monkeypatch):
    from types import SimpleNamespace
    import app.security
    monkeypatch.setattr(app.security, "get_settings", lambda: SimpleNamespace(internal_service_token="secret-for-test"))
    api, _, _ = client
    api.app.dependency_overrides.pop(app.security.require_internal, None)
    response = api.get("/internal/bookings/1/payment-context")
    assert response.status_code == 401
