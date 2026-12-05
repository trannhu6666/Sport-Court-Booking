from datetime import datetime, timedelta
import asyncio

from sqlalchemy import select

from app.api import process_overdue_notifications
from app.models import Booking, BookingSlot, OwnerBookingNotification
from app.security import Principal


def seed_booking(factory, code, status, end_time):
    booking = Booking(
        booking_code=code,
        customer_id=7,
        venue_id=3,
        court_id=4,
        slot_id=700 + len(code),
        hold_id=f"hold-{code}",
        start_time=end_time - timedelta(hours=1),
        end_time=end_time,
        total_amount=25,
        status=status,
        hold_expires_at=end_time - timedelta(days=1),
        paid_at=end_time - timedelta(days=2),
        checked_in_at=(end_time - timedelta(minutes=30)) if status == "CHECKED_IN" else None,
    )
    with factory() as db:
        db.add(booking)
        db.commit()
        db.refresh(booking)
        return booking.id


def test_overdue_notification_waits_until_fifteen_minute_grace(client):
    _api, _court, factory = client
    observed_at = datetime(2030, 1, 1, 12, 0)
    seed_booking(factory, "BK-GRACE", "CHECKED_IN", observed_at - timedelta(minutes=14, seconds=59))

    with factory() as db:
        assert process_overdue_notifications(db, observed_at) == 0
        assert db.scalar(select(OwnerBookingNotification)) is None


def test_multislot_overdue_uses_final_still_reserved_slot(client):
    _api, _court, factory = client
    final_end = datetime(2030, 1, 1, 12, 30)
    booking_id = seed_booking(factory, "BK-MULTI-OVERDUE", "CONFIRMED", final_end)
    with factory() as db:
        booking = db.get(Booking, booking_id)
        db.add_all([
            BookingSlot(booking_id=booking_id, slot_id=801, venue_id=3, court_id=4,
                        slot_date=final_end.date(), start_time=final_end - timedelta(hours=2),
                        end_time=final_end - timedelta(hours=1), price_per_hour=25,
                        total_amount=25, status="RELEASED"),
            BookingSlot(booking_id=booking_id, slot_id=802, venue_id=3, court_id=4,
                        slot_date=final_end.date(), start_time=final_end - timedelta(minutes=30),
                        end_time=final_end, price_per_hour=25, total_amount=25,
                        status="CONFIRMED"),
        ])
        booking.end_time = final_end
        db.commit()

    with factory() as db:
        assert process_overdue_notifications(db, final_end + timedelta(minutes=14, seconds=59)) == 0
        assert process_overdue_notifications(db, final_end + timedelta(minutes=15)) == 1
        notification = db.scalar(select(OwnerBookingNotification).where(
            OwnerBookingNotification.booking_id == booking_id
        ))
        assert notification is not None


def test_overdue_notification_is_idempotent_and_visible_only_to_venue_owner(client, context, monkeypatch):
    api, _court, factory = client
    observed_at = datetime(2030, 1, 1, 12, 0)
    booking_id = seed_booking(factory, "BK-OVERDUE", "CHECKED_IN", observed_at - timedelta(minutes=15))

    with factory() as db:
        assert process_overdue_notifications(db, observed_at) == 1
        assert process_overdue_notifications(db, observed_at) == 0
        rows = list(db.scalars(select(OwnerBookingNotification).where(
            OwnerBookingNotification.booking_id == booking_id
        )))
        assert len(rows) == 1
        assert rows[0].owner_id == 8

    monkeypatch.setattr("app.api.utcnow", lambda: observed_at)
    context["principal"] = Principal(8, "OWNER")
    owner_response = api.get("/api/v1/owner/overdue-bookings")
    assert owner_response.status_code == 200
    assert len(owner_response.json()) == 1
    assert owner_response.json()[0]["booking"]["id"] == booking_id
    assert owner_response.json()[0]["overdue_minutes"] == 0
    assert owner_response.json()[0]["payment_status"] == "SUCCESS"
    assert owner_response.json()[0]["check_in_status"] == "CHECKED_IN"

    context["principal"] = Principal(9, "OWNER")
    other_owner_response = api.get("/api/v1/owner/overdue-bookings")
    assert other_owner_response.status_code == 200
    assert other_owner_response.json() == []


def test_completed_and_cancelled_bookings_do_not_receive_notifications(client):
    _api, _court, factory = client
    observed_at = datetime(2030, 1, 1, 12, 0)
    seed_booking(factory, "BK-COMP-OVERDUE", "COMPLETED", observed_at - timedelta(hours=1))
    seed_booking(factory, "BK-CANCEL-OVERDUE", "CANCELLED", observed_at - timedelta(hours=1))

    with factory() as db:
        assert process_overdue_notifications(db, observed_at) == 0
        assert db.scalar(select(OwnerBookingNotification)) is None


def test_non_owner_cannot_read_overdue_bookings(client, context):
    api, _court, _factory = client
    context["principal"] = Principal(7, "CUSTOMER")

    assert api.get("/api/v1/owner/overdue-bookings").status_code == 403


def test_overdue_worker_lifespan_starts_and_stops_cleanly(monkeypatch):
    import main

    class FakeStopEvent:
        stopped = False

        def set(self):
            self.stopped = True

    class FakeThread:
        instance = None

        def __init__(self, target, args, name, daemon):
            self.target, self.args, self.name, self.daemon = target, args, name, daemon
            self.started = False
            self.joined = False
            FakeThread.instance = self

        def start(self):
            self.started = True

        def join(self, timeout):
            self.joined = True
            self.timeout = timeout

    stop_event = FakeStopEvent()
    monkeypatch.setattr(main.threading, "Event", lambda: stop_event)
    monkeypatch.setattr(main.threading, "Thread", FakeThread)

    async def exercise():
        async with main.lifespan(main.app):
            worker = FakeThread.instance
            assert worker.started
            assert worker.target is main.overdue_notification_worker
            assert worker.args == (stop_event,)
            assert worker.daemon
        assert stop_event.stopped
        assert FakeThread.instance.joined
        assert FakeThread.instance.timeout == 5

    asyncio.run(exercise())
