from datetime import datetime

from app.models import Payment, PaymentAttempt


def test_customer_can_lookup_own_payment_by_booking_without_gateway_secrets(client):
    api, _, factory, _ = client
    payment_id = api.post("/api/v1/payments", headers={"Idempotency-Key": "lookup-init"}, json={"booking_id": 91}).json()["payment"]["id"]
    with factory() as db:
        db.add(PaymentAttempt(payment_id=payment_id, attempt_no=1, idempotency_key="lookup-attempt", result="FAILED",
                              failure_reason="private failure", gateway_txn_ref="private-ref", gateway_transaction_no="private-number",
                              gateway_response_code="05", gateway_transaction_status="02", attempted_at=datetime.utcnow()))
        db.commit()
    response = api.get("/api/v1/payments/by-booking/91")
    assert response.status_code == 200
    data = response.json()
    assert data["booking_id"] == 91 and data["amount"] == "25.00"
    assert data["attempts"] == [{"attempt_no": 1, "result": "FAILED", "attempted_at": data["attempts"][0]["attempted_at"]}]
    assert "gateway_txn_ref" not in response.text and "failure_reason" not in response.text
    assert "idempotency_key" not in response.text


def test_payment_lookup_hides_other_customer_and_is_customer_only(client):
    api, _, _, identity = client
    api.post("/api/v1/payments", headers={"Idempotency-Key": "lookup-owner"}, json={"booking_id": 91})
    identity["principal"] = type(identity["principal"])(99, "CUSTOMER")
    assert api.get("/api/v1/payments/by-booking/91").status_code == 404
    identity["principal"] = type(identity["principal"])(1, "OWNER")
    assert api.get("/api/v1/payments/by-booking/91").status_code == 403
    identity["principal"] = type(identity["principal"])(7, "CUSTOMER")
    assert api.get("/api/v1/payments/by-booking/92").status_code == 404
