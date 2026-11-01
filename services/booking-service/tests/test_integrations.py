from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace

import app.integrations as integrations


def test_court_hold_parses_expiry_and_amount(monkeypatch):
    expires_at = "2026-11-01T12:00:00"
    response_data = {
        "hold_id": "hold-test-1",
        "venue_id": 3,
        "court_id": 4,
        "slot_id": 5,
        "start_time": "2026-11-01T13:00:00",
        "end_time": "2026-11-01T14:00:00",
        "total_amount": "250000.00",
        "hold_expires_at": expires_at,
        "court_name": "Court 4",
    }

    class Response:
        content = b"{}"

        def raise_for_status(self):
            return None

        def json(self):
            return response_data

    monkeypatch.setattr(
        integrations,
        "get_settings",
        lambda: SimpleNamespace(court_service_url="http://court.test"),
    )
    monkeypatch.setattr(integrations.httpx, "request", lambda *args, **kwargs: Response())

    result = integrations.CourtGateway().hold(slot_id=5, customer_id=7)

    assert result["hold_expires_at"] == datetime.fromisoformat(expires_at)
    assert result["total_amount"] == Decimal("250000.00")
    assert result["slot_id"] == 5
    assert result["court_name"] == "Court 4"
