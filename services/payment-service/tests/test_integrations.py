from types import SimpleNamespace

import app.integrations as integrations


def test_booking_gateway_sends_shared_internal_token(monkeypatch):
    calls = []

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"status": "PENDING_PAYMENT", "total_amount": "250000.00"}

    monkeypatch.setattr(
        integrations,
        "get_settings",
        lambda: SimpleNamespace(booking_service_url="http://booking-service:8003", internal_service_token="fake-shared-internal-token"),
    )
    monkeypatch.setattr(
        integrations.httpx,
        "get",
        lambda url, **kwargs: calls.append((url, kwargs)) or Response(),
    )

    result = integrations.BookingGateway().payment_context(7)

    assert str(result["total_amount"]) == "250000.00"
    assert calls[0][0] == "http://booking-service:8003/internal/bookings/7/payment-context"
    assert calls[0][1]["headers"] == {"X-Internal-Token": "fake-shared-internal-token"}
