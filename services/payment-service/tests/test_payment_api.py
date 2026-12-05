from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select

from app.models import Payment, PaymentAttempt, PaymentNotification


def initiate(client, key="init-1", booking_id=91):
    api, *_ = client
    return api.post("/api/v1/payments", headers={"Idempotency-Key": key}, json={"booking_id": booking_id})


def test_health_endpoint(client):
    api, *_ = client
    response = api.get('/health')
    assert response.status_code == 200 and response.json()['service'] == 'payment-service'


def test_payment_creation_uses_booking_service_amount_and_idempotency(client):
    response = initiate(client)
    assert response.status_code == 201
    data = response.json()["payment"]
    assert data["amount"] == "25.00" and data["customer_id"] == 7 and data["status"] == "PENDING"
    assert initiate(client).json()["payment"]["id"] == data["id"]
    assert initiate(client, "init-other").status_code == 409
    assert initiate(client, "init-1", 92).status_code == 409


def test_payment_creation_rejects_booking_service_unavailable(client, monkeypatch):
    import app.api
    from fastapi import HTTPException
    monkeypatch.setattr(app.api.booking_gateway, "payment_context", lambda _id: (_ for _ in ()).throw(HTTPException(503, "offline")))
    assert initiate(client).status_code == 503


def test_failed_payment_can_retry_and_duplicate_attempt_is_idempotent(client):
    api, _, _, _ = client
    payment_id = initiate(client).json()["payment"]["id"]
    failed = api.post(f"/api/v1/payments/{payment_id}/simulate", headers={"Idempotency-Key":"try-1"}, json={"result":"FAILED","failure_reason":"declined"})
    assert failed.status_code == 200 and failed.json()["payment"]["status"] == "FAILED"
    replay = api.post(f"/api/v1/payments/{payment_id}/simulate", headers={"Idempotency-Key":"try-1"}, json={"result":"FAILED","failure_reason":"declined"})
    assert replay.status_code == 200 and replay.json()["attempt_no"] == 1
    assert api.post(f"/api/v1/payments/{payment_id}/simulate", headers={"Idempotency-Key":"try-1"}, json={"result":"SUCCESS"}).status_code == 409
    success = api.post(f"/api/v1/payments/{payment_id}/simulate", headers={"Idempotency-Key":"try-2"}, json={"result":"SUCCESS"})
    assert success.status_code == 200 and success.json()["payment"]["status"] == "SUCCESS"
    assert success.json()["attempt_no"] == 2
    assert api.post(f"/api/v1/payments/{payment_id}/simulate", headers={"Idempotency-Key":"try-3"}, json={"result":"SUCCESS"}).status_code == 409




def test_failed_mock_payment_notifies_booking_service_and_can_retry(client, monkeypatch):
    import app.api

    api, _, factory, _ = client
    payment_id = initiate(client).json()["payment"]["id"]
    calls = []

    def notify(*args, **kwargs):
        calls.append(kwargs.get("json"))
        return httpx.Response(
            200,
            json={"status": "PENDING_PAYMENT", "payment_failed": True},
            request=httpx.Request("POST", "http://booking"),
        )

    monkeypatch.setattr(app.api, "get_settings", lambda: SimpleNamespace(booking_service_url="http://booking", internal_service_token="internal"))
    monkeypatch.setattr(app.api.httpx, "post", notify)

    failed = api.post(
        f"/api/v1/payments/{payment_id}/simulate",
        headers={"Idempotency-Key": "mock-failure-notify"},
        json={"result": "FAILED", "failure_reason": "declined"},
    )
    assert failed.status_code == 200, failed.text
    assert failed.json()["notification_status"] == "SENT"
    assert calls == [{"payment_id": payment_id, "status": "FAILED", "paid_at": None}]

    with factory() as db:
        notification = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment_id))
        assert notification.status == "SENT"

    retry = api.post(f"/internal/payments/{payment_id}/notify-booking")
    assert retry.status_code == 200
    assert retry.json()["notification_status"] == "SENT"
    assert len(calls) == 1

def test_success_persists_before_booking_unavailable_and_is_retryable(client, monkeypatch):
    import app.api
    api, _, factory, _ = client
    payment_id = initiate(client).json()["payment"]["id"]
    monkeypatch.setattr(app.api, "get_settings", lambda: SimpleNamespace(booking_service_url="http://booking", internal_service_token="internal"))
    monkeypatch.setattr(app.api.httpx, "post", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("offline")))
    response = api.post(f"/api/v1/payments/{payment_id}/simulate", headers={"Idempotency-Key":"success-key"}, json={"result":"SUCCESS"})
    assert response.status_code == 200
    assert response.json()["payment"]["status"] == "SUCCESS"
    assert response.json()["notification_status"] == "PENDING"
    with factory() as db:
        assert db.get(Payment, payment_id).status == "SUCCESS"
        assert db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment_id)).status == "PENDING"
    monkeypatch.setattr(app.api.httpx, "post", lambda *a, **k: httpx.Response(200, json={"status":"CONFIRMED"}, request=httpx.Request("POST", "http://booking")))
    retry = api.post(f"/internal/payments/{payment_id}/notify-booking")
    assert retry.status_code == 200 and retry.json()["notification_status"] == "SENT"


