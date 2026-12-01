from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace

import app.integrations as integrations
import httpx
import pytest
from fastapi import HTTPException


def tv2_slot_response(slot_id=5, status="HOLD"):
    return {
        "slot_id": slot_id,
        "court_id": 4,
        "court_name": "Court 4",
        "venue_id": 3,
        "venue_name": "Venue 3",
        "owner_id": 8,
        "slot_date": "2026-11-01",
        "start_time": "13:00:00",
        "end_time": "14:00:00",
        "price_per_hour": "250000.00",
        "total_amount": "250000.00",
        "status": status,
        "hold_expires_at": "2026-11-01T12:10:00" if status == "HOLD" else None,
        "version": 1,
    }


class CourtResponse:
    def __init__(self, status_code=200, body=None):
        self.status_code = status_code
        self.body = body

    def json(self):
        return self.body


def setup_court(monkeypatch, response=None, error=None, token="internal-token"):
    monkeypatch.setattr(
        integrations,
        "get_settings",
        lambda: SimpleNamespace(
            court_service_url="http://court-service:8002/",
            internal_service_token=token,
        ),
    )
    calls = []

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        if error:
            raise error
        return response

    monkeypatch.setattr(integrations.httpx, "request", request)
    return calls


def test_court_hold_uses_tv2_contract_and_parses_slot_response(monkeypatch):
    calls = setup_court(
        monkeypatch, response=CourtResponse(body=tv2_slot_response())
    )

    result = integrations.CourtGateway().hold(slot_id=5)

    assert result["hold_expires_at"] == datetime.fromisoformat("2026-11-01T05:10:00")
    assert result["total_amount"] == Decimal("250000.00")
    assert result["slot_id"] == 5
    assert result["owner_id"] == 8
    assert result["court_name"] == "Court 4"
    assert result["start_time"] == datetime.fromisoformat("2026-11-01T06:00:00")
    method, url, kwargs = calls[0]
    assert method == "POST"
    assert url == "http://court-service:8002/internal/api/v1/slots/5/hold"
    assert kwargs["json"] == {"hold_minutes": 10}
    assert kwargs["headers"]["X-Internal-Token"] == "internal-token"
    assert kwargs["headers"]["Idempotency-Key"].startswith("legacy-")
    assert kwargs["timeout"] == 5


def test_court_hold_normalizes_offset_aware_expiry_without_shifting_twice(monkeypatch):
    body = tv2_slot_response()
    body["hold_expires_at"] = "2026-11-01T12:10:00+07:00"
    setup_court(monkeypatch, response=CourtResponse(body=body))

    result = integrations.CourtGateway().hold(slot_id=5)

    assert result["hold_expires_at"] == datetime.fromisoformat("2026-11-01T05:10:00")


def test_court_confirm_and_release_use_slot_id_and_validate_success(monkeypatch):
    responses = iter((
        CourtResponse(body=tv2_slot_response(status="CONFIRMED")),
        CourtResponse(body=tv2_slot_response(status="AVAILABLE")),
    ))
    calls = setup_court(monkeypatch, response=None)
    monkeypatch.setattr(
        integrations.httpx,
        "request",
        lambda method, url, **kwargs: calls.append((method, url, kwargs)) or next(responses),
    )

    gateway = integrations.CourtGateway()
    assert gateway.confirm(5) is True
    assert gateway.release(5) is None
    assert [(method, url) for method, url, _ in calls] == [
        ("POST", "http://court-service:8002/internal/api/v1/slots/5/confirm"),
        ("POST", "http://court-service:8002/internal/api/v1/slots/5/release"),
    ]
    assert all(kwargs["headers"]["X-Internal-Token"] == "internal-token" for _, _, kwargs in calls)
    assert all(kwargs["headers"]["Idempotency-Key"] for _, _, kwargs in calls)


