from datetime import datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException

import app.api
import app.integrations
import app.security
from app.models import Booking
from app.security import Principal, current_principal
from main import app as fastapi_app


class CourtResponse:
    def __init__(self, status_code=200, body=None, malformed=False):
        self.status_code = status_code
        self.body = body
        self.malformed = malformed

    def json(self):
        if self.malformed:
            raise ValueError("invalid JSON")
        return self.body


def seed_booking(factory, venue_id, code, created_at):
    with factory() as db:
        booking = Booking(
            booking_code=code,
            customer_id=100 + venue_id,
            venue_id=venue_id,
            court_id=200 + venue_id,
            court_name=f"Court {venue_id}",
            slot_id=300 + venue_id,
            hold_id=f"legacy-{code}",
            start_time=created_at + timedelta(days=1),
            end_time=created_at + timedelta(days=1, hours=1),
            total_amount=25,
            status="CONFIRMED",
            hold_expires_at=created_at + timedelta(minutes=10),
            created_at=created_at,
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)
        return booking.id


def install_mock_court(monkeypatch, outcome):
    monkeypatch.setattr(app.api, "ownership_gateway", app.integrations.VenueOwnershipGateway())
    monkeypatch.setattr(
        app.integrations,
        "get_settings",
        lambda: SimpleNamespace(
            court_service_url="http://court-service:8002",
            internal_service_token="test-internal-token",
        ),
    )
    calls = []

    def get(url, **kwargs):
        calls.append((url, kwargs))
        result = outcome(url, kwargs)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(app.integrations.httpx, "get", get)
    return calls


def ownership_response(url, kwargs, owned_venue_ids):
    venue_id = int(url.split("/venues/")[1].split("/")[0])
    owner_id = kwargs["params"]["owner_id"]
    return CourtResponse(
        body={"venue_id": venue_id, "owner_id": owner_id, "is_owner": venue_id in owned_venue_ids}
    )


def test_owner_gets_bookings_for_multiple_owned_venues_and_checks_each_once(client, context, monkeypatch):
    api, _, factory = client
    context["principal"] = Principal(8, "OWNER")
    now = datetime(2026, 11, 1)
    seed_booking(factory, 11, "BK-OWNED-11", now)
    seed_booking(factory, 11, "BK-OWNED-11-SECOND", now + timedelta(seconds=30))
    seed_booking(factory, 22, "BK-OWNED-22", now + timedelta(minutes=1))
    seed_booking(factory, 33, "BK-OTHER-33", now + timedelta(minutes=2))
    calls = install_mock_court(
        monkeypatch,
        lambda url, kwargs: ownership_response(url, kwargs, {11, 22}),
    )

    response = api.get(
        "/api/v1/owner/bookings",
        params={"offset": 0, "limit": 50, "owner_id": 999},
    )

    assert response.status_code == 200
    body = response.json()
    assert {item["booking_code"] for item in body} == {
        "BK-OWNED-11", "BK-OWNED-11-SECOND", "BK-OWNED-22"
    }
    assert {item["venue_id"] for item in body} == {11, 22}
    assert len(calls) == 3
    assert {url.split("/venues/")[1].split("/")[0] for url, _ in calls} == {"11", "22", "33"}
    assert all(kwargs["params"] == {"owner_id": 8} for _, kwargs in calls)
    assert all(kwargs["headers"] == {"X-Internal-Token": "test-internal-token"} for _, kwargs in calls)


def test_pagination_is_applied_after_unowned_venues_are_filtered(client, context, monkeypatch):
    api, _, factory = client
    context["principal"] = Principal(8, "OWNER")
    now = datetime(2026, 11, 1)
    seed_booking(factory, 11, "BK-OWNED-NEW", now + timedelta(minutes=4))
    seed_booking(factory, 33, "BK-OTHER-NEWER", now + timedelta(minutes=3))
    seed_booking(factory, 22, "BK-OWNED-OLDER", now + timedelta(minutes=2))
    seed_booking(factory, 44, "BK-OTHER-OLDEST", now + timedelta(minutes=1))
    install_mock_court(monkeypatch, lambda url, kwargs: ownership_response(url, kwargs, {11, 22}))

    response = api.get("/api/v1/owner/bookings", params={"offset": 1, "limit": 1})

    assert response.status_code == 200
    assert [item["booking_code"] for item in response.json()] == ["BK-OWNED-OLDER"]


def test_owner_with_no_bookings_gets_empty_list_without_court_calls(client, context, monkeypatch):
    api, _, _ = client
    context["principal"] = Principal(8, "OWNER")
    calls = install_mock_court(monkeypatch, lambda _url, _kwargs: pytest.fail("unexpected Court call"))

    response = api.get("/api/v1/owner/bookings")

    assert response.status_code == 200
    assert response.json() == []
    assert calls == []


def test_unowned_venue_does_not_contribute_bookings(client, context, monkeypatch):
    api, _, factory = client
    context["principal"] = Principal(8, "OWNER")
    seed_booking(factory, 33, "BK-OTHER", datetime(2026, 11, 1))
    install_mock_court(monkeypatch, lambda url, kwargs: ownership_response(url, kwargs, set()))

    response = api.get("/api/v1/owner/bookings")

    assert response.status_code == 200
    assert response.json() == []


