from datetime import datetime
from decimal import Decimal
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.config import Settings
from app.models import Payment, PaymentAttempt, PaymentNotification
from app.vnpay import build_payment_url, canonical_params, sign_params, verify_signature


def sandbox_settings() -> Settings:
    return Settings.model_validate({
        "VNPAY_TMN_CODE": "TESTCODE",
        "VNPAY_HASH_SECRET": "test-sandbox-secret",
        "VNPAY_PAYMENT_URL": "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html",
        "VNPAY_RETURN_URL": "https://merchant.test/api/v1/payments/vnpay/return",
        "VNPAY_IPN_URL": "https://merchant.test/api/v1/payments/vnpay/ipn",
        "VNPAY_FRONTEND_RETURN_URL": "http://localhost:5500/customer/booking-payment.html",
        "booking_service_url": "http://booking.test",
        "internal_service_token": "internal-test-token",
    })


def signed(settings, values):
    return {**values, "vnp_SecureHash": sign_params(values, settings.vnpay_hash_secret)}


def create_vnpay_payment(client):
    api, *_ = client
    return api.post("/api/v1/payments", headers={"Idempotency-Key":"vnpay-init"}, json={"booking_id":91,"method":"VNPAY"}).json()["payment"]


def create_attempt(client, payment_id, key="vnpay-attempt-1"):
    api, *_ = client
    return api.post(f"/api/v1/payments/{payment_id}/vnpay/create-url", headers={"Idempotency-Key":key})


def callback_query(settings, txn_ref, **overrides):
    values = {
        "vnp_TmnCode": settings.vnpay_tmn_code,
        "vnp_TxnRef": txn_ref,
        "vnp_Amount": "2500",
        "vnp_TransactionNo": "123456789",
        "vnp_ResponseCode": "00",
        "vnp_TransactionStatus": "00",
        "vnp_PayDate": "20261031103000",
        "vnp_BankCode": "NCB",
    }
    values.update(overrides)
    return signed(settings, values)


def test_payment_url_uses_pay_210_amount_and_hmac_sha512():
    settings = sandbox_settings()
    url = build_payment_url(payment_code="PY-ABC", txn_ref="PY-ABC-1-XYZ", amount=Decimal("25.00"),
                            client_ip="127.0.0.1", created_at=datetime(2026, 10, 31, 3, 0), settings=settings)
    params = parse_qs(urlparse(url).query)
    flat = {key: values[0] for key, values in params.items()}
    assert flat["vnp_Version"] == "2.1.0"
    assert flat["vnp_Command"] == "pay"
    assert flat["vnp_Amount"] == "2500"
    assert flat["vnp_TxnRef"] == "PY-ABC-1-XYZ"
    assert verify_signature(flat, settings.vnpay_hash_secret)
    assert len(flat["vnp_SecureHash"]) == 128


def test_checksum_changes_when_any_parameter_changes():
    settings = sandbox_settings()
    params = {"vnp_TmnCode":"TESTCODE", "vnp_Amount":"2500", "vnp_TxnRef":"t-1"}
    params["vnp_SecureHash"] = sign_params(params, settings.vnpay_hash_secret)
    assert verify_signature(params, settings.vnpay_hash_secret)
    params["vnp_Amount"] = "2501"
    assert not verify_signature(params, settings.vnpay_hash_secret)


def test_missing_vnpay_credentials_fail_closed(client, monkeypatch):
    import app.api
    monkeypatch.setattr(app.api, "get_settings", lambda: Settings.model_validate({
        "VNPAY_TMN_CODE": "", "VNPAY_HASH_SECRET": "", "VNPAY_PAYMENT_URL": "",
        "VNPAY_RETURN_URL": "", "VNPAY_IPN_URL": "",
    }))
    api, *_ = client
    payment = create_vnpay_payment(client)
    response = create_attempt(client, payment["id"])
    assert response.status_code == 503
    assert "payment URL" not in response.text.lower()


def test_vnpay_url_idempotency_reuses_pending_attempt(client, monkeypatch):
    import app.api
    settings = sandbox_settings()
    monkeypatch.setattr(app.api, "get_settings", lambda: settings)
    api, _, _, _ = client
    payment = create_vnpay_payment(client)
    first = create_attempt(client, payment["id"])
    assert first.status_code == 200
    second = create_attempt(client, payment["id"])
    assert second.status_code == 200 and second.json()["payment_url"] == first.json()["payment_url"]
    retry = create_attempt(client, payment["id"], "new-key")
    assert retry.status_code == 200
    assert retry.json()["txn_ref"] == first.json()["txn_ref"]
    assert retry.json()["payment_url"] == first.json()["payment_url"]
    assert first.json()["txn_ref"]


def test_mock_simulate_rejects_vnpay_payment(client):
    api, *_ = client
    payment = create_vnpay_payment(client)
    response = api.post(f"/api/v1/payments/{payment['id']}/simulate", headers={"Idempotency-Key":"mock-on-vnpay"}, json={"result":"SUCCESS"})
    assert response.status_code == 409


def test_invalid_checksum_and_unknown_reference_are_rejected(client, monkeypatch):
    import app.api
    settings = sandbox_settings()
    monkeypatch.setattr(app.api, "get_settings", lambda: settings)
    api, *_ = client
    payment = create_vnpay_payment(client)
    attempt = create_attempt(client, payment["id"]).json()
    bad = callback_query(settings, attempt["txn_ref"])
    bad["vnp_SecureHash"] = "0" * 128
    assert api.get("/api/v1/payments/vnpay/ipn", params=bad).json()["RspCode"] == "97"
    unknown = callback_query(settings, "unknown-txn")
    assert api.get("/api/v1/payments/vnpay/ipn", params=unknown).json()["RspCode"] == "01"
    assert api.get("/api/v1/payments/vnpay/ipn", params=callback_query(settings, attempt["txn_ref"], vnp_Amount="2501")).json()["RspCode"] == "04"