@pytest.mark.parametrize(("status_code", "expected"), [(404, 404), (409, 409), (401, 503), (403, 503), (500, 503)])
def test_court_hold_maps_tv2_error_responses(monkeypatch, status_code, expected):
    setup_court(monkeypatch, response=CourtResponse(status_code=status_code, body={}))
    with pytest.raises(HTTPException) as exc:
        integrations.CourtGateway().hold(5)
    assert exc.value.status_code == expected


def test_court_missing_internal_token_fails_before_request(monkeypatch):
    calls = setup_court(monkeypatch, response=CourtResponse(body=tv2_slot_response()), token="")
    with pytest.raises(HTTPException) as exc:
        integrations.CourtGateway().hold(5)
    assert exc.value.status_code == 503
    assert calls == []


@pytest.mark.parametrize("error", [httpx.ConnectError("offline"), httpx.TimeoutException("timeout")])
def test_court_connection_and_timeout_fail_as_unavailable(monkeypatch, error):
    setup_court(monkeypatch, error=error)
    with pytest.raises(HTTPException) as exc:
        integrations.CourtGateway().hold(5)
    assert exc.value.status_code == 503


def test_confirm_and_release_do_not_claim_success_for_wrong_slot_status(monkeypatch):
    setup_court(monkeypatch, response=CourtResponse(body=tv2_slot_response(status="HOLD")))
    with pytest.raises(HTTPException) as confirm_error:
        integrations.CourtGateway().confirm(5)
    assert confirm_error.value.status_code == 502

    with pytest.raises(HTTPException) as release_error:
        integrations.CourtGateway().release(5)
    assert release_error.value.status_code == 502


@pytest.mark.parametrize("method", ["confirm", "release"])
def test_confirm_and_release_surface_court_failures(monkeypatch, method):
    setup_court(monkeypatch, response=CourtResponse(status_code=409, body={}))
    with pytest.raises(HTTPException) as exc:
        getattr(integrations.CourtGateway(), method)(5)
    assert exc.value.status_code == 409


@pytest.mark.parametrize("body", [None, [], {"slot_id": 5}])
def test_court_unexpected_response_format_is_rejected(monkeypatch, body):
    setup_court(monkeypatch, response=CourtResponse(body=body))
    with pytest.raises(HTTPException) as exc:
        integrations.CourtGateway().hold(5)
    assert exc.value.status_code == 502


class OwnershipResponse:
    def __init__(self, status_code=200, body=None):
        self.status_code = status_code
        self.body = body

    def json(self):
        return self.body


def ownership_body(is_owner):
    return {"venue_id": 23, "owner_id": 8, "is_owner": is_owner}


def setup_ownership(monkeypatch, token="configured-token", response=None, error=None):
    monkeypatch.setattr(
        integrations,
        "get_settings",
        lambda: SimpleNamespace(
            court_service_url="http://court.test/", internal_service_token=token
        ),
    )
    calls = []

    def get(url, **kwargs):
        calls.append((url, kwargs))
        if error:
            raise error
        return response

    monkeypatch.setattr(integrations.httpx, "get", get)
    return calls


def test_venue_ownership_success_uses_tv2_contract(monkeypatch):
    calls = setup_ownership(
        monkeypatch, response=OwnershipResponse(body=ownership_body(True))
    )

    assert integrations.VenueOwnershipGateway().owns(8, 23) is True
    url, kwargs = calls[0]
    assert url == "http://court.test/internal/api/v1/venues/23/ownership"
    assert kwargs["params"] == {"owner_id": 8}
    assert kwargs["headers"] == {"X-Internal-Token": "configured-token"}
    assert kwargs["timeout"] == 5


def test_venue_ownership_denied_returns_false(monkeypatch):
    setup_ownership(
        monkeypatch, response=OwnershipResponse(body=ownership_body(False))
    )
    assert integrations.VenueOwnershipGateway().owns(8, 23) is False


