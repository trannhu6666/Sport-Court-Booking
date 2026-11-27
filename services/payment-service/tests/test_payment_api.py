from concurrent.futures import ThreadPoolExecutor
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