def test_success_and_duplicate_ipn_update_once_and_create_outbox(client, monkeypatch):
    import app.api
    settings = sandbox_settings()
    monkeypatch.setattr(app.api, "get_settings", lambda: settings)
    monkeypatch.setattr(app.api.httpx, "post", lambda *a, **k: httpx.Response(200, json={"status":"CONFIRMED"}, request=httpx.Request("POST", "http://booking")))
    api, _, factory, _ = client
    payment = create_vnpay_payment(client)
    attempt = create_attempt(client, payment["id"]).json()
    query = callback_query(settings, attempt["txn_ref"])
    assert api.get("/api/v1/payments/vnpay/ipn", params=query).json()["RspCode"] == "00"
    assert api.get("/api/v1/payments/vnpay/ipn", params=query).json()["RspCode"] == "02"
    with factory() as db:
        saved = db.get(Payment, payment["id"])
        row = db.scalar(select(PaymentAttempt).where(PaymentAttempt.gateway_txn_ref == attempt["txn_ref"]))
        outbox = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment["id"]))
        assert saved.status == "SUCCESS" and row.result == "SUCCESS"
        assert row.gateway_transaction_no == "123456789" and row.gateway_response_code == "00"
        assert outbox is not None and outbox.status == "SENT" and outbox.attempts == 1


def test_concurrent_duplicate_ipn_does_not_create_second_success(client, monkeypatch):
    import app.api
    settings = sandbox_settings()
    monkeypatch.setattr(app.api, "get_settings", lambda: settings)
    monkeypatch.setattr(app.api.httpx, "post", lambda *a, **k: httpx.Response(200, json={"status":"CONFIRMED"}, request=httpx.Request("POST", "http://booking")))
    api, _, factory, _ = client
    payment = create_vnpay_payment(client)
    attempt = create_attempt(client, payment["id"]).json()
    query = callback_query(settings, attempt["txn_ref"])
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: api.get("/api/v1/payments/vnpay/ipn", params=query), range(2)))
    assert all(response.status_code == 200 for response in responses)
    with factory() as db:
        assert db.get(Payment, payment["id"]).status == "SUCCESS"
        assert len(list(db.scalars(select(PaymentNotification).where(PaymentNotification.payment_id == payment["id"])))) == 1


def test_failed_ipn_can_retry_with_new_attempt(client, monkeypatch):
    import app.api
    settings = sandbox_settings()
    monkeypatch.setattr(app.api, "get_settings", lambda: settings)
    api, *_ = client
    payment = create_vnpay_payment(client)
    first = create_attempt(client, payment["id"]).json()
    failed = callback_query(settings, first["txn_ref"], vnp_ResponseCode="24", vnp_TransactionStatus="02")
    assert api.get("/api/v1/payments/vnpay/ipn", params=failed).json()["RspCode"] == "00"
    second = create_attempt(client, payment["id"], "vnpay-attempt-2")
    assert second.status_code == 200 and second.json()["attempt_no"] == 2
    assert second.json()["txn_ref"] != first["txn_ref"]


def test_return_url_is_display_only(client, monkeypatch):
    import app.api
    settings = sandbox_settings()
    settings.vnpay_frontend_return_url = ""
    monkeypatch.setattr(app.api, "get_settings", lambda: settings)
    api, _, factory, _ = client
    payment = create_vnpay_payment(client)
    attempt = create_attempt(client, payment["id"]).json()
    result = callback_query(settings, attempt["txn_ref"])
    assert api.get("/api/v1/payments/vnpay/return", params=result).status_code == 200
    with factory() as db:
        assert db.get(Payment, payment["id"]).status == "PENDING"
        assert db.get(PaymentAttempt, 1).result == "PENDING"


def test_verified_return_redirects_to_frontend_without_trusting_gateway_result(client, monkeypatch):
    import app.api
    settings = sandbox_settings()
    monkeypatch.setattr(app.api, "get_settings", lambda: settings)
    api, _, factory, _ = client
    payment = create_vnpay_payment(client)
    attempt = create_attempt(client, payment["id"]).json()
    result = callback_query(settings, attempt["txn_ref"], vnp_ResponseCode="24", vnp_TransactionStatus="02")
    response = api.get("/api/v1/payments/vnpay/return", params=result, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == f"http://localhost:5500/customer/booking-payment.html?booking_id={payment['booking_id']}&vnpay_return=1"
    with factory() as db:
        assert db.get(Payment, payment["id"]).status == "PENDING"
        assert db.get(PaymentAttempt, attempt["attempt_no"]).result == "PENDING"


def test_success_is_not_accepted_when_transaction_status_is_not_00(client, monkeypatch):
    import app.api
    settings = sandbox_settings()
    monkeypatch.setattr(app.api, "get_settings", lambda: settings)
    api, _, factory, _ = client
    payment = create_vnpay_payment(client)
    attempt = create_attempt(client, payment["id"]).json()
    query = callback_query(settings, attempt["txn_ref"], vnp_TransactionStatus="01")
    assert api.get("/api/v1/payments/vnpay/ipn", params=query).json()["RspCode"] == "00"
    with factory() as db:
        assert db.get(Payment, payment["id"]).status == "FAILED"