def test_owner_for_venue_uses_internal_lookup_contract(monkeypatch):
    calls = setup_ownership(
        monkeypatch,
        response=OwnershipResponse(body={"venue_id": 23, "owner_id": 8}),
    )

    assert integrations.VenueOwnershipGateway().owner_for_venue(23) == 8
    url, kwargs = calls[0]
    assert url == "http://court.test/internal/api/v1/venues/23/owner"
    assert kwargs["headers"] == {"X-Internal-Token": "configured-token"}
    assert kwargs["timeout"] == 5


def test_owner_for_venue_rejects_mismatched_internal_response(monkeypatch):
    setup_ownership(
        monkeypatch,
        response=OwnershipResponse(body={"venue_id": 24, "owner_id": 8}),
    )
    with pytest.raises(HTTPException) as exc:
        integrations.VenueOwnershipGateway().owner_for_venue(23)
    assert exc.value.status_code == 502


def test_venue_not_found_is_preserved(monkeypatch):
    setup_ownership(monkeypatch, response=OwnershipResponse(status_code=404))
    with pytest.raises(HTTPException) as exc:
        integrations.VenueOwnershipGateway().owns(8, 23)
    assert exc.value.status_code == 404


def test_missing_internal_token_fails_closed_without_request(monkeypatch):
    calls = setup_ownership(monkeypatch, token="", response=OwnershipResponse(body=ownership_body(True)))
    with pytest.raises(HTTPException) as exc:
        integrations.VenueOwnershipGateway().owns(8, 23)
    assert exc.value.status_code == 503
    assert calls == []


def test_court_unavailable_fails_closed(monkeypatch):
    setup_ownership(monkeypatch, error=httpx.ConnectError("connection failed"))
    with pytest.raises(HTTPException) as exc:
        integrations.VenueOwnershipGateway().owns(8, 23)
    assert exc.value.status_code == 503


def test_invalid_internal_token_is_not_treated_as_ownership_denial(monkeypatch):
    setup_ownership(monkeypatch, response=OwnershipResponse(status_code=403))
    with pytest.raises(HTTPException) as exc:
        integrations.VenueOwnershipGateway().owns(8, 23)
    assert exc.value.status_code == 503


@pytest.mark.parametrize("status_code", [401, 403])
def test_ownership_internal_auth_errors_fail_closed_as_unavailable(monkeypatch, status_code):
    setup_ownership(monkeypatch, response=OwnershipResponse(status_code=status_code))
    with pytest.raises(HTTPException) as exc:
        integrations.VenueOwnershipGateway().owns(8, 23)
    assert exc.value.status_code == 503


def test_invalid_or_mismatched_ownership_response_fails_closed(monkeypatch):
    setup_ownership(
        monkeypatch,
        response=OwnershipResponse(body={"venue_id": 99, "owner_id": 8, "is_owner": True}),
    )
    with pytest.raises(HTTPException) as exc:
        integrations.VenueOwnershipGateway().owns(8, 23)
    assert exc.value.status_code == 502


def hold_session_response(slot_ids=(5, 6), status="ACTIVE"):
    return {
        "hold_session_id": "8c2f6dd0-0b81-49ab-a652-c9bb3dbce113",
        "customer_id": 17,
        "status": status,
        "created_at": "2026-11-29T10:00:00Z",
        "expires_at": "2026-11-29T10:10:00Z",
        "version": 1,
        "slots": [
            {"slot_id": slot_id, "court_id": 4, "venue_id": 3, "slot_date": "2026-12-01",
             "start_time": "13:00:00", "end_time": "14:00:00", "price_per_hour": "250000.00",
             "total_amount": "250000.00", "status": "HELD"}
            for slot_id in slot_ids
        ],
    }


