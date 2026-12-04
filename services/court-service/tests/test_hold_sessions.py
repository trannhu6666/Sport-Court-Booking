import asyncio
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
import app.hold_sessions as hold_sessions
from app.hold_sessions import (
    claim_session,
    cancel_confirmed_session,
    confirm_session,
    create_session,
    expire_due_sessions,
    get_session,
    release_session,
    _retry_transaction,
)
from app.models import Court, HoldOperation, HoldSession, HoldSessionSlot, SportCategory, TimeSlot, Venue
from app.routers import internal, public
from app.security import verify_internal_token

NOW = datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc)  # 10:00 Asia/Ho_Chi_Minh


def test_hold_session_metadata_matches_court_sql_initialization():
    assert HoldOperation.__table__.c.payload_hash.type.__class__.__name__ == "CHAR"
    assert HoldOperation.__table__.c.payload_hash.type.length == 64

    assert {index.name for index in HoldSession.__table__.indexes} == {
        "idx_hold_sessions_customer",
        "idx_hold_sessions_expiry",
    }
    expiry_index = next(
        index for index in HoldSession.__table__.indexes
        if index.name == "idx_hold_sessions_expiry"
    )
    assert [column.name for column in expiry_index.columns] == ["status", "expires_at"]

    assert {index.name for index in HoldSessionSlot.__table__.indexes} == {
        "idx_hold_session_slots_slot",
    }
    assert {
        constraint.name for constraint in HoldSessionSlot.__table__.foreign_key_constraints
    } == {"fk_hold_session_slots_session", "fk_hold_session_slots_slot"}
    assert {
        constraint.name for constraint in HoldOperation.__table__.foreign_key_constraints
    } == {"fk_hold_operations_session"}
    assert {index.name for index in HoldOperation.__table__.indexes} == {
        "idx_hold_operations_session",
    }


@pytest.fixture(autouse=True)
def fixed_utc_clock(monkeypatch):
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW)


@pytest.fixture
def court_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        db.add_all([
            SportCategory(id=1, name="Badminton", status="ACTIVE"),
            Venue(id=2, owner_id=8, name="Venue", status="ACTIVE", address="Address"),
            Venue(id=4, owner_id=9, name="Other venue", status="ACTIVE", address="Other"),
            Court(id=3, venue_id=2, sport_category_id=1, name="Court", price_per_hour=Decimal("100.00"), status="ACTIVE"),
            Court(id=5, venue_id=4, sport_category_id=1, name="Other court", price_per_hour=Decimal("120.00"), status="ACTIVE"),
        ])
        db.commit()
        yield db
    Base.metadata.drop_all(engine)
    engine.dispose()


def add_slot(db, slot_id, start, end, court_id=3):
    slot = TimeSlot(
        id=slot_id,
        court_id=court_id,
        slot_date=start.date(),
        start_time=start.time(),
        end_time=end.time(),
        status="AVAILABLE",
        version=1,
    )
    db.add(slot)
    db.commit()
    return slot


def future_slot(db, slot_id, hour, court_id=3, day=28):
    start = datetime(2026, 11, day, hour, 0)
    return add_slot(db, slot_id, start, start + timedelta(hours=1), court_id)


def create_one(db, monkeypatch, slot_id=101, customer_id=8, key="create-key-1"):
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW)
    return create_session(db, customer_id, [slot_id], key)


def test_create_session_holds_first_batch_and_sets_fixed_expiry(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 15)
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW)

    result = create_session(court_db, 8, [102, 101], "create-key-1")

    assert result["status"] == "ACTIVE"
    assert result["expires_at"] == "2026-11-28T03:10:00Z"
    assert [slot["slot_id"] for slot in result["slots"]] == [101, 102]
    assert all(slot["status"] == "HELD" for slot in result["slots"])
    assert court_db.get(TimeSlot, 101).status == "HOLD"
    assert court_db.get(TimeSlot, 102).status == "HOLD"


def test_create_session_rejects_slot_when_its_sport_is_inactive(court_db, monkeypatch):
    slot = future_slot(court_db, 101, 11)
    court_db.get(SportCategory, slot.court.sport_category_id).status = "INACTIVE"
    court_db.commit()

    with pytest.raises(HTTPException) as error:
        create_session(court_db, 8, [101], "inactive-sport-create")

    assert error.value.status_code == 409
    assert court_db.get(TimeSlot, 101).status == "AVAILABLE"
    assert court_db.scalar(select(HoldSession)) is None


def test_inactive_slot_cannot_be_held_for_a_new_booking(court_db, monkeypatch):
    slot = future_slot(court_db, 101, 11)
    slot.status = "INACTIVE"
    court_db.commit()

    with pytest.raises(HTTPException) as error:
        create_session(court_db, 8, [101], "inactive-slot-create")

    assert error.value.status_code == 409
    assert court_db.get(TimeSlot, 101).status == "INACTIVE"
    assert court_db.query(HoldSessionSlot).count() == 0


def test_public_venue_court_listing_hides_inactive_sport(court_db):
    from app.routers.public import get_venue_courts, search_venues

    court_db.get(SportCategory, 1).status = "INACTIVE"
    court_db.commit()

    search_result = search_venues(keyword=None, location=None, sport_id=None, db=court_db)
    detail_result = get_venue_courts(2, db=court_db)

    assert search_result[0].courts == []
    assert detail_result.courts == []


def test_public_slot_listing_rejects_inactive_sport(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    court_db.get(SportCategory, 1).status = "INACTIVE"
    court_db.commit()
    monkeypatch.setattr("app.routers.public.expire_due_sessions", lambda _db: 0)

    with pytest.raises(HTTPException) as error:
        public.get_court_slots(3, date(2026, 11, 28), court_db)

    assert error.value.status_code == 404


@pytest.mark.parametrize("slot_ids", ([101, 101], [101, 999]))
def test_create_session_rejects_duplicate_or_missing_slot_without_partial_hold(court_db, monkeypatch, slot_ids):
    future_slot(court_db, 101, 11)
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW)

    with pytest.raises(HTTPException):
        create_session(court_db, 8, list(slot_ids), "create-key-1")

    assert court_db.get(TimeSlot, 101).status == "AVAILABLE"
    assert court_db.scalar(select(HoldSession)) is None