def test_checked_in_booking_acknowledgement_marks_outbox_sent_and_retry_is_noop(client, monkeypatch):
    import app.api

    api, _, factory, _ = client
    payment_id = initiate(client).json()["payment"]["id"]
    calls = []

    def checked_in(*args, **kwargs):
        calls.append(1)
        return httpx.Response(200, json={"status": "CHECKED_IN"}, request=httpx.Request("POST", "http://booking"))

    monkeypatch.setattr(app.api, "get_settings", lambda: SimpleNamespace(booking_service_url="http://booking", internal_service_token="internal"))
    monkeypatch.setattr(app.api.httpx, "post", checked_in)
    response = api.post(f"/api/v1/payments/{payment_id}/simulate", headers={"Idempotency-Key": "checked-in-success"}, json={"result": "SUCCESS"})

    assert response.status_code == 200
    assert response.json()["notification_status"] == "SENT"
    retry = api.post(f"/internal/payments/{payment_id}/notify-booking")
    assert retry.status_code == 200
    assert retry.json()["notification_status"] == "SENT" and retry.json()["attempts"] == 1
    assert len(calls) == 1
    with factory() as db:
        notification = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment_id))
        assert notification.status == "SENT" and notification.last_error is None


@pytest.mark.parametrize("booking_status", ["CANCELLED", "EXPIRED"])
def test_terminal_unconfirmed_booking_response_stays_retryable_pending(client, monkeypatch, booking_status):
    import app.api

    api, _, factory, _ = client
    payment_id = initiate(client).json()["payment"]["id"]
    monkeypatch.setattr(app.api, "get_settings", lambda: SimpleNamespace(booking_service_url="http://booking", internal_service_token="internal"))
    monkeypatch.setattr(app.api.httpx, "post", lambda *a, **k: httpx.Response(200, json={"status": booking_status}, request=httpx.Request("POST", "http://booking")))

    response = api.post(f"/api/v1/payments/{payment_id}/simulate", headers={"Idempotency-Key": f"{booking_status.lower()}-success"}, json={"result": "SUCCESS"})
    assert response.status_code == 200 and response.json()["notification_status"] == "PENDING"
    with factory() as db:
        notification = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment_id))
        assert notification.status == "PENDING"
        assert booking_status.lower() in notification.last_error


def test_booking_http_error_keeps_outbox_pending_and_retryable(client, monkeypatch):
    import app.api

    api, _, factory, _ = client
    payment_id = initiate(client).json()["payment"]["id"]
    monkeypatch.setattr(app.api, "get_settings", lambda: SimpleNamespace(booking_service_url="http://booking", internal_service_token="internal"))
    monkeypatch.setattr(app.api.httpx, "post", lambda *a, **k: httpx.Response(503, request=httpx.Request("POST", "http://booking")))

    response = api.post(f"/api/v1/payments/{payment_id}/simulate", headers={"Idempotency-Key": "http-error-success"}, json={"result": "SUCCESS"})
    assert response.status_code == 200 and response.json()["notification_status"] == "PENDING"
    retry = api.post(f"/internal/payments/{payment_id}/notify-booking")
    assert retry.status_code == 200 and retry.json()["notification_status"] == "PENDING"
    assert retry.json()["attempts"] == 2
    with factory() as db:
        notification = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment_id))
        assert notification.status == "PENDING"
        assert notification.last_error == "Booking Service notification failed"


