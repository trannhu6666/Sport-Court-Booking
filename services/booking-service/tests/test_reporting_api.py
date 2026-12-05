from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.models import Booking, CheckinLog
from app.security import Principal


def _booking(code, status, paid_at, cancelled_at=None):
    now = datetime.utcnow()
    return Booking(booking_code=code, customer_id=7, venue_id=3, court_id=4, slot_id=101,
                   hold_id=f"hold-{code}", start_time=now + timedelta(days=2), end_time=now + timedelta(days=2, hours=1),
                   total_amount=Decimal("25.00"), status=status, hold_expires_at=now + timedelta(minutes=5),
                   paid_at=paid_at, cancelled_at=cancelled_at)


def test_owner_revenue_filters_successful_non_cancelled_paid_bookings(client, context):
    api, _, factory = client
    context["principal"] = Principal(8, "OWNER")
    now = datetime.utcnow()
    rows = [
        _booking("REV-OK", "CONFIRMED", now),
        _booking("REV-CHECKED", "CHECKED_IN", now - timedelta(days=2)),
        _booking("REV-PENDING", "CONFIRMATION_PENDING", now),
        _booking("REV-CANCEL", "CANCELLED", now, now),
        _booking("REV-UNPAID", "CONFIRMED", None),
    ]
    with factory() as db:
        db.add_all(rows)
        db.commit()
    hcmc_date = now.replace(tzinfo=timezone.utc).astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).date().isoformat()
    response = api.get("/api/v1/owner/revenue", params={"venue_id": 3, "date_from": hcmc_date, "date_to": hcmc_date})
    assert response.status_code == 200
    assert response.json()["successful_booking_count"] == 1
    assert response.json()["total_revenue"] == "25.00"


def test_owner_revenue_date_filters_use_hcm_boundaries_for_utc_paid_at(client, context):
    api, _, factory = client
    context["principal"] = Principal(8, "OWNER")
    rows = [
        _booking("REV-BEFORE-HCM-DAY", "CONFIRMED", datetime(2026, 11, 29, 16, 59, 59)),
        _booking("REV-INSIDE-HCM-DAY", "CONFIRMED", datetime(2026, 11, 29, 17, 0, 0)),
        _booking("REV-AFTER-HCM-DAY", "CONFIRMED", datetime(2026, 11, 30, 17, 0, 0)),
    ]
    with factory() as db:
        db.add_all(rows)
        db.commit()

    response = api.get("/api/v1/owner/revenue", params={
        "venue_id": 3, "date_from": "2026-11-30", "date_to": "2026-11-30",
    })
    assert response.status_code == 200
    assert response.json()["successful_booking_count"] == 1
    assert response.json()["total_revenue"] == "25.00"


def test_owner_revenue_rejects_wrong_venue_and_date_range(client, context):
    api, _, _ = client
    context["principal"] = Principal(8, "OWNER")
    assert api.get("/api/v1/owner/revenue", params={"venue_id": 9}).status_code == 403
    assert api.get("/api/v1/owner/revenue", params={"venue_id": 3, "date_from": "2026-11-02", "date_to": "2026-11-01"}).status_code == 422


def test_admin_checkin_audit_role_filters_and_pagination(client, context):
    api, _, factory = client
    now = datetime.utcnow()
    booking = _booking("AUDIT-BOOK", "CHECKED_IN", now)
    with factory() as db:
        db.add(booking)
        db.flush()
        db.add_all([
            CheckinLog(booking_id=booking.id, owner_id=8, result="SUCCESS", reason=None, checked_at=now),
            CheckinLog(booking_id=None, owner_id=8, result="FAILED", reason="INVALID_QR", checked_at=now + timedelta(seconds=1)),
            CheckinLog(booking_id=booking.id, owner_id=8, result="FAILED", reason="WRONG_VENUE", checked_at=now + timedelta(seconds=2)),
        ])
        db.commit()
    assert api.get("/api/v1/admin/check-ins").status_code == 403
    context["principal"] = Principal(1, "ADMIN")
    response = api.get("/api/v1/admin/check-ins", params={"result": "FAILED", "limit": 1})
    assert response.status_code == 200
    row = response.json()[0]
    assert row["result"] == "FAILED" and row["reason"] == "WRONG_VENUE"
    assert row["venue_id"] == 3
    assert "token_hash" not in row and "qr_payload" not in row
    second_page = api.get("/api/v1/admin/check-ins", params={"result": "FAILED", "limit": 1, "offset": 1}).json()
    assert len(second_page) == 1 and second_page[0]["reason"] == "INVALID_QR"
    all_rows = api.get("/api/v1/admin/check-ins", params={"limit": 10}).json()
    assert len(all_rows) == 3
    assert any(item["booking_id"] is None and item["venue_id"] is None for item in all_rows)


def test_admin_bookings_support_status_search_hcmc_date_and_stable_pagination(client, context):
    api, _, factory = client
    context["principal"] = Principal(1, "ADMIN")
    start = datetime(2030, 1, 1, 17, 0, 0)  # 2030-01-02 00:00 Asia/Ho_Chi_Minh
    rows = [
        Booking(booking_code="ADM-FILTER-A", customer_id=7, venue_id=3, court_id=4, slot_id=801,
                hold_id="adm-filter-a", start_time=start, end_time=start + timedelta(hours=1),
                total_amount=25, status="CONFIRMED", hold_expires_at=start),
        Booking(booking_code="ADM-FILTER-B", customer_id=7, venue_id=3, court_id=4, slot_id=802,
                hold_id="adm-filter-b", start_time=start + timedelta(hours=1), end_time=start + timedelta(hours=2),
                total_amount=25, status="CANCELLED", hold_expires_at=start),
        Booking(booking_code="ADM-FILTER-C", customer_id=7, venue_id=3, court_id=4, slot_id=803,
                hold_id="adm-filter-c", start_time=start - timedelta(hours=1), end_time=start,
                total_amount=25, status="CONFIRMED", hold_expires_at=start),
    ]
    with factory() as db:
        db.add_all(rows)
        db.commit()

    filtered = api.get("/api/v1/admin/bookings", params={
        "q": "ADM-FILTER", "status": "CONFIRMED", "date_from": "2030-01-02", "date_to": "2030-01-02", "limit": 1,
    })
    assert filtered.status_code == 200
    assert [item["booking_code"] for item in filtered.json()] == ["ADM-FILTER-A"]
    assert api.get("/api/v1/admin/bookings", params={"date_from": "2030-01-03", "date_to": "2030-01-02"}).status_code == 422
    assert api.get("/api/v1/admin/bookings", params={"status": "NOT_A_STATUS"}).status_code == 422