def test_customer_can_have_only_one_active_hold_session(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 12)
    first = create_one(court_db, monkeypatch)

    with pytest.raises(HTTPException) as error:
        create_session(court_db, 8, [102], "second-active-session")

    assert error.value.status_code == 409
    assert court_db.get(HoldSession, first["hold_session_id"]).status == "ACTIVE"
    assert court_db.get(TimeSlot, 102).status == "AVAILABLE"


def test_create_session_rejects_more_than_five_slots(court_db, monkeypatch):
    for slot_id, hour in zip(range(101, 107), range(11, 17)):
        future_slot(court_db, slot_id, hour)

    with pytest.raises(HTTPException) as error:
        create_session(court_db, 8, [101, 102, 103, 104, 105, 106], "six-slots")

    assert error.value.status_code == 422
    assert all(court_db.get(TimeSlot, slot_id).status == "AVAILABLE" for slot_id in range(101, 107))
    assert court_db.query(HoldSession).count() == 0


@pytest.mark.skip(reason="The current Court service has no add-slots operation")
def test_add_slots_cannot_exceed_five_held_slots(court_db, monkeypatch):
    for slot_id, hour in zip(range(101, 107), range(11, 17)):
        future_slot(court_db, slot_id, hour)
    created = create_session(court_db, 8, [101, 102, 103, 104], "four-slots")

    with pytest.raises(HTTPException) as error:
        add_slots(court_db, created["hold_session_id"], 8, [105, 106], "add-two-more")

    assert error.value.status_code == 422
    assert court_db.get(TimeSlot, 105).status == "AVAILABLE"
    assert court_db.get(TimeSlot, 106).status == "AVAILABLE"
    current = get_session(court_db, created["hold_session_id"], 8)
    assert current["held_slot_ids"] == [101, 102, 103, 104]


def test_customer_five_slot_limit_includes_already_confirmed_slots(court_db, monkeypatch):
    for slot_id, hour in zip(range(101, 107), range(11, 17)):
        future_slot(court_db, slot_id, hour)

    created = create_session(court_db, 8, [101, 102, 103], "confirmed-three")
    claim_session(court_db, created["hold_session_id"], 8, [101, 102, 103], "confirmed-three-claim")
    confirm_session(court_db, created["hold_session_id"], 8, [101, 102, 103], "confirmed-three-confirm")

    with pytest.raises(HTTPException) as error:
        create_session(court_db, 8, [104, 105, 106], "try-six-total")

    assert error.value.status_code == 409
    assert all(court_db.get(TimeSlot, slot_id).status == "AVAILABLE" for slot_id in (104, 105, 106))


@pytest.mark.skip(reason="The current Court service has no add-slots operation")
def test_customer_cannot_add_sixth_slot_after_confirmed_and_active_holds(court_db, monkeypatch):
    for slot_id, hour in zip(range(101, 107), range(11, 17)):
        future_slot(court_db, slot_id, hour)

    confirmed = create_session(court_db, 8, [101, 102, 103], "confirmed-three-add-test")
    claim_session(court_db, confirmed["hold_session_id"], 8, [101, 102, 103], "confirmed-three-add-claim")
    confirm_session(court_db, confirmed["hold_session_id"], 8, [101, 102, 103], "confirmed-three-add-confirm")
    active = create_session(court_db, 8, [104, 105], "active-two-add-test")

    with pytest.raises(HTTPException) as error:
        add_slots(court_db, active["hold_session_id"], 8, [106], "add-sixth-slot")

    assert error.value.status_code == 422
    assert court_db.get(TimeSlot, 106).status == "AVAILABLE"


def test_owner_walk_in_can_use_customer_limit_bypass(court_db, monkeypatch):
    for slot_id, hour in zip(range(101, 107), range(11, 17)):
        future_slot(court_db, slot_id, hour)

    result = create_session(
        court_db, 8, [101, 102, 103, 104, 105, 106],
        "walk-in-six-slots", enforce_customer_limits=False,
    )

    assert len([slot for slot in result["slots"] if slot["status"] == "HELD"]) == 6
    assert result["status"] == "ACTIVE"


def test_create_session_rejects_mixed_court_or_date_atomically(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13, court_id=5)
    future_slot(court_db, 103, 14, day=29)
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW)

    for ids in ([101, 102], [101, 103]):
        with pytest.raises(HTTPException) as error:
            create_session(court_db, 8, ids, f"create-{ids[1]}")
        assert error.value.status_code == 409
    assert court_db.get(TimeSlot, 101).status == "AVAILABLE"
    assert court_db.get(TimeSlot, 102).status == "AVAILABLE"
    assert court_db.get(TimeSlot, 103).status == "AVAILABLE"