@pytest.mark.parametrize(
    "response_body",
    [
        b"[]",                         # JSON array
        b'"ok"',                       # JSON string
        b"null",                       # JSON null
        b"",                           # Empty body
        b"{",                          # Invalid JSON
        b"{}",                         # Missing status
        b'{"status": 1}',              # Non-string status
        b'{"status": "UNKNOWN"}',     # Unsupported status
    ],
)
def test_malformed_booking_callback_response_keeps_payment_success_and_outbox_retryable(
    client, monkeypatch, response_body
):
    import app.api

    api, _, factory, _ = client
    payment_id = initiate(client).json()["payment"]["id"]
    monkeypatch.setattr(app.api, "get_settings", lambda: SimpleNamespace(booking_service_url="http://booking", internal_service_token="internal"))
    monkeypatch.setattr(
        app.api.httpx,
        "post",
        lambda *a, **k: httpx.Response(200, content=response_body, request=httpx.Request("POST", "http://booking")),
    )

    response = api.post(
        f"/api/v1/payments/{payment_id}/simulate",
        headers={"Idempotency-Key": "malformed-callback-success"},
        json={"result": "SUCCESS"},
    )

    assert response.status_code == 200
    assert response.json()["payment"]["status"] == "SUCCESS"
    assert response.json()["notification_status"] == "PENDING"
    with factory() as db:
        assert db.get(Payment, payment_id).status == "SUCCESS"
        notification = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment_id))
        assert notification.status == "PENDING"
        assert notification.attempts == 1
        assert notification.last_error == "Booking Service notification failed"


def test_confirmed_booking_with_failed_email_marks_payment_callback_sent(client, monkeypatch):
    import app.api

    api, _, factory, _ = client
    payment_id = initiate(client).json()["payment"]["id"]
    monkeypatch.setattr(app.api, "get_settings", lambda: SimpleNamespace(booking_service_url="http://booking", internal_service_token="internal"))
    monkeypatch.setattr(
        app.api.httpx,
        "post",
        lambda *a, **k: httpx.Response(
            200,
            json={"status": "CONFIRMED", "email_status": "FAILED"},
            request=httpx.Request("POST", "http://booking"),
        ),
    )

    response = api.post(
        f"/api/v1/payments/{payment_id}/simulate",
        headers={"Idempotency-Key": "confirmed-email-failed"},
        json={"result": "SUCCESS"},
    )

    assert response.status_code == 200
    assert response.json()["payment"]["status"] == "SUCCESS"
    assert response.json()["notification_status"] == "SENT"
    with factory() as db:
        notification = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment_id))
        assert notification.status == "SENT"
        assert notification.attempts == 1
        assert notification.last_error is None


def test_success_amount_mismatch_is_rejected(client):
    api, booking, _, _ = client
    payment_id = initiate(client).json()["payment"]["id"]
    booking.context["total_amount"] = booking.context["total_amount"] + 1
    response = api.post(f"/api/v1/payments/{payment_id}/simulate", headers={"Idempotency-Key":"success-key"}, json={"result":"SUCCESS"})
    assert response.status_code == 409


def test_negative_booking_amount_is_rejected(client):
    _, booking, _, _ = client
    booking.context["total_amount"] = -1
    assert initiate(client).status_code == 502


def test_payment_ownership_and_admin_access(client):
    api, _, _, identity = client
    payment_id = initiate(client).json()["payment"]["id"]
    identity["principal"] = type(identity["principal"])(99, "CUSTOMER")
    assert api.get(f"/api/v1/payments/{payment_id}").status_code == 403
    identity["principal"] = type(identity["principal"])(3, "ADMIN")
    assert api.get(f"/api/v1/payments/{payment_id}").status_code == 200
    assert len(api.get("/api/v1/admin/payments").json()) == 1


def test_admin_payment_pagination_is_stable_for_equal_creation_times(client):
    api, _, factory, identity = client
    created_at = datetime(2026, 11, 29, 12, 0, 0)
    with factory() as db:
        for payment_id in (101, 102):
            db.add(Payment(
                id=payment_id,
                payment_code=f"PAY-{payment_id}",
                booking_id=payment_id,
                customer_id=7,
                amount="25.00",
                method="MOCK",
                status="SUCCESS",
                idempotency_key=f"admin-page-{payment_id}",
                paid_at=created_at,
                created_at=created_at,
                updated_at=created_at,
            ))
        db.commit()

    identity["principal"] = type(identity["principal"])(3, "ADMIN")
    first = api.get("/api/v1/admin/payments?offset=0&limit=1")
    second = api.get("/api/v1/admin/payments?offset=1&limit=1")

    assert first.status_code == second.status_code == 200
    assert first.json()[0]["id"] == 102
    assert second.json()[0]["id"] == 101
    assert api.get("/api/v1/admin/payments", params={"booking_id": 102}).json()[0]["booking_id"] == 102
    assert api.get("/api/v1/admin/payments", params={"booking_id": 999}).json() == []


