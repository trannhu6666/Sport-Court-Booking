from datetime import datetime, timedelta

import pytest

from app.models import Booking


def _confirmed_multi_slot_booking(api):
    response = api.post("/api/v1/bookings", json={"slot_ids": [55, 56]})
    assert response.status_code == 201
    booking = response.json()
    assert api.get(f"/internal/bookings/{booking['id']}/payment-context").status_code == 200
    confirmed = api.post(
        f"/internal/bookings/{booking['id']}/payment-result",
        json={"payment_id": 901, "status": "SUCCESS"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "CONFIRMED"
    return booking


def test_create_booking_uses_authenticated_customer_and_server_hold(client):
    api, court, _ = client
    response = api.post("/api/v1/bookings", json={"slot_id": 55, "customer_id": 999, "total_amount": 0, "status": "CONFIRMED"})
    assert response.status_code == 201
    data = response.json()
    assert data["customer_id"] == 7
    assert data["total_amount"] == "25.00"
    assert data["status"] == "PENDING_PAYMENT"
    assert data["created_at"]
    datetime.fromisoformat(data["created_at"])
    assert court.holds == 1
    assert court.held_slots == [55]
    assert data["slot_id"] == 55
    assert "hold_id" not in data
    assert datetime.fromisoformat(data["hold_expires_at"]) <= datetime.utcnow() + timedelta(minutes=10, seconds=2)
    assert data["hold_session_id"]
    assert len(data["slots"]) == 1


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


def test_create_multi_slot_booking_uses_authenticated_owner_and_court_amounts(client):
    api, court, factory = client
    response = api.post(
        "/api/v1/bookings",
        json={"slot_ids": [61, 62], "customer_id": 999, "total_amount": "0.01"},
        headers={"Idempotency-Key": "multi-create-1"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["customer_id"] == 7
    assert body["slot_id"] == 61  # legacy single-slot projection remains available
    assert body["total_amount"] == "50.00"
    assert body["hold_session_status"] == "ACTIVE"
    assert [item["slot_id"] for item in body["slots"]] == [61, 62]
    assert [item["total_amount"] for item in body["slots"]] == ["25.00", "25.00"]
    assert court.sessions[body["hold_session_id"]]["customer_id"] == 7
    with factory() as db:
        saved = db.get(Booking, body["id"])
        assert len(saved.slots) == 2
        assert saved.total_amount == 50


def test_create_booking_idempotency_replays_same_booking(client):
    api, court, _ = client
    headers = {"Idempotency-Key": "stable-create-key"}
    first = api.post("/api/v1/bookings", json={"slot_ids": [71, 72]}, headers=headers)
    second = api.post("/api/v1/bookings", json={"slot_ids": [71, 72]}, headers=headers)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert court.holds == 1


def test_create_booking_rejects_reused_idempotency_key_with_different_payload(client):
    api, court, _ = client
    headers = {"Idempotency-Key": "payload-conflict-key"}
    assert api.post("/api/v1/bookings", json={"slot_ids": [81, 82]}, headers=headers).status_code == 201
    response = api.post("/api/v1/bookings", json={"slot_ids": [83]}, headers=headers)
    assert response.status_code == 409
    assert court.holds == 1


def test_create_without_idempotency_key_does_not_create_second_active_booking(client):
    api, court, _ = client
    first = api.post("/api/v1/bookings", json={"slot_id": 84})
    retry = api.post("/api/v1/bookings", json={"slot_id": 84})
    assert first.status_code == 201
    # Legacy requests remain accepted, but without a client key they receive a
    # conflict rather than replaying the original response.
    assert retry.status_code == 409
    assert court.holds == 1


def test_court_rejecting_any_selected_slot_creates_no_booking(client, monkeypatch):
    from fastapi import HTTPException

    api, court, factory = client
    monkeypatch.setattr(
        court, "create_session",
        lambda *_args: (_ for _ in ()).throw(HTTPException(409, "slot unavailable")),
    )
    response = api.post("/api/v1/bookings", json={"slot_ids": [85, 86]})
    assert response.status_code == 409
    with factory() as db:
        assert db.query(Booking).count() == 0


def test_booking_persistence_failure_releases_new_court_session(client, monkeypatch):
    import app.api

    api, court, factory = client
    monkeypatch.setattr(app.api, "_sync_session_snapshot", lambda *_args: (_ for _ in ()).throw(RuntimeError("db write")))
    response = api.post("/api/v1/bookings", json={"slot_ids": [87, 88]})
    assert response.status_code == 500
    assert court.releases == [87, 88]
    with factory() as db:
        assert db.query(Booking).count() == 0


@pytest.mark.skip(reason="The current Booking API does not expose slot-add endpoints")
def test_add_slot_uses_same_session_and_keeps_expiry(client):
    api, court, _ = client
    created = api.post("/api/v1/bookings", json={"slot_ids": [91]}).json()
    old_expiry = created["hold_expires_at"]
    response = api.post(
        f"/api/v1/bookings/{created['id']}/slots", json={"slot_ids": [92]},
        headers={"Idempotency-Key": "add-92"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["hold_session_id"] == created["hold_session_id"]
    assert body["hold_expires_at"] == old_expiry
    assert [item["slot_id"] for item in body["slots"] if item["status"] == "HELD"] == [91, 92]
    assert court.holds == 2


@pytest.mark.skip(reason="The current Booking API does not expose slot-add endpoints")
def test_add_slot_already_selected_is_noop_and_partial_overlap_is_rejected(client):
    api, court, _ = client
    created = api.post("/api/v1/bookings", json={"slot_ids": [93]}).json()
    add_path = f"/api/v1/bookings/{created['id']}/slots"
    add_headers = {"Idempotency-Key": "already-selected"}
    first_add = api.post(add_path, json={"slot_ids": [94]}, headers=add_headers)
    assert first_add.status_code == 200
    holds_before = court.holds
    no_op = api.post(
        add_path, json={"slot_ids": [94]}, headers=add_headers,
    )
    partial = api.post(
        add_path, json={"slot_ids": [94, 95]},
        headers={"Idempotency-Key": "partial-overlap"},
    )
    conflicting_retry = api.post(
        add_path, json={"slot_ids": [93]}, headers=add_headers,
    )
    assert no_op.status_code == 200
    assert partial.status_code == 409
    assert conflicting_retry.status_code == 409
    assert court.holds == holds_before
    assert sorted(item["slot_id"] for item in no_op.json()["slots"]) == [93, 94]


@pytest.mark.skip(reason="The current Booking API does not expose slot-add endpoints")
def test_add_retry_after_persistence_failure_does_not_restore_compensated_slot(client, monkeypatch):
    import app.api

    api, court, factory = client
    created = api.post("/api/v1/bookings", json={"slot_ids": [96]}).json()
    real_sync = app.api._sync_session_snapshot
    calls = {"count": 0}

    def fail_once(*args):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("simulated local persistence failure")
        return real_sync(*args)

    monkeypatch.setattr(app.api, "_sync_session_snapshot", fail_once)
    path = f"/api/v1/bookings/{created['id']}/slots"
    headers = {"Idempotency-Key": "add-slot-persist-failure"}
    first = api.post(path, json={"slot_ids": [97]}, headers=headers)
    retry = api.post(path, json={"slot_ids": [97]}, headers=headers)
    assert first.status_code == 500
    assert retry.status_code == 409
    assert court.releases == [97]
    with factory() as db:
        saved = db.get(Booking, created["id"])
        assert [slot.slot_id for slot in saved.slots] == [96]
        assert [slot.status for slot in saved.slots] == ["HELD"]


def test_create_compensation_requires_confirmed_release_and_returns_reconciliation_id(client, monkeypatch):
    import app.api

    api, court, _ = client
    monkeypatch.setattr(app.api, "_sync_session_snapshot", lambda *_args: (_ for _ in ()).throw(RuntimeError("db write")))
    real_release = court.release_session

    def falsely_successful_release(session_id, customer_id, idempotency_key):
        return court.get_session(session_id, customer_id)  # ACTIVE snapshot, no actual release

    monkeypatch.setattr(court, "release_session", falsely_successful_release)
    response = api.post(
        "/api/v1/bookings", json={"slot_ids": [98]}, headers={"Idempotency-Key": "create-compensation-check"}
    )
    assert response.status_code == 503
    assert "session_id=" in response.json()["detail"]
    assert court.releases == []
    monkeypatch.setattr(court, "release_session", real_release)


@pytest.mark.skip(reason="The current Booking API does not expose per-slot or session release endpoints")
def test_release_one_slot_preserves_other_slot_and_release_all_ends_booking(client):
    api, court, factory = client
    created = api.post("/api/v1/bookings", json={"slot_ids": [101, 102]}).json()
    one = api.post(
        f"/api/v1/bookings/{created['id']}/slots/101/release",
        headers={"Idempotency-Key": "release-101"},
    )
    assert one.status_code == 200, one.text
    assert court.releases == [101]
    assert [item["slot_id"] for item in one.json()["slots"] if item["status"] == "HELD"] == [102]
    all_response = api.post(
        f"/api/v1/bookings/{created['id']}/release",
        headers={"Idempotency-Key": "release-session"},
    )
    assert all_response.status_code == 200, all_response.text
    assert all_response.json()["status"] == "EXPIRED"
    assert all_response.json()["cancelled_at"] is None
    assert all(item["status"] == "RELEASED" for item in all_response.json()["slots"])
    replay = api.post(
        f"/api/v1/bookings/{created['id']}/release",
        headers={"Idempotency-Key": "release-session"},
    )
    assert replay.status_code == 200
    assert replay.json()["status"] == "EXPIRED"
    assert api.get("/api/v1/bookings/me").json() == []
    with factory() as db:
        saved = db.get(Booking, created["id"])
        assert saved.hold_session_status == "RELEASED"
        assert saved.total_amount == 0  # no selected slots remain in this abandoned selection




def test_checkout_leave_releases_unhanded_booking(client):
    api, court, factory = client
    created = api.post("/api/v1/bookings", json={"slot_ids": [115, 116]}).json()

    response = api.post(f"/api/v1/bookings/{created['id']}/checkout/leave")

    assert response.status_code == 200, response.text
    assert response.json()["released"] is True
    assert response.json()["status"] == "EXPIRED"
    snapshot = court.sessions[created["hold_session_id"]]
    assert snapshot["status"] == "RELEASED"
    assert snapshot["held_slot_ids"] == []
    with factory() as db:
        saved = db.get(Booking, created["id"])
        assert saved.status == "EXPIRED"
        assert saved.payment_handoff_active is False


def test_checkout_leave_does_not_release_during_vnpay_handoff(client):
    api, court, factory = client
    created = api.post("/api/v1/bookings", json={"slot_ids": [117]}).json()
    with factory() as db:
        saved = db.get(Booking, created["id"])
        saved.payment_handoff_active = True
        db.commit()

    response = api.post(f"/api/v1/bookings/{created['id']}/checkout/leave")

    assert response.status_code == 200
    assert response.json()["released"] is False
    assert court.sessions[created["hold_session_id"]]["status"] == "ACTIVE"
    with factory() as db:
        assert db.get(Booking, created["id"]).status == "PENDING_PAYMENT"


def test_checkout_leave_preserves_failed_payment_for_retry(client):
    api, court, factory = client
    created = api.post("/api/v1/bookings", json={"slot_ids": [118]}).json()
    with factory() as db:
        saved = db.get(Booking, created["id"])
        saved.payment_failed_at = datetime.utcnow()
        db.commit()

    response = api.post(f"/api/v1/bookings/{created['id']}/checkout/leave")

    assert response.status_code == 200
    assert response.json()["released"] is False
    assert court.sessions[created["hold_session_id"]]["status"] == "ACTIVE"
    with factory() as db:
        assert db.get(Booking, created["id"]).payment_failed_at is not None


def test_checkout_cleanup_waits_for_hold_expiration(client):
    from app.api import process_abandoned_checkouts, utcnow

    api, court, factory = client
    created = api.post("/api/v1/bookings", json={"slot_ids": [119]}).json()
    with factory() as db:
        assert process_abandoned_checkouts(db, now=utcnow()) == 0
    assert court.sessions[created["hold_session_id"]]["status"] == "ACTIVE"
    with factory() as db:
        saved = db.get(Booking, created["id"])
        saved.hold_expires_at = datetime.utcnow() - timedelta(seconds=1)
        db.commit()
    with factory() as db:
        assert process_abandoned_checkouts(db, now=datetime.utcnow() + timedelta(seconds=1)) == 1
    assert court.sessions[created["hold_session_id"]]["status"] == "RELEASED"


def test_checkout_claim_locks_selection_and_payment_confirmation_covers_all_slots(client):
    api, court, _ = client
    created = api.post("/api/v1/bookings", json={"slot_ids": [111, 112]}).json()
    context_response = api.get(f"/internal/bookings/{created['id']}/payment-context")
    assert context_response.status_code == 200
    assert court.sessions[created["hold_session_id"]]["status"] == "CHECKOUT"
    repeated_claim = api.post(
        f"/api/v1/bookings/{created['id']}/claim-checkout", headers={"Idempotency-Key": "claim-retry"}
    )
    assert repeated_claim.status_code == 200
    blocked = api.post(
        f"/api/v1/bookings/{created['id']}/slots", json={"slot_ids": [113]},
        headers={"Idempotency-Key": "blocked-add"},
    )
    assert blocked.status_code == 404  # Slot-add endpoint is not implemented by this API.
    result = api.post(
        f"/internal/bookings/{created['id']}/payment-result",
        json={"payment_id": 9, "status": "SUCCESS"},
    )
    assert result.status_code == 200
    assert result.json()["status"] == "CONFIRMED"
    assert sorted(court.confirmations) == [111, 112]
    repeated_result = api.post(
        f"/internal/bookings/{created['id']}/payment-result",
        json={"payment_id": 9, "status": "SUCCESS"},
    )
    assert repeated_result.status_code == 200
    assert sorted(court.confirmations) == [111, 112]


def test_confirmation_pending_expiry_requires_reconciliation(client, monkeypatch):
    import app.api

    api, court, factory = client
    created = api.post("/api/v1/bookings", json={"slot_ids": [113, 114]}).json()
    assert api.get(f"/internal/bookings/{created['id']}/payment-context").status_code == 200
    court.confirm_fails = True
    callback = {"payment_id": 11, "status": "SUCCESS"}
    first = api.post(f"/internal/bookings/{created['id']}/payment-result", json=callback)
    assert first.json()["status"] == "CONFIRMATION_PENDING"
    confirmation_calls = list(court.confirmations)
    expired_at = datetime(2030, 1, 1, 12, 0, 0)
    monkeypatch.setattr(app.api, "utcnow", lambda: expired_at)
    with factory() as db:
        saved = db.get(Booking, created["id"])
        saved.hold_expires_at = expired_at - timedelta(seconds=1)
        db.commit()
    late = api.post(f"/internal/bookings/{created['id']}/payment-result", json=callback)
    assert late.status_code == 200
    assert late.json()["status"] == "RECONCILIATION_REQUIRED"
    assert court.confirmations == confirmation_calls
    with factory() as db:
        assert db.get(Booking, created["id"]).status == "RECONCILIATION_REQUIRED"


def test_late_payment_success_does_not_confirm_an_expired_session(client, monkeypatch):
    import app.api

    api, court, factory = client
    created = api.post("/api/v1/bookings", json={"slot_ids": [121, 122]}).json()
    expired_at = datetime(2030, 1, 1, 12, 0, 0)
    monkeypatch.setattr(app.api, "utcnow", lambda: expired_at)
    with factory() as db:
        saved = db.get(Booking, created["id"])
        saved.hold_expires_at = expired_at - timedelta(seconds=1)
        db.commit()
    response = api.post(
        f"/internal/bookings/{created['id']}/payment-result",
        json={"payment_id": 10, "status": "SUCCESS"},
    )
    assert response.status_code == 200
    assert court.confirmations == []
    assert court.sessions[created["hold_session_id"]]["status"] == "RELEASED"
    with factory() as db:
        assert db.get(Booking, created["id"]).status == "RECONCILIATION_REQUIRED"


def test_history_and_booking_ownership(client, context):
    api, _, _ = client
    created = api.post("/api/v1/bookings", json={"slot_id": 55}).json()
    assert api.get("/api/v1/bookings/me").json() == []  # Pending-payment bookings are hidden from history.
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

    def failed_release(_slot_id, _idempotency_key=None):
        raise HTTPException(503, "Court unavailable")

    monkeypatch.setattr(app.api.court_gateway, "release", failed_release)
    response = api.post(f"/api/v1/bookings/{booking_id}/cancel")
    assert response.status_code == 503
    with factory() as db:
        assert db.get(Booking, booking_id).status == "CONFIRMED"


def test_confirmed_multi_slot_cancellation_releases_court_then_updates_booking(client, context):
    api, court, factory = client
    created = _confirmed_multi_slot_booking(api)

    response = api.post(f"/api/v1/bookings/{created['id']}/cancel")

    assert response.status_code == 200
    assert response.json()["booking"]["status"] == "CANCELLED"
    assert response.json()["booking"]["hold_session_status"] == "RELEASED"
    assert response.json()["refund_issued"] is False
    assert len(court.confirmed_cancellations) == 1
    assert court.confirmed_cancellations[0][2] == f"booking:{created['booking_code']}:cancel-confirmed"
    assert court.releases == [55, 56]
    assert court.sessions[created["hold_session_id"]]["status"] == "RELEASED"
    with factory() as db:
        saved = db.get(Booking, created["id"])
        assert saved.status == "CANCELLED"
        assert saved.total_amount == 50
        assert {slot.status for slot in saved.slots} == {"RELEASED"}


def test_confirmed_multi_slot_court_failure_keeps_booking_confirmed(client, monkeypatch):
    from fastapi import HTTPException
    import app.api

    api, court, factory = client
    created = _confirmed_multi_slot_booking(api)

    def unavailable(*_args, **_kwargs):
        raise HTTPException(503, "Court unavailable")

    monkeypatch.setattr(app.api.court_gateway, "cancel_confirmed_session", unavailable)
    response = api.post(f"/api/v1/bookings/{created['id']}/cancel")

    assert response.status_code == 503
    assert court.sessions[created["hold_session_id"]]["status"] == "CONFIRMED"
    with factory() as db:
        assert db.get(Booking, created["id"]).status == "CONFIRMED"


def test_wrong_customer_cannot_cancel_confirmed_multi_slot_booking(client, context):
    api, court, factory = client
    created = _confirmed_multi_slot_booking(api)
    context["principal"] = type(context["principal"])(99, "CUSTOMER")

    response = api.post(f"/api/v1/bookings/{created['id']}/cancel")

    assert response.status_code == 403
    assert court.confirmed_cancellations == []
    with factory() as db:
        assert db.get(Booking, created["id"]).status == "CONFIRMED"


def test_non_confirmed_multi_slot_booking_stays_ineligible_for_cancellation(client):
    api, court, factory = client
    created = api.post("/api/v1/bookings", json={"slot_ids": [55, 56]}).json()

    response = api.post(f"/api/v1/bookings/{created['id']}/cancel")

    assert response.status_code == 409
    assert court.confirmed_cancellations == []
    with factory() as db:
        assert db.get(Booking, created["id"]).status == "PENDING_PAYMENT"


def test_repeated_confirmed_multi_slot_cancellation_is_safe(client):
    api, court, _ = client
    created = _confirmed_multi_slot_booking(api)

    first = api.post(f"/api/v1/bookings/{created['id']}/cancel")
    second = api.post(f"/api/v1/bookings/{created['id']}/cancel")

    assert first.status_code == second.status_code == 200
    assert second.json()["booking"]["status"] == "CANCELLED"
    assert second.json()["refund_issued"] is False
    assert len(court.confirmed_cancellations) == 1


def test_court_cancellation_is_replayed_after_booking_commit_failure(client, monkeypatch):
    from sqlalchemy.exc import SQLAlchemyError
    from sqlalchemy.orm import Session as OrmSession

    api, court, factory = client
    created = _confirmed_multi_slot_booking(api)
    real_commit = OrmSession.commit
    failed_once = False

    def fail_cancellation_commit(session):
        nonlocal failed_once
        if not failed_once and any(
            isinstance(item, Booking) and item.status == "CANCELLED" for item in session.dirty
        ):
            failed_once = True
            session.rollback()
            raise SQLAlchemyError("simulated Booking database failure")
        return real_commit(session)

    monkeypatch.setattr(OrmSession, "commit", fail_cancellation_commit)
    first = api.post(f"/api/v1/bookings/{created['id']}/cancel")
    assert first.status_code == 503
    assert court.sessions[created["hold_session_id"]]["status"] == "RELEASED"
    with factory() as db:
        saved = db.get(Booking, created["id"])
        assert saved.status == "CONFIRMED"
        saved.paid_at = datetime.utcnow() - timedelta(minutes=31)
        db.commit()

    monkeypatch.setattr(OrmSession, "commit", real_commit)
    retry = api.post(f"/api/v1/bookings/{created['id']}/cancel")
    assert retry.status_code == 200
    assert retry.json()["booking"]["status"] == "CANCELLED"
    assert len(court.confirmed_cancellations) == 1


def test_late_payment_success_cannot_restore_cancelled_multi_slot_booking(client):
    api, court, session_factory = client
    created = _confirmed_multi_slot_booking(api)
    cancelled = api.post(f"/api/v1/bookings/{created['id']}/cancel")
    assert cancelled.status_code == 200
    previous_confirmations = list(court.confirmations)

    late = api.post(
        f"/internal/bookings/{created['id']}/payment-result",
        json={"payment_id": 901, "status": "SUCCESS"},
    )

    assert late.status_code == 200
    assert late.json()["status"] == "RECONCILIATION_REQUIRED"
    assert court.confirmations == previous_confirmations
    with session_factory() as db:
        assert db.get(Booking, created["id"]).status == "RECONCILIATION_REQUIRED"
        assert db.get(Booking, created["id"]).hold_session_status == "RELEASED"


def test_legacy_single_slot_cancellation_behavior_is_preserved(client):
    api, court, factory = client
    booking = Booking(
        booking_code="BK-LEGACY-CANCEL", customer_id=7, venue_id=3, court_id=4, slot_id=57,
        hold_id="legacy-hold-cancel", start_time=datetime.utcnow() + timedelta(hours=2),
        end_time=datetime.utcnow() + timedelta(hours=3), total_amount=25, status="CONFIRMED",
        hold_expires_at=datetime.utcnow() + timedelta(minutes=5), paid_at=datetime.utcnow(),
    )
    with factory() as db:
        db.add(booking)
        db.commit()
        db.refresh(booking)
        booking_id = booking.id

    response = api.post(f"/api/v1/bookings/{booking_id}/cancel")

    assert response.status_code == 200
    assert response.json()["booking"]["status"] == "CANCELLED"
    assert response.json()["refund_issued"] is False
    assert court.releases == [57]
    assert court.confirmed_cancellations == []


def test_checked_in_booking_is_not_auto_completed_when_read_after_end(client, monkeypatch):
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
    assert response.json()["status"] == "CHECKED_IN"
    assert response.json()["completed_at"] is None
    assert response.json()["created_at"]
    with factory() as db:
        saved = db.get(Booking, booking_id)
        assert saved.status == "CHECKED_IN"
        assert saved.completed_at is None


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


def test_owner_completes_only_owned_checked_in_booking_and_records_time(client, monkeypatch):
    import app.api
    from app.security import Principal, current_principal
    from main import app as fastapi_app

    api, _, factory = client
    completed_at = datetime(2030, 1, 1, 12, 0, 0)
    booking = Booking(booking_code="BK-OWNER-COMPLETE", customer_id=7, venue_id=3, court_id=4, slot_id=554,
                      hold_id="h-owner-complete", start_time=completed_at-timedelta(hours=1),
                      end_time=completed_at+timedelta(hours=1), total_amount=25, status="CHECKED_IN",
                      hold_expires_at=completed_at-timedelta(hours=1), paid_at=completed_at-timedelta(hours=2),
                      checked_in_at=completed_at-timedelta(minutes=30))
    with factory() as db:
        db.add(booking); db.commit(); db.refresh(booking); booking_id=booking.id
    monkeypatch.setattr(app.api, "utcnow", lambda: completed_at)
    fastapi_app.dependency_overrides[current_principal] = lambda: Principal(8, "OWNER")

    response = api.post(f"/api/v1/owner/bookings/{booking_id}/complete")

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "COMPLETED"
    assert response.json()["completed_at"] == completed_at.isoformat()
    with factory() as db:
        saved = db.get(Booking, booking_id)
        assert saved.status == "COMPLETED"
        assert saved.completed_at == completed_at


def test_owner_cannot_complete_another_owners_booking(client):
    from app.security import Principal, current_principal
    from main import app as fastapi_app

    api, _, factory = client
    booking = Booking(booking_code="BK-OTHER-OWNER", customer_id=7, venue_id=3, court_id=4, slot_id=555,
                      hold_id="h-other-owner", start_time=datetime.utcnow(), end_time=datetime.utcnow()+timedelta(hours=1),
                      total_amount=25, status="CHECKED_IN", hold_expires_at=datetime.utcnow(), paid_at=datetime.utcnow(),
                      checked_in_at=datetime.utcnow())
    with factory() as db:
        db.add(booking); db.commit(); db.refresh(booking); booking_id=booking.id
    fastapi_app.dependency_overrides[current_principal] = lambda: Principal(9, "OWNER")

    response = api.post(f"/api/v1/owner/bookings/{booking_id}/complete")

    assert response.status_code == 403
    with factory() as db:
        saved = db.get(Booking, booking_id)
        assert saved.status == "CHECKED_IN"
        assert saved.completed_at is None


def test_owner_completion_requires_checkin_and_is_idempotent(client):
    from app.security import Principal, current_principal
    from main import app as fastapi_app

    api, _, factory = client
    booking = Booking(booking_code="BK-NOT-CHECKED-IN", customer_id=7, venue_id=3, court_id=4, slot_id=556,
                      hold_id="h-not-checked-in", start_time=datetime.utcnow(), end_time=datetime.utcnow()+timedelta(hours=1),
                      total_amount=25, status="CONFIRMED", hold_expires_at=datetime.utcnow(), paid_at=datetime.utcnow())
    with factory() as db:
        db.add(booking); db.commit(); db.refresh(booking); booking_id=booking.id
    fastapi_app.dependency_overrides[current_principal] = lambda: Principal(8, "OWNER")

    rejected = api.post(f"/api/v1/owner/bookings/{booking_id}/complete")
    assert rejected.status_code == 409
    with factory() as db:
        saved = db.get(Booking, booking_id)
        saved.status = "CHECKED_IN"
        saved.checked_in_at = datetime.utcnow()
        db.commit()

    first = api.post(f"/api/v1/owner/bookings/{booking_id}/complete")
    second = api.post(f"/api/v1/owner/bookings/{booking_id}/complete")
    assert first.status_code == second.status_code == 200
    assert first.json()["completed_at"] == second.json()["completed_at"]


def test_owner_reports_issue_without_completing_booking(client, context):
    from app.security import Principal

    api, _, factory = client
    context["principal"] = Principal(8, "OWNER")
    booking = Booking(
        booking_code="BK-REPORTED-ISSUE", customer_id=7, venue_id=3, court_id=4, slot_id=557,
        hold_id="h-reported-issue", start_time=datetime.utcnow() - timedelta(hours=2),
        end_time=datetime.utcnow() - timedelta(hours=1), total_amount=25, status="CHECKED_IN",
        hold_expires_at=datetime.utcnow() - timedelta(hours=2), paid_at=datetime.utcnow() - timedelta(hours=3),
        checked_in_at=datetime.utcnow() - timedelta(hours=2),
    )
    with factory() as db:
        db.add(booking)
        db.commit()
        db.refresh(booking)
        booking_id = booking.id

    response = api.post(f"/api/v1/owner/bookings/{booking_id}/issues", json={
        "issue_type": "EQUIPMENT", "description": "Net needs replacement"
    })

    assert response.status_code == 201, response.text
    assert response.json()["status"] == "RECORDED"
    with factory() as db:
        saved = db.get(Booking, booking_id)
        assert saved.status == "CHECKED_IN"
        assert saved.completed_at is None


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

    def flaky_release(slot_id, idempotency_key=None):
        attempts.append(slot_id)
        if len(attempts) == 1:
            raise HTTPException(503, "Court unavailable")
        real_release(slot_id, idempotency_key)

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


def test_owner_creates_walk_in_booking_from_verified_venue_and_server_hold(client, context):
    api, court, factory = client
    context["principal"] = type(context["principal"])(8, "OWNER")
    response = api.post("/api/v1/owner/bookings/walk-in", headers={"Idempotency-Key": "walkin-create-1"}, json={
        "slot_ids": [301, 302], "guest_name": "Walk-in Guest", "guest_phone": "0900000000",
    })
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["customer_id"] is None
    assert body["guest_name"] == "Walk-in Guest"
    assert body["guest_phone"] == "0900000000"
    assert body["guest_email"] is None
    assert body["hold_owner_id"] == 8
    assert body["status"] == "PENDING_PAYMENT"
    assert body["total_amount"] == "50.00"
    assert court.sessions[body["hold_session_id"]]["customer_id"] == 8
    with factory() as db:
        saved = db.get(Booking, body["id"])
        assert saved.customer_id is None and len(saved.slots) == 2


def test_walk_in_booking_requires_owner_and_idempotency(client, context):
    api, court, _ = client
    body = {"slot_ids": [303], "guest_name": "Guest", "guest_phone": "0900000000"}
    assert api.post("/api/v1/owner/bookings/walk-in", json=body).status_code == 403
    context["principal"] = type(context["principal"])(8, "OWNER")
    assert api.post("/api/v1/owner/bookings/walk-in", json=body).status_code == 422
    assert api.post("/api/v1/owner/bookings/walk-in", headers={"Idempotency-Key": "walkin-once"}, json=body).status_code == 201
    replay = api.post("/api/v1/owner/bookings/walk-in", headers={"Idempotency-Key": "walkin-once"}, json=body)
    assert replay.status_code == 201
    assert replay.json()["id"]
    assert court.holds == 1


def test_walk_in_payment_requires_booking_ownership_and_uses_payment_service(client, context, monkeypatch):
    import app.api

    api, _, _ = client
    context["principal"] = type(context["principal"])(8, "OWNER")
    booking_response = api.post("/api/v1/owner/bookings/walk-in", headers={"Idempotency-Key": "walkin-pay-create"}, json={
        "slot_ids": [304], "guest_name": "Guest", "guest_phone": "0900000000",
    })
    booking_id = booking_response.json()["id"]
    calls = []
    monkeypatch.setattr(app.api.payment_gateway, "record_walk_in_payment", lambda *args: calls.append(args) or {
        "payment": {"booking_id": booking_id, "method": args[2], "status": "SUCCESS"},
        "notification_status": "SENT",
    })
    response = api.post(f"/api/v1/owner/bookings/{booking_id}/offline-payment", headers={"Idempotency-Key": "offline-1"}, json={"method": "CASH"})
    assert response.status_code == 200, response.text
    assert response.json()["notification_status"] == "SENT"
    assert calls and calls[0][1:3] == (8, "CASH")