def test_hold_session_mutations_use_actual_paths_payloads_and_idempotency(monkeypatch):
    monkeypatch.setattr(integrations, "get_settings", lambda: SimpleNamespace(
        court_service_url="http://court-service:8002", internal_service_token="shared-test-token"))
    calls = []

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return CourtResponse(body=hold_session_response())

    monkeypatch.setattr(integrations.httpx, "request", request)
    gateway = integrations.CourtGateway()
    result = gateway.create_session(17, [5, 6], "create-key")

    assert result["held_slot_ids"] == [5, 6]
    assert result["total_amount"] == Decimal("500000.00")
    method, url, kwargs = calls[0]
    assert method == "POST"
    assert url == "http://court-service:8002/internal/api/v1/hold-sessions"
    assert kwargs["json"] == {"customer_id": 17, "slot_ids": [5, 6], "enforce_customer_limits": True}
    assert kwargs["headers"] == {
        "X-Internal-Token": "shared-test-token", "Idempotency-Key": "create-key"
    }
    assert kwargs["timeout"] == 5
    assert result["slots"][0]["start_time"] == datetime.fromisoformat("2026-12-01T06:00:00")


@pytest.mark.parametrize(("status_code", "expected"), [(403, 503), (404, 404), (409, 409), (500, 503)])
def test_hold_session_error_mapping(monkeypatch, status_code, expected):
    monkeypatch.setattr(integrations, "get_settings", lambda: SimpleNamespace(
        court_service_url="http://court-service:8002", internal_service_token="test"))
    monkeypatch.setattr(integrations.httpx, "request", lambda *args, **kwargs: CourtResponse(status_code, {}))
    with pytest.raises(HTTPException) as exc:
        integrations.CourtGateway().create_session(17, [5], "request-key")
    assert exc.value.status_code == expected


@pytest.mark.parametrize("error", [httpx.ConnectError("offline"), httpx.TimeoutException("timeout")])
def test_hold_session_transport_failure_is_unavailable(monkeypatch, error):
    monkeypatch.setattr(integrations, "get_settings", lambda: SimpleNamespace(
        court_service_url="http://court-service:8002", internal_service_token="test"))
    monkeypatch.setattr(integrations.httpx, "request", lambda *args, **kwargs: (_ for _ in ()).throw(error))
    with pytest.raises(HTTPException) as exc:
        integrations.CourtGateway().create_session(17, [5], "request-key")
    assert exc.value.status_code == 503


def test_hold_session_requires_internal_token(monkeypatch):
    monkeypatch.setattr(integrations, "get_settings", lambda: SimpleNamespace(
        court_service_url="http://court-service:8002", internal_service_token=""))
    with pytest.raises(HTTPException) as exc:
        integrations.CourtGateway().create_session(17, [5], "request-key")
    assert exc.value.status_code == 503


def test_hold_session_mutation_routes_and_headers(monkeypatch):
    monkeypatch.setattr(integrations, "get_settings", lambda: SimpleNamespace(
        court_service_url="http://court-service:8002", internal_service_token="shared-token"))
    bodies = [
        hold_session_response((5, 6, 7)),
        hold_session_response((5, 6)),
        hold_session_response((5, 6)),
        hold_session_response((5, 6), "CHECKOUT"),
        hold_session_response((5, 6), "CONFIRMED"),
    ]
    bodies[1]["slots"][0]["status"] = "RELEASED"
    bodies[2]["status"] = "RELEASED"
    for item in bodies[2]["slots"]:
        item["status"] = "RELEASED"
    for item in bodies[4]["slots"]:
        item["status"] = "CONFIRMED"
    responses = iter(bodies)
    calls = []

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return CourtResponse(body=next(responses))

    monkeypatch.setattr(integrations.httpx, "request", request)
    gateway = integrations.CourtGateway()
    gateway.add_session_slots("session", 17, [7], "add-key")
    gateway.release_session_slot("session", 5, 17, "release-slot-key")
    gateway.release_session("session", 17, "release-all-key")
    gateway.claim_session("session", 17, [5, 6], "claim-key")
    gateway.confirm_session("session", 17, [5, 6], "confirm-key")

    assert [call[1] for call in calls] == [
        "http://court-service:8002/internal/api/v1/hold-sessions/session/slots",
        "http://court-service:8002/internal/api/v1/hold-sessions/session/slots/5/release",
        "http://court-service:8002/internal/api/v1/hold-sessions/session/release",
        "http://court-service:8002/internal/api/v1/hold-sessions/session/claim",
        "http://court-service:8002/internal/api/v1/hold-sessions/session/confirm",
    ]
    assert all(call[0] == "POST" for call in calls)
    assert [call[2]["headers"]["Idempotency-Key"] for call in calls] == [
        "add-key", "release-slot-key", "release-all-key", "claim-key", "confirm-key"
    ]
    assert calls[0][2]["json"] == {"customer_id": 17, "slot_ids": [7]}
    assert calls[-1][2]["json"] == {"customer_id": 17, "expected_slot_ids": [5, 6]}