def test_nonexistent_venue_is_excluded(client, context, monkeypatch):
    api, _, factory = client
    context["principal"] = Principal(8, "OWNER")
    seed_booking(factory, 404, "BK-MISSING-VENUE", datetime(2026, 11, 1))
    install_mock_court(monkeypatch, lambda _url, _kwargs: CourtResponse(status_code=404))

    response = api.get("/api/v1/owner/bookings")

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize(
    ("outcome", "expected_status"),
    [
        (lambda _url, _kwargs: CourtResponse(status_code=403), 503),
        (lambda _url, _kwargs: CourtResponse(status_code=500), 503),
        (lambda _url, _kwargs: httpx.TimeoutException("Court timed out"), 503),
        (lambda _url, _kwargs: CourtResponse(malformed=True), 502),
        (lambda _url, kwargs: CourtResponse(body={"venue_id": 999, "owner_id": kwargs["params"]["owner_id"], "is_owner": True}), 502),
    ],
)
def test_unverifiable_court_ownership_fails_instead_of_returning_empty_list(
    client, context, monkeypatch, outcome, expected_status
):
    api, _, factory = client
    context["principal"] = Principal(8, "OWNER")
    seed_booking(factory, 55, "BK-CANDIDATE", datetime(2026, 11, 1))
    install_mock_court(monkeypatch, outcome)

    response = api.get("/api/v1/owner/bookings")

    assert response.status_code == expected_status
    assert response.status_code != 200


def test_owner_list_response_fields_match_management_caller(client, context, monkeypatch):
    api, _, factory = client
    context["principal"] = Principal(8, "OWNER")
    seed_booking(factory, 11, "BK-UI-COMPAT", datetime(2026, 11, 1))
    install_mock_court(monkeypatch, lambda url, kwargs: ownership_response(url, kwargs, {11}))

    response = api.get("/api/v1/owner/bookings")

    assert response.status_code == 200
    booking = response.json()[0]
    assert {
        "id", "booking_code", "customer_id", "venue_id", "court_id", "slot_id",
        "start_time", "end_time", "total_amount", "status", "hold_expires_at",
    }.issubset(booking)
    assert booking["court_name"] == "Court 11"


@pytest.mark.parametrize("query", ["Alex Nguyen", "0900000011"])
def test_owner_booking_search_matches_auth_customer_name_and_phone(client, context, monkeypatch, query):
    api, _, factory = client
    context["principal"] = Principal(8, "OWNER")
    seed_booking(factory, 11, "BK-CUSTOMER-SEARCH", datetime(2026, 11, 1))
    install_mock_court(monkeypatch, lambda url, kwargs: ownership_response(url, kwargs, {11}))
    summary_calls = []

    def summaries(user_ids):
        summary_calls.append(user_ids)
        return {111: {"full_name": "Alex Nguyen", "phone": "0900000011"}}

    monkeypatch.setattr(app.api.auth_gateway, "user_summaries", summaries)
    response = api.get("/api/v1/owner/bookings", params={"q": query})

    assert response.status_code == 200
    assert [booking["booking_code"] for booking in response.json()] == ["BK-CUSTOMER-SEARCH"]
    assert summary_calls == [[111]]


def test_owner_booking_response_contains_auth_contact_only_for_verified_owner_rows(client, context, monkeypatch):
    api, _, factory = client
    context["principal"] = Principal(8, "OWNER")
    seed_booking(factory, 11, "BK-CONTACT-OWNED", datetime(2026, 11, 1))
    seed_booking(factory, 22, "BK-CONTACT-OTHER", datetime(2026, 11, 1))
    install_mock_court(monkeypatch, lambda url, kwargs: ownership_response(url, kwargs, {11}))
    summary_calls = []

    def summaries(user_ids):
        summary_calls.append(user_ids)
        return {111: {"full_name": "Nguyễn Minh Anh", "phone": "0900000002"}}

    monkeypatch.setattr(app.api.auth_gateway, "user_summaries", summaries)
    response = api.get("/api/v1/owner/bookings")

    assert response.status_code == 200
    rows = response.json()
    assert [row["booking_code"] for row in rows] == ["BK-CONTACT-OWNED"]
    assert rows[0]["customer_name"] == "Nguyễn Minh Anh"
    assert rows[0]["customer_phone"] == "0900000002"
    assert summary_calls == [[111]]


def test_owner_customer_search_fails_closed_when_auth_summaries_are_unavailable(client, context, monkeypatch):
    api, _, factory = client
    context["principal"] = Principal(8, "OWNER")
    seed_booking(factory, 11, "BK-CUSTOMER-SEARCH", datetime(2026, 11, 1))
    install_mock_court(monkeypatch, lambda url, kwargs: ownership_response(url, kwargs, {11}))
    monkeypatch.setattr(app.api.auth_gateway, "user_summaries", lambda _ids: (_ for _ in ()).throw(HTTPException(503, "Auth unavailable")))

    response = api.get("/api/v1/owner/bookings", params={"q": "Alex Nguyen"})

    assert response.status_code == 503


def test_non_owner_is_rejected_before_court_verification(client, context, monkeypatch):
    api, _, factory = client
    seed_booking(factory, 11, "BK-NON-OWNER", datetime(2026, 11, 1))
    calls = install_mock_court(monkeypatch, lambda _url, _kwargs: pytest.fail("unexpected Court call"))

    response = api.get("/api/v1/owner/bookings")

    assert response.status_code == 403
    assert calls == []


def test_missing_authentication_is_rejected(client, monkeypatch):
    api, _, _ = client
    fastapi_app.dependency_overrides.pop(current_principal, None)
    monkeypatch.setattr(
        app.security,
        "get_settings",
        lambda: SimpleNamespace(jwt_secret="test-key", jwt_algorithm="HS256", jwt_issuer="sport-court-auth", jwt_role_claim="role"),
    )

    response = api.get("/api/v1/owner/bookings")

    assert response.status_code == 401