def test_unavailable_slot_allows_at_most_one_customer_to_hold_it(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    first = create_one(court_db, monkeypatch)

    with pytest.raises(HTTPException) as error:
        create_session(court_db, 9, [101], "second-customer-key")

    assert error.value.status_code == 409
    assert court_db.get(TimeSlot, 101).status == "HOLD"
    assert court_db.query(HoldSession).count() == 1
    assert court_db.scalar(select(HoldSessionSlot).where(HoldSessionSlot.active_slot_id == 101)).session_id == first["hold_session_id"]


def test_idempotency_replays_same_operation_and_rejects_different_payload(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 12)
    first = create_one(court_db, monkeypatch)
    replay = create_session(court_db, 8, [101], "create-key-1")
    assert replay == first
    assert court_db.scalar(select(HoldSession).order_by(HoldSession.id)) is not None
    assert court_db.query(HoldOperation).count() == 1

    with pytest.raises(HTTPException) as error:
        create_session(court_db, 8, [102], "create-key-1")
    assert error.value.status_code == 409
    assert court_db.get(TimeSlot, 102).status == "AVAILABLE"


def test_create_session_replays_duplicate_after_slot_lock(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    first = create_session(court_db, 8, [101], "concurrent-create-key")
    slot_version_after_first = court_db.get(TimeSlot, 101).version
    real_replay = hold_sessions._replay
    replay_calls = []

    def miss_fast_path_then_read_current(db, key, operation_type, digest, *, current_read=False):
        replay_calls.append(current_read)
        if len(replay_calls) == 1:
            return None  # Simulate the competing request's uncommitted first lookup.
        return real_replay(db, key, operation_type, digest, current_read=current_read)

    monkeypatch.setattr(hold_sessions, "_replay", miss_fast_path_then_read_current)
    duplicate = create_session(court_db, 8, [101], "concurrent-create-key")

    assert duplicate == first
    assert duplicate["hold_session_id"] == first["hold_session_id"]
    assert replay_calls == [False, True]
    assert court_db.query(HoldSession).count() == 1
    assert court_db.get(TimeSlot, 101).version == slot_version_after_first


@pytest.mark.skip(reason="The current Court service has no add-slots operation")
def test_add_slots_replays_duplicate_after_session_and_slot_locks(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    created = create_one(court_db, monkeypatch)
    first = add_slots(court_db, created["hold_session_id"], 8, [102], "concurrent-add-key")
    slot_version_after_first = court_db.get(TimeSlot, 102).version
    session_version_after_first = court_db.get(HoldSession, created["hold_session_id"]).version
    membership_count_after_first = court_db.query(HoldSessionSlot).count()
    real_replay = hold_sessions._replay
    replay_calls = []

    def miss_fast_path_then_read_current(db, key, operation_type, digest, *, current_read=False):
        replay_calls.append(current_read)
        if len(replay_calls) == 1:
            return None  # Simulate the competing request's uncommitted first lookup.
        return real_replay(db, key, operation_type, digest, current_read=current_read)

    monkeypatch.setattr(hold_sessions, "_replay", miss_fast_path_then_read_current)
    duplicate = add_slots(
        court_db, created["hold_session_id"], 8, [102], "concurrent-add-key"
    )

    assert duplicate == first
    assert replay_calls == [False, True]
    assert court_db.query(HoldSessionSlot).count() == membership_count_after_first
    assert court_db.get(TimeSlot, 102).version == slot_version_after_first
    assert court_db.get(HoldSession, created["hold_session_id"]).version == session_version_after_first


@pytest.mark.skip(reason="The current Court service has no add-slots operation")
def test_idempotency_key_reused_with_different_add_payload_returns_conflict(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    future_slot(court_db, 103, 15)
    created = create_one(court_db, monkeypatch)
    add_slots(court_db, created["hold_session_id"], 8, [102], "different-add-payload-key")

    with pytest.raises(HTTPException) as error:
        add_slots(court_db, created["hold_session_id"], 8, [103], "different-add-payload-key")

    assert error.value.status_code == 409
    assert court_db.get(TimeSlot, 103).status == "AVAILABLE"


@pytest.mark.skip(reason="The current Court service has no add-slots operation")
def test_add_slots_allows_gaps_keeps_expiry_and_returns_full_snapshot(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    future_slot(court_db, 103, 16)
    created = create_one(court_db, monkeypatch)
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW + timedelta(minutes=3))

    result = add_slots(court_db, created["hold_session_id"], 8, [103, 102], "add-key-1")

    assert result["expires_at"] == created["expires_at"]
    assert [slot["slot_id"] for slot in result["slots"]] == [101, 102, 103]
    assert all(slot["status"] == "HELD" for slot in result["slots"])


@pytest.mark.skip(reason="The current Court service has no add-slots operation")
def test_failed_add_batch_does_not_hold_any_new_slot_or_release_existing(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    future_slot(court_db, 103, 15, court_id=5)
    created = create_one(court_db, monkeypatch)
    with pytest.raises(HTTPException) as error:
        add_slots(court_db, created["hold_session_id"], 8, [102, 103], "add-key-1")
    assert error.value.status_code == 409
    assert court_db.get(TimeSlot, 101).status == "HOLD"
    assert court_db.get(TimeSlot, 102).status == "AVAILABLE"
    assert court_db.get(TimeSlot, 103).status == "AVAILABLE"


def test_customer_ownership_is_checked_for_mutations(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    created = create_one(court_db, monkeypatch)
    with pytest.raises(HTTPException) as error:
        get_session(court_db, created["hold_session_id"], 999)
    assert error.value.status_code == 403
    assert court_db.get(TimeSlot, 101).status == "HOLD"


@pytest.mark.skip(reason="The current Court service has no slot-replacement operation")
def test_replace_slot_is_atomic_keeps_expiry_and_reuses_session(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW)
    created = create_session(court_db, 8, [101], "replace-create")
    expiry = created["expires_at"]

    result = replace_slot(court_db, created["hold_session_id"], 101, 102, 8, "replace-one")

    assert result["status"] == "ACTIVE"
    assert result["expires_at"] == expiry
    assert sorted((slot["slot_id"], slot["status"]) for slot in result["slots"]) == [
        (101, "RELEASED"), (102, "HELD")
    ]
    assert court_db.get(TimeSlot, 101).status == "AVAILABLE"
    assert court_db.get(TimeSlot, 102).status == "HOLD"
    assert court_db.get(HoldSession, created["hold_session_id"]).version == 2


@pytest.mark.skip(reason="The current Court service has no slot-replacement operation")
def test_failed_replace_keeps_original_slot_held(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW)
    original = create_session(court_db, 8, [101], "replace-original")
    other = create_session(court_db, 9, [102], "replace-other")

    with pytest.raises(HTTPException) as error:
        replace_slot(court_db, original["hold_session_id"], 101, 102, 8, "replace-conflict")

    assert error.value.status_code == 409
    assert court_db.get(TimeSlot, 101).status == "HOLD"
    assert court_db.get(TimeSlot, 102).status == "HOLD"
    assert get_session(court_db, original["hold_session_id"], 8)["slots"][0]["status"] == "HELD"
    assert other["status"] == "ACTIVE"


@pytest.mark.skip(reason="The current Court service has no slot-replacement operation")
def test_replace_slot_preserves_five_slot_limit(court_db, monkeypatch):
    for slot_id, hour in zip(range(101, 107), range(11, 17)):
        future_slot(court_db, slot_id, hour)
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW)
    created = create_session(court_db, 8, [101, 102, 103, 104, 105], "replace-five-create")

    result = replace_slot(court_db, created["hold_session_id"], 101, 106, 8, "replace-five")

    assert result["status"] == "ACTIVE"
    assert sorted(slot["slot_id"] for slot in result["slots"] if slot["status"] == "HELD") == [
        102, 103, 104, 105, 106
    ]
    assert result["expires_at"] == created["expires_at"]


@pytest.mark.skip(reason="The current Court service has no slot-replacement operation")
def test_replace_slot_is_rejected_after_checkout_is_claimed(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW)
    created = create_session(court_db, 8, [101], "replace-checkout-create")
    claim_session(court_db, created["hold_session_id"], 8, [101], "replace-checkout-claim")

    with pytest.raises(HTTPException) as error:
        replace_slot(court_db, created["hold_session_id"], 101, 102, 8, "replace-after-checkout")

    assert error.value.status_code == 409
    assert court_db.get(TimeSlot, 101).status == "HOLD"
    assert court_db.get(TimeSlot, 102).status == "AVAILABLE"



@pytest.mark.skip(reason="The current Court service has no selection-replacement operation")
def test_replace_selection_reconciles_entire_set_atomically_and_keeps_expiry(court_db, monkeypatch):
    for slot_id, hour in zip(range(101, 105), range(11, 15)):
        future_slot(court_db, slot_id, hour)
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW)
    created = create_session(court_db, 8, [101, 102], "selection-create")
    expiry = created["expires_at"]

    result = replace_selection(court_db, created["hold_session_id"], 8, [102, 103], "selection-replace")

    assert result["hold_session_id"] == created["hold_session_id"]
    assert result["status"] == "ACTIVE"
    assert result["expires_at"] == expiry
    assert sorted((slot["slot_id"], slot["status"]) for slot in result["slots"]) == [
        (101, "RELEASED"), (102, "HELD"), (103, "HELD")
    ]
    assert court_db.get(TimeSlot, 101).status == "AVAILABLE"
    assert court_db.get(TimeSlot, 102).status == "HOLD"
    assert court_db.get(TimeSlot, 103).status == "HOLD"


@pytest.mark.skip(reason="The current Court service has no selection-replacement operation")
def test_replace_selection_failure_keeps_every_previous_slot_held(court_db, monkeypatch):
    for slot_id, hour in zip(range(101, 104), range(11, 14)):
        future_slot(court_db, slot_id, hour)
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW)
    original = create_session(court_db, 8, [101, 102], "selection-original")
    create_session(court_db, 9, [103], "selection-other")

    with pytest.raises(HTTPException) as error:
        replace_selection(court_db, original["hold_session_id"], 8, [102, 103], "selection-conflict")

    assert error.value.status_code == 409
    current = get_session(court_db, original["hold_session_id"], 8)
    assert sorted(current["held_slot_ids"]) == [101, 102]
    assert court_db.get(TimeSlot, 101).status == "HOLD"
    assert court_db.get(TimeSlot, 102).status == "HOLD"
    assert court_db.get(TimeSlot, 103).status == "HOLD"


@pytest.mark.skip(reason="The current Court service has no per-slot release operation")
def test_release_one_then_release_remaining_and_terminal_session(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    created = create_session(court_db, 8, [101, 102], "create-key-1")
    released = release_slot(court_db, created["hold_session_id"], 101, 8, "release-one")
    assert court_db.get(TimeSlot, 101).status == "AVAILABLE"
    assert court_db.get(TimeSlot, 102).status == "HOLD"
    assert [slot["status"] for slot in released["slots"]] == ["RELEASED", "HELD"]

    whole = release_session(court_db, created["hold_session_id"], 8, "release-all")
    assert whole["status"] == "RELEASED"
    assert court_db.get(TimeSlot, 102).status == "AVAILABLE"
    assert release_session(court_db, created["hold_session_id"], 8, "release-all-retry")["status"] == "RELEASED"
    with pytest.raises(HTTPException) as error:
        add_slots(court_db, created["hold_session_id"], 8, [101], "add-after-release")
    assert error.value.status_code == 409


@pytest.mark.skip(reason="The current Court service has no per-slot release operation")
def test_stale_release_cannot_release_slot_reheld_by_new_session(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    old = create_one(court_db, monkeypatch)
    old_model = court_db.get(HoldSession, old["hold_session_id"])
    old_model.expires_at = NOW.replace(tzinfo=None) - timedelta(seconds=1)
    court_db.commit()
    assert expire_due_sessions(court_db, NOW) == 1

    new = create_session(court_db, 9, [101], "create-key-new")
    stale = release_slot(court_db, old["hold_session_id"], 101, 8, "old-release-new-key")
    assert stale["status"] == "EXPIRED"
    assert court_db.get(TimeSlot, 101).status == "HOLD"
    assert court_db.scalar(select(HoldSessionSlot).where(HoldSessionSlot.active_slot_id == 101)).session_id == new["hold_session_id"]


def test_claim_freezes_session_and_confirm_is_atomic_idempotent(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    created = create_session(court_db, 8, [101, 102], "create-key-1")
    expected = [101, 102]
    claimed = claim_session(court_db, created["hold_session_id"], 8, expected, "claim-key")
    assert claimed["status"] == "CHECKOUT"

    confirmed = confirm_session(court_db, created["hold_session_id"], 8, expected, "confirm-key")
    assert confirmed["status"] == "CONFIRMED"
    assert court_db.get(TimeSlot, 101).status == "CONFIRMED"
    assert court_db.get(TimeSlot, 102).status == "CONFIRMED"
    assert confirm_session(court_db, created["hold_session_id"], 8, expected, "confirm-retry")["status"] == "CONFIRMED"


def _create_confirmed_session(db, slot_ids=(101, 102)):
    created = create_session(db, 8, list(slot_ids), f"create-confirmed-{slot_ids[0]}")
    claim_session(db, created["hold_session_id"], 8, list(slot_ids), f"claim-confirmed-{slot_ids[0]}")
    confirm_session(db, created["hold_session_id"], 8, list(slot_ids), f"confirm-confirmed-{slot_ids[0]}")
    return created


def test_cancel_confirmed_session_releases_all_slots_atomically(court_db):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    created = _create_confirmed_session(court_db)
    versions_before = {slot_id: court_db.get(TimeSlot, slot_id).version for slot_id in (101, 102)}

    result = cancel_confirmed_session(court_db, created["hold_session_id"], 8, "cancel-confirmed")

    assert result["status"] == "RELEASED"
    assert all(item["status"] == "RELEASED" for item in result["slots"])
    assert court_db.get(HoldSession, created["hold_session_id"]).status == "RELEASED"
    for slot_id in (101, 102):
        slot = court_db.get(TimeSlot, slot_id)
        membership = court_db.get(HoldSessionSlot, (created["hold_session_id"], slot_id))
        assert slot.status == "AVAILABLE"
        assert slot.hold_expires_at is None
        assert slot.version == versions_before[slot_id] + 1
        assert membership.state == "RELEASED"
        assert membership.active_slot_id is None


@pytest.mark.skip(reason="The current Court service has no per-slot release operation")
def test_cancel_confirmed_session_allows_previously_released_membership(court_db):
    for slot_id, hour in ((101, 11), (102, 13), (103, 15)):
        future_slot(court_db, slot_id, hour)
    created = create_session(court_db, 8, [101, 102, 103], "mixed-cancel-create")
    release_slot(court_db, created["hold_session_id"], 102, 8, "mixed-cancel-release-one")
    released_slot_version = court_db.get(TimeSlot, 102).version
    claim_session(court_db, created["hold_session_id"], 8, [101, 103], "mixed-cancel-claim")
    confirmed = confirm_session(
        court_db, created["hold_session_id"], 8, [101, 103], "mixed-cancel-confirm"
    )
    assert [item["status"] for item in confirmed["slots"]] == [
        "CONFIRMED", "RELEASED", "CONFIRMED"
    ]
    versions_before_cancel = {
        slot_id: court_db.get(TimeSlot, slot_id).version for slot_id in (101, 103)
    }

    result = cancel_confirmed_session(
        court_db, created["hold_session_id"], 8, "mixed-cancel-key"
    )

    assert result["status"] == "RELEASED"
    assert [item["status"] for item in result["slots"]] == [
        "RELEASED", "RELEASED", "RELEASED"
    ]
    assert court_db.get(HoldSession, created["hold_session_id"]).status == "RELEASED"
    for slot_id in (101, 103):
        slot = court_db.get(TimeSlot, slot_id)
        membership = court_db.get(HoldSessionSlot, (created["hold_session_id"], slot_id))
        assert slot.status == "AVAILABLE"
        assert slot.version == versions_before_cancel[slot_id] + 1
        assert membership.state == "RELEASED"
        assert membership.active_slot_id is None
    released_membership = court_db.get(HoldSessionSlot, (created["hold_session_id"], 102))
    assert released_membership.state == "RELEASED"
    assert released_membership.active_slot_id is None
    assert court_db.get(TimeSlot, 102).status == "AVAILABLE"
    assert court_db.get(TimeSlot, 102).version == released_slot_version

    replay = cancel_confirmed_session(
        court_db, created["hold_session_id"], 8, "mixed-cancel-key"
    )
    assert replay == result
    assert all(court_db.get(TimeSlot, slot_id).status == "AVAILABLE" for slot_id in (101, 102, 103))
    with pytest.raises(HTTPException) as late_confirmation:
        confirm_session(
            court_db, created["hold_session_id"], 8, [101, 103], "mixed-cancel-confirm"
        )
    assert late_confirmation.value.status_code == 409
    assert court_db.get(HoldSession, created["hold_session_id"]).status == "RELEASED"


def test_cancel_confirmed_rejects_unsupported_membership_without_partial_changes(court_db):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    created = _create_confirmed_session(court_db)
    second_membership = court_db.get(HoldSessionSlot, (created["hold_session_id"], 102))
    second_membership.state = "UNSUPPORTED"
    court_db.commit()
    initial = {
        slot_id: (court_db.get(TimeSlot, slot_id).status, court_db.get(TimeSlot, slot_id).version)
        for slot_id in (101, 102)
    }

    with pytest.raises(HTTPException) as error:
        cancel_confirmed_session(
            court_db, created["hold_session_id"], 8, "cancel-unsupported-membership"
        )

    assert error.value.status_code == 409
    assert court_db.get(HoldSession, created["hold_session_id"]).status == "CONFIRMED"
    assert {
        slot_id: (court_db.get(TimeSlot, slot_id).status, court_db.get(TimeSlot, slot_id).version)
        for slot_id in (101, 102)
    } == initial
    assert court_db.get(HoldSessionSlot, (created["hold_session_id"], 101)).state == "CONFIRMED"
    assert court_db.get(HoldSessionSlot, (created["hold_session_id"], 102)).state == "UNSUPPORTED"


@pytest.mark.parametrize("initial_state", ["ACTIVE", "CHECKOUT"])
def test_cancel_confirmed_rejects_non_confirmed_session_without_changes(court_db, initial_state):
    future_slot(court_db, 101, 11)
    created = create_session(court_db, 8, [101], "cancel-reject-create")
    if initial_state == "CHECKOUT":
        claim_session(court_db, created["hold_session_id"], 8, [101], "cancel-reject-claim")
    slot_version = court_db.get(TimeSlot, 101).version

    with pytest.raises(HTTPException) as error:
        cancel_confirmed_session(court_db, created["hold_session_id"], 8, "cancel-not-confirmed")

    assert error.value.status_code == 409
    assert court_db.get(HoldSession, created["hold_session_id"]).status == initial_state
    assert court_db.get(TimeSlot, 101).status == "HOLD"
    assert court_db.get(TimeSlot, 101).version == slot_version


def test_cancel_confirmed_retry_is_idempotent(court_db):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    created = _create_confirmed_session(court_db)
    versions_before = {slot_id: court_db.get(TimeSlot, slot_id).version for slot_id in (101, 102)}

    first = cancel_confirmed_session(court_db, created["hold_session_id"], 8, "cancel-confirmed-retry")
    replay = cancel_confirmed_session(court_db, created["hold_session_id"], 8, "cancel-confirmed-retry")
    replay_with_new_key = cancel_confirmed_session(court_db, created["hold_session_id"], 8, "cancel-confirmed-new-key")

    assert replay == first
    assert replay_with_new_key["status"] == "RELEASED"
    assert court_db.query(HoldSessionSlot).count() == 2
    assert all(
        court_db.get(TimeSlot, slot_id).version == versions_before[slot_id] + 1
        for slot_id in (101, 102)
    )


def test_cancel_confirmed_checks_customer_ownership(court_db):
    future_slot(court_db, 101, 11)
    created = _create_confirmed_session(court_db, (101,))

    with pytest.raises(HTTPException) as error:
        cancel_confirmed_session(court_db, created["hold_session_id"], 999, "wrong-customer-cancel")

    assert error.value.status_code == 403
    assert court_db.get(HoldSession, created["hold_session_id"]).status == "CONFIRMED"
    assert court_db.get(TimeSlot, 101).status == "CONFIRMED"


def test_cancel_confirmed_inconsistent_membership_does_not_partially_release(court_db):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    created = _create_confirmed_session(court_db)
    second = court_db.get(TimeSlot, 102)
    second.status = "AVAILABLE"  # Simulate a corrupted Court row.
    court_db.commit()
    first_version = court_db.get(TimeSlot, 101).version

    with pytest.raises(HTTPException) as error:
        cancel_confirmed_session(court_db, created["hold_session_id"], 8, "cancel-inconsistent")

    assert error.value.status_code == 409
    assert court_db.get(HoldSession, created["hold_session_id"]).status == "CONFIRMED"
    assert court_db.get(TimeSlot, 101).status == "CONFIRMED"
    assert court_db.get(TimeSlot, 101).version == first_version
    assert court_db.get(TimeSlot, 102).status == "AVAILABLE"
    assert court_db.get(HoldSessionSlot, (created["hold_session_id"], 101)).state == "CONFIRMED"


def test_late_confirm_retry_cannot_replay_confirmation_after_cancellation(court_db):
    future_slot(court_db, 101, 11)
    created = _create_confirmed_session(court_db, (101,))
    cancel_confirmed_session(court_db, created["hold_session_id"], 8, "cancel-after-confirm")

    with pytest.raises(HTTPException) as error:
        confirm_session(court_db, created["hold_session_id"], 8, [101], "confirm-confirmed-101")

    assert error.value.status_code == 409
    assert court_db.get(HoldSession, created["hold_session_id"]).status == "RELEASED"
    assert court_db.get(TimeSlot, 101).status == "AVAILABLE"


def test_cancel_confirmed_internal_route_uses_owner_body_and_idempotency_header(court_db):
    future_slot(court_db, 101, 11)
    created = _create_confirmed_session(court_db, (101,))
    app = FastAPI()
    app.include_router(internal.router)

    def override_db():
        yield court_db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[verify_internal_token] = lambda: None
    response = TestClient(app).post(
        f"/internal/api/v1/hold-sessions/{created['hold_session_id']}/cancel-confirmed",
        headers={"Idempotency-Key": "cancel-confirmed-route"},
        json={"customer_id": 8},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "RELEASED"
    assert response.json()["slots"][0]["status"] == "RELEASED"
    app.dependency_overrides.clear()


def test_checkout_session_can_be_released_atomically_and_cannot_be_confirmed(court_db):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    created = create_session(court_db, 8, [101, 102], "checkout-release-create")
    claim_session(court_db, created["hold_session_id"], 8, [101, 102], "checkout-release-claim")

    released = release_session(court_db, created["hold_session_id"], 8, "checkout-release-all")
    assert released["status"] == "RELEASED"
    assert all(item["status"] == "RELEASED" for item in released["slots"])
    assert all(court_db.get(TimeSlot, slot_id).status == "AVAILABLE" for slot_id in (101, 102))
    assert all(
        item.state == "RELEASED" and item.active_slot_id is None
        for item in court_db.scalars(select(HoldSessionSlot).where(HoldSessionSlot.session_id == created["hold_session_id"]))
    )
    assert release_session(court_db, created["hold_session_id"], 8, "checkout-release-retry")["status"] == "RELEASED"
    with pytest.raises(HTTPException) as error:
        confirm_session(court_db, created["hold_session_id"], 8, [101, 102], "confirm-after-release")
    assert error.value.status_code == 409


def test_confirmation_rejects_inconsistent_ownership_without_partial_confirm(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    created = create_session(court_db, 8, [101, 102], "create-key-1")
    claim_session(court_db, created["hold_session_id"], 8, [101, 102], "claim-key")
    second = court_db.get(TimeSlot, 102)
    second.status = "AVAILABLE"  # Simulate an inconsistent/corrupted Court row.
    court_db.commit()

    with pytest.raises(HTTPException) as error:
        confirm_session(court_db, created["hold_session_id"], 8, [101, 102], "confirm-corrupt")

    assert error.value.status_code == 409
    assert court_db.get(TimeSlot, 101).status == "HOLD"
    assert court_db.get(TimeSlot, 102).status == "AVAILABLE"
    assert court_db.get(HoldSession, created["hold_session_id"]).status == "CHECKOUT"


def test_expired_checkout_cannot_be_confirmed_before_worker_iteration(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    created = create_one(court_db, monkeypatch)
    claim_session(court_db, created["hold_session_id"], 8, [101], "claim-key")
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW + timedelta(minutes=10))

    with pytest.raises(HTTPException) as error:
        confirm_session(court_db, created["hold_session_id"], 8, [101], "confirm-late")

    assert error.value.status_code == 409
    assert court_db.get(HoldSession, created["hold_session_id"]).status == "EXPIRED"
    assert court_db.get(TimeSlot, 101).status == "AVAILABLE"


def test_legacy_single_slot_mutations_cannot_change_session_owned_slots(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    created = create_one(court_db, monkeypatch)
    from app.routers.internal import internal_confirm_slot, internal_hold_slot, internal_release_slot
    from app.schemas import SlotHoldRequest

    for operation in (
        lambda: internal_hold_slot(101, SlotHoldRequest(), court_db),
        lambda: internal_confirm_slot(101, court_db),
        lambda: internal_release_slot(101, court_db),
    ):
        with pytest.raises(HTTPException) as error:
            operation()
        assert error.value.status_code == 409
    assert get_session(court_db, created["hold_session_id"])["status"] == "ACTIVE"
    assert court_db.get(TimeSlot, 101).status == "HOLD"


def test_expiry_worker_releases_all_due_sessions_but_not_active_sessions(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    future_slot(court_db, 103, 15)
    expired = create_session(court_db, 8, [101, 102], "create-old")
    active = create_session(court_db, 9, [103], "create-active")
    old_model = court_db.get(HoldSession, expired["hold_session_id"])
    old_model.expires_at = NOW.replace(tzinfo=None) - timedelta(seconds=1)
    court_db.commit()

    count = expire_due_sessions(court_db, NOW)

    assert count == 1
    assert court_db.get(HoldSession, expired["hold_session_id"]).status == "EXPIRED"
    assert court_db.get(TimeSlot, 101).status == "AVAILABLE"
    assert court_db.get(TimeSlot, 102).status == "AVAILABLE"
    assert court_db.get(HoldSession, active["hold_session_id"]).status == "ACTIVE"
    assert court_db.get(TimeSlot, 103).status == "HOLD"


def test_expiry_recovery_after_worker_restart_and_repeated_passes_preserve_new_owner(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    expired = create_one(court_db, monkeypatch)
    old_session = court_db.get(HoldSession, expired["hold_session_id"])
    old_session.expires_at = NOW.replace(tzinfo=None) - timedelta(seconds=1)
    court_db.commit()

    # No worker ran while the service was stopped; its next pass recovers the due session.
    assert expire_due_sessions(court_db, NOW) == 1
    assert expire_due_sessions(court_db, NOW) == 0
    assert court_db.get(HoldSession, expired["hold_session_id"]).status == "EXPIRED"

    newer = create_session(court_db, 9, [101], "restart-new-owner")
    assert expire_due_sessions(court_db, NOW) == 0
    assert court_db.get(HoldSession, newer["hold_session_id"]).status == "ACTIVE"
    assert court_db.get(TimeSlot, 101).status == "HOLD"
    assert court_db.scalar(select(HoldSessionSlot).where(HoldSessionSlot.active_slot_id == 101)).session_id == newer["hold_session_id"]


@pytest.mark.parametrize("mysql_error_number", [1205, 1213])
def test_retry_wrapper_retries_whole_transaction_for_mysql_timeout_and_deadlock(monkeypatch, mysql_error_number):
    class DummyDB:
        rollbacks = 0

        def rollback(self):
            self.rollbacks += 1

    db = DummyDB()
    calls = 0

    def operation(session):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OperationalError("statement", {}, Exception(mysql_error_number, "retryable lock error"))
        return "complete transaction retried"

    monkeypatch.setattr("app.hold_sessions.sleep", lambda _: None)
    assert _retry_transaction(operation)(db) == "complete transaction retried"
    assert calls == 2
    assert db.rollbacks == 1


def test_retry_wrapper_recognizes_mysql_serialization_sqlstate(monkeypatch):
    class DummyDB:
        rollbacks = 0

        def rollback(self):
            self.rollbacks += 1

    class SerializationFailure(Exception):
        sqlstate = "40001"

    db = DummyDB()
    calls = 0

    def operation(session):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OperationalError("statement", {}, SerializationFailure("serialization failure"))
        return "complete transaction retried"

    monkeypatch.setattr("app.hold_sessions.sleep", lambda _: None)
    assert _retry_transaction(operation)(db) == "complete transaction retried"
    assert calls == 2
    assert db.rollbacks == 1


def test_retry_wrapper_is_bounded_to_three_complete_attempts(monkeypatch):
    class DummyDB:
        rollbacks = 0

        def rollback(self):
            self.rollbacks += 1

    db = DummyDB()
    calls = 0

    def always_deadlocks(session):
        nonlocal calls
        calls += 1
        raise OperationalError("statement", {}, Exception(1213, "deadlock"))

    monkeypatch.setattr("app.hold_sessions.sleep", lambda _: None)
    with pytest.raises(OperationalError):
        _retry_transaction(always_deadlocks)(db)
    assert calls == 3
    assert db.rollbacks == 3


def test_retry_wrapper_does_not_retry_unique_constraint_errors():
    class DummyDB:
        def rollback(self):
            raise AssertionError("retry wrapper must not handle integrity errors")

    calls = 0

    def duplicate_key(session):
        nonlocal calls
        calls += 1
        raise IntegrityError("insert", {}, Exception("duplicate key"))

    with pytest.raises(IntegrityError):
        _retry_transaction(duplicate_key)(DummyDB())
    assert calls == 1


def test_fastapi_lifespan_starts_and_stops_expiry_worker(monkeypatch, tmp_path):
    import sys
    from types import ModuleType

    from app.database import Base
    from app.config import settings

    monkeypatch.setattr(Base.metadata, "create_all", lambda bind: None)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    cloudinary = ModuleType("cloudinary")
    cloudinary.config = lambda **kwargs: None
    uploader = ModuleType("cloudinary.uploader")
    uploader.upload = lambda *args, **kwargs: None
    cloudinary.uploader = uploader
    monkeypatch.setitem(sys.modules, "cloudinary", cloudinary)
    monkeypatch.setitem(sys.modules, "cloudinary.uploader", uploader)
    import app.main as main

    class FakeStopEvent:
        def __init__(self):
            self.is_set = False

        def set(self):
            self.is_set = True

    class FakeThread:
        instance = None

        def __init__(self, target, args, name, daemon):
            self.target = target
            self.args = args
            self.name = name
            self.daemon = daemon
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

    async def fake_to_thread(function, *args):
        return function(*args)

    monkeypatch.setattr(main.asyncio, "to_thread", fake_to_thread)

    async def exercise_lifespan():
        async with main.lifespan(main.app):
            worker = FakeThread.instance
            assert worker.started
            assert worker.target is main.expiry_worker_loop
            assert worker.args == (stop_event,)
            assert worker.daemon
            assert not stop_event.is_set
        assert stop_event.is_set
        assert FakeThread.instance.joined
        assert FakeThread.instance.timeout == 5

    asyncio.run(exercise_lifespan())


def test_api_uses_internal_auth_and_returns_utc_expiry(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW)
    app = FastAPI()
    app.include_router(internal.router)

    def override_db():
        yield court_db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[verify_internal_token] = lambda: None
    response = TestClient(app).post(
        "/internal/api/v1/hold-sessions",
        headers={"Idempotency-Key": "api-create-key"},
        json={"customer_id": 8, "slot_ids": [101]},
    )

    assert response.status_code == 201
    assert response.json()["expires_at"] == "2026-11-28T03:10:00Z"
    assert response.json()["slots"][0]["slot_id"] == 101


def test_claim_expired_before_worker_runs_rejects_and_releases(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    created = create_one(court_db, monkeypatch)
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW + timedelta(minutes=10))

    with pytest.raises(HTTPException) as error:
        claim_session(court_db, created["hold_session_id"], 8, [101], "claim-expired")

    assert error.value.status_code == 409
    assert court_db.get(HoldSession, created["hold_session_id"]).status == "EXPIRED"
    assert court_db.get(TimeSlot, 101).status == "AVAILABLE"


def test_release_after_expiry_records_expired_not_released(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    future_slot(court_db, 102, 13)
    created = create_session(court_db, 8, [101, 102], "create-expiring")
    monkeypatch.setattr("app.hold_sessions.utc_now", lambda: NOW + timedelta(minutes=10))

    result = release_session(court_db, created["hold_session_id"], 8, "release-expired")

    assert result["status"] == "EXPIRED"
    assert all(slot["status"] == "RELEASED" for slot in result["slots"])
    assert court_db.get(TimeSlot, 101).status == "AVAILABLE"
    assert court_db.get(TimeSlot, 102).status == "AVAILABLE"
    assert release_session(court_db, created["hold_session_id"], 8, "release-expired-retry")["status"] == "EXPIRED"


def test_public_slot_expiry_cleanup_skips_session_owned_holds_and_preserves_response(court_db, monkeypatch):
    future_slot(court_db, 101, 11)
    legacy = future_slot(court_db, 102, 12)
    legacy.status = "HOLD"
    legacy.hold_expires_at = datetime(2026, 11, 28, 9, 50)
    court_db.commit()
    created = create_one(court_db, monkeypatch, slot_id=101)
    session = court_db.get(HoldSession, created["hold_session_id"])
    session.expires_at = (NOW - timedelta(minutes=10)).replace(tzinfo=None)
    session_slot = court_db.get(TimeSlot, 101)
    session_slot.hold_expires_at = datetime(2026, 11, 28, 9, 50)
    court_db.commit()

    class FrozenDateTime:
        @staticmethod
        def now(tz=None):
            return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)

    monkeypatch.setattr(public, "datetime", FrozenDateTime)
    monkeypatch.setattr(public, "expire_due_sessions", lambda db: 0)  # Simulate another worker holding the session lock.

    result = public.get_court_slots(3, date(2026, 11, 28), court_db)

    assert court_db.get(TimeSlot, 101).status == "HOLD"
    assert court_db.get(HoldSessionSlot, (created["hold_session_id"], 101)).state == "HELD"
    assert court_db.get(TimeSlot, 102).status == "AVAILABLE"
    assert [slot.id for slot in result] == [101, 102]
    assert all(hasattr(slot, "hold_expires_at") and hasattr(slot, "version") for slot in result)
    assert result[0].slot_date == date(2026, 11, 28)
    assert result[0].start_time == time(11, 0)
    assert result[0].hold_expires_at.utcoffset() == timedelta(hours=7)


@pytest.mark.parametrize("day_offset", [-1, 0, 1], ids=["past", "today", "future"])
def test_public_slot_listing_accepts_past_current_and_future_dates(court_db, monkeypatch, day_offset):
    from fastapi import FastAPI
    from zoneinfo import ZoneInfo

    target_date = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date() + timedelta(days=day_offset)
    app = FastAPI()
    app.include_router(public.router)

    def override_db():
        yield court_db

    app.dependency_overrides[public.get_db] = override_db
    monkeypatch.setattr(public, "expire_due_sessions", lambda db: 0)

    response = TestClient(app).get(
        f"/api/v1/courts/3/slots?date={target_date.isoformat()}"
    )

    assert response.status_code == 200, response.text
    assert response.json() == []