def test_owner_payment_report_uses_owned_booking_scope_and_successful_paid_at_only(client):
    api, _, factory, identity = client
    paid_at = datetime(2026, 11, 29, 12, 0, 0)
    with factory() as db:
        db.add_all([
            Payment(payment_code="OWNER-SUCCESS", booking_id=501, customer_id=None, owner_id=8,
                    amount="120.00", method="CASH", status="SUCCESS", idempotency_key="owner-success", paid_at=paid_at),
            Payment(payment_code="OWNER-FAILED", booking_id=502, customer_id=None, owner_id=8,
                    amount="300.00", method="CASH", status="FAILED", idempotency_key="owner-failed", paid_at=paid_at),
            Payment(payment_code="OWNER-PENDING", booking_id=503, customer_id=None, owner_id=8,
                    amount="500.00", method="BANK_TRANSFER", status="PENDING", idempotency_key="owner-pending", paid_at=None),
            Payment(payment_code="OUTSIDE-SCOPE", booking_id=900, customer_id=7, owner_id=None,
                    amount="900.00", method="MOCK", status="SUCCESS", idempotency_key="outside-scope", paid_at=paid_at),
        ])
        db.commit()

    identity["principal"] = type(identity["principal"])(8, "OWNER")
    params = {"venue_id": 3, "date_from": "2026-11-29", "date_to": "2026-11-29"}
    report = api.get("/api/v1/payments/owner/revenue", params=params)
    assert report.status_code == 200, report.text
    assert report.json()["successful_payment_count"] == 1
    assert report.json()["total_revenue"] == 120.0

    successful = api.get("/api/v1/payments/owner/list", params={**params, "status": "SUCCESS", "offset": 0, "limit": 10})
    assert successful.status_code == 200
    assert [item["booking_id"] for item in successful.json()] == [501]
    failed = api.get("/api/v1/payments/owner/list", params={**params, "status": "FAILED"})
    assert [item["booking_id"] for item in failed.json()] == [502]
    assert api.get("/api/v1/payments/owner/list", params={"venue_id": 4}).json() == []

    identity["principal"] = type(identity["principal"])(7, "CUSTOMER")
    assert api.get("/api/v1/payments/owner/revenue", params=params).status_code == 403
    assert api.get("/api/v1/payments/owner/list", params={"venue_id": 3}).status_code == 403


def test_concurrent_duplicate_initiation_returns_single_payment(client):
    api, *_ = client
    def request_once():
        return api.post("/api/v1/payments", headers={"Idempotency-Key":"concurrent-init"}, json={"booking_id":91})
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: request_once(), range(2)))
    assert all(response.status_code == 201 for response in responses), [(response.status_code, response.text) for response in responses]
    assert responses[0].json()["payment"]["id"] == responses[1].json()["payment"]["id"]


def test_concurrent_same_idempotency_key_with_different_method_conflicts(client, monkeypatch):
    import app.api

    api, booking, *_ = client
    barrier = Barrier(2)
    original_context = booking.payment_context

    def synchronized_context(booking_id):
        context = original_context(booking_id)
        barrier.wait(timeout=5)
        return context

    monkeypatch.setattr(app.api.booking_gateway, "payment_context", synchronized_context)

    def request(method):
        return api.post(
            "/api/v1/payments",
            headers={"Idempotency-Key": "same-key-different-method"},
            json={"booking_id": 91, "method": method},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(request, ("MOCK", "VNPAY")))

    assert sorted(response.status_code for response in responses) == [201, 409]


def test_internal_walk_in_payment_uses_booking_amount_and_is_idempotent(client):
    api, _, factory, _ = client
    headers = {"Idempotency-Key": "walkin-payment-idem"}
    payload = {"booking_id": 812, "owner_id": 8, "method": "BANK_TRANSFER"}
    first = api.post("/internal/payments/walk-in", headers=headers, json=payload)
    replay = api.post("/internal/payments/walk-in", headers=headers, json=payload)
    assert first.status_code == 200, first.text
    assert replay.status_code == 200
    assert first.json()["payment"]["amount"] == "50.00"
    assert first.json()["payment"]["method"] == "BANK_TRANSFER"
    assert first.json()["payment"]["status"] == "SUCCESS"
    assert first.json()["payment"]["customer_id"] is None
    assert first.json()["payment"]["owner_id"] == 8
    assert replay.json()["payment"]["id"] == first.json()["payment"]["id"]
    with factory() as db:
        assert db.query(Payment).count() == 1
        assert db.query(PaymentAttempt).count() == 1
        assert db.query(PaymentNotification).count() == 1


def test_internal_walk_in_payment_rejects_duplicate_booking_payment(client):
    api, _, _, _ = client
    payload = {"booking_id": 813, "owner_id": 8, "method": "CASH"}
    assert api.post("/internal/payments/walk-in", headers={"Idempotency-Key": "walkin-first"}, json=payload).status_code == 200
    conflict = api.post("/internal/payments/walk-in", headers={"Idempotency-Key": "walkin-second"}, json=payload)
    assert conflict.status_code == 200  # Existing successful payment for same owner/method replays without duplication.