def test_cancel_confirmed_session_uses_dedicated_court_endpoint(monkeypatch):
    monkeypatch.setattr(integrations, "get_settings", lambda: SimpleNamespace(
        court_service_url="http://court-service:8002", internal_service_token="shared-token"))
    body = hold_session_response((5, 6), "RELEASED")
    for slot in body["slots"]:
        slot["status"] = "RELEASED"
    calls = []

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return CourtResponse(body=body)

    monkeypatch.setattr(integrations.httpx, "request", request)
    snapshot = integrations.CourtGateway().cancel_confirmed_session("session-123", 17, "cancel-key")

    assert snapshot["status"] == "RELEASED"
    assert snapshot["active_slot_ids"] == []
    assert calls[0][0] == "POST"
    assert calls[0][1] == "http://court-service:8002/internal/api/v1/hold-sessions/session-123/cancel-confirmed"
    assert calls[0][2]["json"] == {"customer_id": 17}
    assert calls[0][2]["headers"] == {
        "X-Internal-Token": "shared-token", "Idempotency-Key": "cancel-key"
    }
    assert calls[0][2]["timeout"] == 5


def test_cancel_confirmed_session_rejects_non_released_snapshot(monkeypatch):
    monkeypatch.setattr(integrations, "get_settings", lambda: SimpleNamespace(
        court_service_url="http://court-service:8002", internal_service_token="shared-token"))
    monkeypatch.setattr(
        integrations.httpx, "request",
        lambda *args, **kwargs: CourtResponse(body=hold_session_response((5, 6), "CONFIRMED")),
    )

    with pytest.raises(HTTPException) as exc:
        integrations.CourtGateway().cancel_confirmed_session("session-123", 17, "cancel-key")

    assert exc.value.status_code == 502


@pytest.mark.parametrize("body", [None, [], {"hold_session_id": "x"},
                                  {**hold_session_response(), "customer_id": 18},
                                  {**hold_session_response(), "expires_at": "2026-11-29T10:10:00"}])
def test_hold_session_malformed_or_wrong_owner_response_fails_closed(monkeypatch, body):
    monkeypatch.setattr(integrations, "get_settings", lambda: SimpleNamespace(
        court_service_url="http://court-service:8002", internal_service_token="test"))
    monkeypatch.setattr(integrations.httpx, "request", lambda *args, **kwargs: CourtResponse(body=body))
    with pytest.raises(HTTPException) as exc:
        integrations.CourtGateway().create_session(17, [5, 6], "request-key")
    assert exc.value.status_code == 502


@pytest.mark.parametrize("field,value", [("court_id", 9), ("slot_date", "2026-12-02")])
def test_hold_session_rejects_mixed_court_or_local_date(monkeypatch, field, value):
    body = hold_session_response()
    body["slots"][1][field] = value
    monkeypatch.setattr(integrations, "get_settings", lambda: SimpleNamespace(
        court_service_url="http://court-service:8002", internal_service_token="test"))
    monkeypatch.setattr(integrations.httpx, "request", lambda *args, **kwargs: CourtResponse(body=body))
    with pytest.raises(HTTPException) as exc:
        integrations.CourtGateway().create_session(17, [5, 6], "request-key")
    assert exc.value.status_code == 502
