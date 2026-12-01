from __future__ import annotations

import hashlib
import json
import logging
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from functools import wraps
from time import sleep
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import Court, HoldOperation, HoldSession, HoldSessionSlot, SportCategory, TimeSlot, Venue

logger = logging.getLogger(__name__)
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
HOLD_DURATION = timedelta(minutes=10)
EXPIRY_POLL_SECONDS = 45
TRANSACTION_RETRY_ATTEMPTS = 3
TRANSACTION_RETRY_BACKOFF_SECONDS = 0.05


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _is_retryable_lock_error(error: OperationalError) -> bool:
    original = error.orig
    args = getattr(original, "args", ())
    error_number = args[0] if args and isinstance(args[0], int) else None
    sqlstate = getattr(original, "sqlstate", None) or getattr(original, "sql_state", None)
    return error_number in {1205, 1213} or sqlstate == "40001"


def _retry_transaction(operation):
    """Retry an entire operation after MySQL aborts its transaction."""
    @wraps(operation)
    def wrapped(*args, **kwargs):
        db = kwargs.get("db") or args[0]
        for attempt in range(TRANSACTION_RETRY_ATTEMPTS):
            try:
                return operation(*args, **kwargs)
            except OperationalError as exc:
                db.rollback()
                if not _is_retryable_lock_error(exc) or attempt + 1 == TRANSACTION_RETRY_ATTEMPTS:
                    raise
                delay = TRANSACTION_RETRY_BACKOFF_SECONDS * (attempt + 1)
                logger.warning(
                    "Retrying Court HOLD transaction after lock error (%s), attempt %s/%s",
                    getattr(exc.orig, "args", ("unknown",))[0],
                    attempt + 1,
                    TRANSACTION_RETRY_ATTEMPTS,
                )
                sleep(delay)
        raise RuntimeError("Unreachable transaction retry state")
    return wrapped


def _db_utc(value: datetime) -> datetime:
    """MySQL DATETIME has no zone; persist an explicitly normalized UTC value."""
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _aware_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _slot_start_utc(slot: TimeSlot) -> datetime:
    local_start = datetime.combine(slot.slot_date, slot.start_time).replace(tzinfo=VN_TZ)
    return local_start.astimezone(timezone.utc)


def _legacy_expiry_utc(slot: TimeSlot) -> datetime | None:
    if slot.hold_expires_at is None:
        return None
    # Existing singleton holds store this column as naive HCMC wall time.
    return slot.hold_expires_at.replace(tzinfo=VN_TZ).astimezone(timezone.utc)


def _payload_hash(operation_type: str, payload: dict) -> str:
    canonical = json.dumps(
        {"operation": operation_type, "payload": payload},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _replay(
    db: Session,
    key: str,
    operation_type: str,
    digest: str,
    *,
    current_read: bool = False,
) -> dict | None:
    if current_read:
        # A locking read sees a row committed while this transaction waited
        # for slot/session locks, even under MySQL REPEATABLE READ.
        operation = db.scalar(
            select(HoldOperation)
            .where(HoldOperation.idempotency_key == key)
            .with_for_update()
        )
    else:
        operation = db.get(HoldOperation, key)
    if operation is None:
        return None
    if operation.operation_type != operation_type or operation.payload_hash != digest:
        raise HTTPException(409, "Idempotency key was reused with a different operation or payload")
    return operation.response_payload


def _save_operation(
    db: Session,
    key: str,
    operation_type: str,
    digest: str,
    session_id: str | None,
    response: dict,
) -> None:
    db.add(
        HoldOperation(
            idempotency_key=key,
            operation_type=operation_type,
            payload_hash=digest,
            session_id=session_id,
            response_payload=response,
            created_at=_db_utc(utc_now()),
        )
    )


def _complete_operation(
    db: Session,
    key: str,
    operation_type: str,
    digest: str,
    session_id: str,
    response_builder,
) -> dict:
    try:
        db.flush()
        response = response_builder()
        _save_operation(db, key, operation_type, digest, session_id, response)
        db.commit()
        return response
    except IntegrityError as exc:
        return _resolve_integrity_replay(db, key, operation_type, digest, exc)


def _resolve_integrity_replay(
    db: Session, key: str, operation_type: str, digest: str, exc: IntegrityError
) -> dict:
    db.rollback()
    try:
        replay = _replay(db, key, operation_type, digest)
    except HTTPException:
        raise
    if replay is not None:
        return replay
    raise HTTPException(409, "A requested slot is no longer available") from exc


def _session_slots(db: Session, session_id: str) -> list[HoldSessionSlot]:
    return list(
        db.scalars(
            select(HoldSessionSlot)
            .where(HoldSessionSlot.session_id == session_id)
            .order_by(HoldSessionSlot.slot_date, HoldSessionSlot.start_time, HoldSessionSlot.slot_id)
        )
    )


def _snapshot(session: HoldSession, memberships: list[HoldSessionSlot]) -> dict:
    return {
        "hold_session_id": session.id,
        "customer_id": int(session.customer_id),
        "status": session.status,
        "created_at": _aware_utc(session.created_at).isoformat().replace("+00:00", "Z"),
        "expires_at": _aware_utc(session.expires_at).isoformat().replace("+00:00", "Z"),
        "version": session.version,
        "slots": [
            {
                "slot_id": int(item.slot_id),
                "court_id": int(item.court_id),
                "venue_id": int(item.venue_id),
                "slot_date": item.slot_date.isoformat(),
                "start_time": item.start_time.isoformat(),
                "end_time": item.end_time.isoformat(),
                "price_per_hour": str(item.price_per_hour),
                "total_amount": str(item.total_amount),
                "status": item.state,
            }
            for item in memberships
        ],
    }


def _lock_slots(db: Session, slot_ids: list[int]) -> dict[int, TimeSlot]:
    rows = list(
        db.scalars(
            select(TimeSlot)
            .where(TimeSlot.id.in_(slot_ids))
            .order_by(TimeSlot.id.asc())
            .with_for_update()
        )
    )
    return {int(row.id): row for row in rows}


def _lock_session_and_slots(
    db: Session, session_id: str, extra_slot_ids: list[int] | None = None
) -> tuple[HoldSession, list[HoldSessionSlot], dict[int, TimeSlot]]:
    # The session row serializes membership changes for this session. Membership
    # rows are deliberately not separately locked: every mutator takes this
    # parent lock first, then acquires the global slot set in ascending order.
    session = db.scalar(select(HoldSession).where(HoldSession.id == session_id).with_for_update())
    if session is None:
        raise HTTPException(404, "HOLD session not found")
    memberships = _session_slots(db, session_id)
    lock_ids = {int(item.slot_id) for item in memberships}
    lock_ids.update(extra_slot_ids or [])
    slot_rows = _lock_slots(db, sorted(lock_ids)) if lock_ids else {}
    # Re-read membership after acquiring the session lock. Mutations also lock
    # the session first, so this is the stable list for the operation.
    memberships = _session_slots(db, session_id)
    return session, memberships, slot_rows


def _expire_locked(
    db: Session,
    session: HoldSession,
    memberships: list[HoldSessionSlot],
    slot_rows: dict[int, TimeSlot],
    now: datetime,
) -> None:
    for membership in memberships:
        if membership.state != "HELD":
            continue
        slot = slot_rows.get(int(membership.slot_id))
        if slot and membership.active_slot_id == membership.slot_id and slot.status == "HOLD":
            slot.status = "AVAILABLE"
            slot.hold_expires_at = None
            slot.version += 1
        membership.state = "RELEASED"
        membership.active_slot_id = None
        membership.updated_at = _db_utc(now)
    session.status = "EXPIRED"
    session.version += 1


def _expire_due_sessions(db: Session, now: datetime | None = None, batch_size: int = 100) -> int:
    """Release expired sessions transactionally; safe to run from API and workers."""
    instant = _aware_utc(now or utc_now())
    db_now = _db_utc(instant)
    expired_ids = list(
        db.scalars(
            select(HoldSession.id)
            .where(
                HoldSession.status.in_(["ACTIVE", "CHECKOUT"]),
                HoldSession.expires_at <= db_now,
            )
            .order_by(HoldSession.expires_at, HoldSession.id)
            .limit(batch_size)
        )
    )
    count = 0
    for session_id in expired_ids:
        session = db.scalar(
            select(HoldSession)
            .where(HoldSession.id == session_id)
            .with_for_update(skip_locked=True)
        )
        if session is None or session.status not in {"ACTIVE", "CHECKOUT"}:
            continue
        memberships = _session_slots(db, session_id)
        slot_rows = _lock_slots(
            db,
            sorted(int(item.slot_id) for item in memberships if item.state == "HELD"),
        ) if any(item.state == "HELD" for item in memberships) else {}
        # Recheck after locking; a concurrent claim/release may have completed.
        if session.expires_at <= db_now and session.status in {"ACTIVE", "CHECKOUT"}:
            _expire_locked(db, session, memberships, slot_rows, instant)
            count += 1
    db.commit()
    return count


@_retry_transaction
def expire_due_sessions(db: Session, now: datetime | None = None, batch_size: int = 100) -> int:
    return _expire_due_sessions(db, now, batch_size)


def _expire_if_needed(
    db: Session,
    session: HoldSession,
    memberships: list[HoldSessionSlot],
    slot_rows: dict[int, TimeSlot],
    now: datetime,
) -> bool:
    if session.status in {"ACTIVE", "CHECKOUT"} and _aware_utc(session.expires_at) <= now:
        _expire_locked(db, session, memberships, slot_rows, now)
        db.commit()
        return True
    return False


def _owner_matches(session: HoldSession, customer_id: int) -> None:
    if int(session.customer_id) != customer_id:
        raise HTTPException(403, "HOLD session does not belong to this customer")


def _court_and_venue(db: Session, slot: TimeSlot) -> tuple[Court, Venue]:
    court = db.get(Court, slot.court_id)
    venue = db.get(Venue, court.venue_id) if court else None
    sport = db.get(SportCategory, court.sport_category_id) if court else None
    if court is None or venue is None:
        raise HTTPException(404, "Court or venue for slot was not found")
    if sport is None:
        raise HTTPException(404, "Sport category for court was not found")
    if court.status != "ACTIVE" or venue.status != "ACTIVE" or sport.status != "ACTIVE":
        raise HTTPException(409, "Court, venue, or sport is not active")
    return court, venue


def _validate_new_slot(
    db: Session,
    slot: TimeSlot,
    now: datetime,
    court_id: int,
    slot_date: date,
    session_id: str | None = None,
) -> tuple[Court, Venue, Decimal]:
    court, venue = _court_and_venue(db, slot)
    if int(slot.court_id) != court_id or slot.slot_date != slot_date:
        raise HTTPException(409, "All session slots must belong to the same court and HCMC local date")
    if slot.end_time <= slot.start_time:
        raise HTTPException(409, "Slot interval is invalid")
    if _slot_start_utc(slot) <= now:
        raise HTTPException(409, "Time slot has already started")
    owner = db.scalar(
        select(HoldSessionSlot).where(HoldSessionSlot.active_slot_id == slot.id)
    )
    if owner is not None and owner.session_id != session_id:
        raise HTTPException(409, "Time slot is held by another session")
    if slot.status == "HOLD":
        expiry = _legacy_expiry_utc(slot)
        if expiry is None or expiry > now or owner is not None:
            raise HTTPException(409, "Time slot is no longer available")
    elif slot.status != "AVAILABLE":
        raise HTTPException(409, "Time slot is no longer available")
    duration_hours = Decimal(str((
        datetime.combine(slot.slot_date, slot.end_time)
        - datetime.combine(slot.slot_date, slot.start_time)
    ).total_seconds() / 3600))
    amount = (court.price_per_hour * duration_hours).quantize(Decimal("0.01"))
    return court, venue, amount


def _record_hold(
    db: Session,
    session: HoldSession,
    slot: TimeSlot,
    court: Court,
    venue: Venue,
    amount: Decimal,
    now: datetime,
    state: str = "HELD",
) -> None:
    expiry_utc = _aware_utc(session.expires_at)
    expiry_local_naive = expiry_utc.astimezone(VN_TZ).replace(tzinfo=None)
    membership = db.get(HoldSessionSlot, (session.id, slot.id))
    if membership is None:
        membership = HoldSessionSlot(
            session_id=session.id,
            slot_id=slot.id,
            active_slot_id=slot.id,
            state=state,
            court_id=court.id,
            venue_id=venue.id,
            slot_date=slot.slot_date,
            start_time=slot.start_time,
            end_time=slot.end_time,
            price_per_hour=court.price_per_hour,
            total_amount=amount,
            created_at=_db_utc(now),
            updated_at=_db_utc(now),
        )
        db.add(membership)
    else:
        membership.active_slot_id = slot.id
        membership.state = state
        membership.court_id = court.id
        membership.venue_id = venue.id
        membership.slot_date = slot.slot_date
        membership.start_time = slot.start_time
        membership.end_time = slot.end_time
        membership.price_per_hour = court.price_per_hour
        membership.total_amount = amount
        membership.updated_at = _db_utc(now)
    slot.status = "HOLD"
    slot.hold_expires_at = expiry_local_naive
    slot.version += 1


def _held_ids(memberships: list[HoldSessionSlot]) -> list[int]:
    return sorted(int(item.slot_id) for item in memberships if item.state == "HELD")


@_retry_transaction
def create_session(
    db: Session,
    customer_id: int,
    slot_ids: list[int],
    idempotency_key: str,
    enforce_customer_limits: bool = True,
) -> dict:
    if len(slot_ids) != len(set(slot_ids)):
        raise HTTPException(422, "Duplicate slot IDs are not allowed")
    if enforce_customer_limits and len(slot_ids) > 5:
        raise HTTPException(422, "A booking can hold at most five slots")
    canonical_ids = sorted(slot_ids)
    op_type = "CREATE"
    payload = {
        "customer_id": customer_id,
        "slot_ids": canonical_ids,
        "enforce_customer_limits": enforce_customer_limits,
    }
    digest = _payload_hash(op_type, payload)
    replay = _replay(db, idempotency_key, op_type, digest)
    if replay is not None:
        return replay

    now = utc_now()
    # The outer create_session retry owns this full operation; avoid nesting a
    # second three-attempt retry around the expiry transaction.
    _expire_due_sessions(db, now)

    if enforce_customer_limits:
        # Lock the indexed customer range as well as existing rows. On MySQL's
        # default InnoDB isolation this serializes concurrent first-time HOLD
        # creation for the same customer, even when no session row exists yet.
        db.scalars(
            select(HoldSession)
            .where(HoldSession.customer_id == customer_id)
            .order_by(HoldSession.id)
            .with_for_update()
        ).all()
    replay = _replay(db, idempotency_key, op_type, digest, current_read=True)
    if replay is not None:
        return replay

    if enforce_customer_limits:
        active_session = db.scalar(
            select(HoldSession.id)
            .where(
                HoldSession.customer_id == customer_id,
                HoldSession.status.in_(("ACTIVE", "CHECKOUT")),
            )
            .limit(1)
            .with_for_update()
        )
        if active_session is not None:
            raise HTTPException(
                409,
                "You already have an active HOLD session. Continue or wait for it to expire before starting another booking.",
            )

    slots = _lock_slots(db, canonical_ids)
    if len(slots) != len(canonical_ids):
        raise HTTPException(404, "One or more time slots were not found")
    validation_time = utc_now()
    first = slots[canonical_ids[0]]
    court_id, slot_date = int(first.court_id), first.slot_date
    validated = []
    for slot_id in canonical_ids:
        slot = slots[slot_id]
        court, venue, amount = _validate_new_slot(db, slot, validation_time, court_id, slot_date)
        validated.append((slot, court, venue, amount))

    if enforce_customer_limits:
        existing_reserved = db.scalar(
            select(func.count(HoldSessionSlot.slot_id))
            .join(HoldSession, HoldSession.id == HoldSessionSlot.session_id)
            .where(
                HoldSession.customer_id == customer_id,
                HoldSessionSlot.court_id == court_id,
                HoldSessionSlot.slot_date == slot_date,
                HoldSessionSlot.state.in_(("HELD", "CONFIRMED")),
            )
        ) or 0
        if int(existing_reserved) + len(canonical_ids) > 5:
            raise HTTPException(
                409,
                "You can reserve at most five slots for the same court on one day.",
            )

    # Start the fixed timer immediately before the successful HOLD transaction
    # is committed, after row locks and validation have completed.
    now = utc_now()
    expires_at = now + HOLD_DURATION
    session_id = str(uuid4())
    session = HoldSession(
        id=session_id,
        customer_id=customer_id,
        court_id=court_id,
        slot_date=slot_date,
        status="ACTIVE",
        created_at=_db_utc(now),
        expires_at=_db_utc(expires_at),
        version=1,
    )
    db.add(session)
    for slot, court, venue, amount in validated:
        _record_hold(db, session, slot, court, venue, amount, now)
    return _complete_operation(
        db, idempotency_key, op_type, digest, session_id,
        lambda: _snapshot(session, _session_slots(db, session_id)),
    )


@_retry_transaction
def get_session(db: Session, session_id: str, customer_id: int | None = None) -> dict:
    session = db.scalar(select(HoldSession).where(HoldSession.id == session_id).with_for_update())
    if session is None:
        raise HTTPException(404, "HOLD session not found")
    if customer_id is not None:
        _owner_matches(session, customer_id)
    memberships = _session_slots(db, session_id)
    slot_rows = _lock_slots(db, sorted(int(item.slot_id) for item in memberships)) if memberships else {}
    if _expire_if_needed(db, session, memberships, slot_rows, utc_now()):
        memberships = _session_slots(db, session_id)
    return _snapshot(session, memberships)


@_retry_transaction
def add_slots(
    db: Session,
    session_id: str,
    customer_id: int,
    slot_ids: list[int],
    idempotency_key: str,
) -> dict:
    if len(slot_ids) != len(set(slot_ids)):
        raise HTTPException(422, "Duplicate slot IDs are not allowed")
    canonical_ids = sorted(slot_ids)
    op_type = "ADD"
    payload = {"session_id": session_id, "customer_id": customer_id, "slot_ids": canonical_ids}
    digest = _payload_hash(op_type, payload)
    replay = _replay(db, idempotency_key, op_type, digest)
    if replay is not None:
        return replay

    session, memberships, session_slot_rows = _lock_session_and_slots(db, session_id, canonical_ids)
    replay = _replay(db, idempotency_key, op_type, digest, current_read=True)
    if replay is not None:
        return replay
    _owner_matches(session, customer_id)
    current_memberships = {int(item.slot_id): item for item in memberships}
    slots = {slot_id: session_slot_rows[slot_id] for slot_id in canonical_ids if slot_id in session_slot_rows}
    if len(slots) != len(canonical_ids):
        raise HTTPException(404, "One or more time slots were not found")
    now = utc_now()
    if _expire_if_needed(db, session, memberships, session_slot_rows, now):
        raise HTTPException(409, "HOLD session has expired")
    if session.status != "ACTIVE":
        raise HTTPException(409, "Only an ACTIVE session can add slots")
    new_slot_count = sum(
        1 for slot_id in canonical_ids
        if not (current_memberships.get(slot_id) and current_memberships[slot_id].state == "HELD")
    )
    existing_reserved = db.scalar(
        select(func.count(HoldSessionSlot.slot_id))
        .join(HoldSession, HoldSession.id == HoldSessionSlot.session_id)
        .where(
            HoldSession.customer_id == customer_id,
            HoldSessionSlot.court_id == int(session.court_id),
            HoldSessionSlot.slot_date == session.slot_date,
            HoldSessionSlot.state.in_(("HELD", "CONFIRMED")),
        )
    ) or 0
    if int(existing_reserved) + new_slot_count > 5:
        raise HTTPException(422, "You can reserve at most five slots for the same court on one day.")

    validated = []
    for slot_id in canonical_ids:
        membership = current_memberships.get(slot_id)
        if membership and membership.state == "HELD":
            raise HTTPException(409, "Slot is already selected in this session")
        slot = slots[slot_id]
        court, venue, amount = _validate_new_slot(
            db, slot, now, int(session.court_id), session.slot_date, session.id
        )
        validated.append((slot, court, venue, amount))

    for slot, court, venue, amount in validated:
        _record_hold(db, session, slot, court, venue, amount, now)
    session.version += 1
    return _complete_operation(
        db, idempotency_key, op_type, digest, session_id,
        lambda: _snapshot(session, _session_slots(db, session_id)),
    )


@_retry_transaction
def replace_slot(
    db: Session,
    session_id: str,
    old_slot_id: int,
    new_slot_id: int,
    customer_id: int,
    idempotency_key: str,
) -> dict:
    if old_slot_id == new_slot_id:
        raise HTTPException(422, "Choose a different time slot")
    op_type = "REPLACE_SLOT"
    payload = {
        "session_id": session_id,
        "old_slot_id": old_slot_id,
        "new_slot_id": new_slot_id,
        "customer_id": customer_id,
    }
    digest = _payload_hash(op_type, payload)
    replay = _replay(db, idempotency_key, op_type, digest)
    if replay is not None:
        return replay

    session, memberships, slot_rows = _lock_session_and_slots(db, session_id, [new_slot_id])
    replay = _replay(db, idempotency_key, op_type, digest, current_read=True)
    if replay is not None:
        return replay
    _owner_matches(session, customer_id)
    if new_slot_id not in slot_rows:
        raise HTTPException(404, "Replacement time slot was not found")

    by_id = {int(item.slot_id): item for item in memberships}
    old_membership = by_id.get(old_slot_id)
    old_slot = slot_rows.get(old_slot_id)
    new_slot = slot_rows[new_slot_id]
    if old_membership is None or old_slot is None:
        raise HTTPException(404, "Original selected slot was not found")
    now = utc_now()
    if _expire_if_needed(db, session, memberships, slot_rows, now):
        raise HTTPException(409, "HOLD session has expired")
    if session.status != "ACTIVE":
        raise HTTPException(409, "Slots can only be changed while the HOLD session is ACTIVE")
    if (
        old_membership.state != "HELD"
        or old_membership.active_slot_id != old_slot_id
        or old_slot.status != "HOLD"
    ):
        raise HTTPException(409, "Original slot is no longer held by this session")
    target_membership = by_id.get(new_slot_id)
    if target_membership is not None and target_membership.state in {"HELD", "CONFIRMED"}:
        raise HTTPException(409, "Replacement slot is already selected")
    court, venue, amount = _validate_new_slot(
        db, new_slot, now, int(session.court_id), session.slot_date, session.id
    )

    # Both slot rows are locked in ascending ID order. No intermediate state
    # is committed: if the replacement is unavailable, the original HOLD stays.
    old_slot.status = "AVAILABLE"
    old_slot.hold_expires_at = None
    old_slot.version += 1
    old_membership.state = "RELEASED"
    old_membership.active_slot_id = None
    old_membership.updated_at = _db_utc(now)
    _record_hold(db, session, new_slot, court, venue, amount, now)
    session.version += 1
    return _complete_operation(
        db, idempotency_key, op_type, digest, session_id,
        lambda: _snapshot(session, _session_slots(db, session_id)),
    )


@_retry_transaction
def replace_selection(
    db: Session, session_id: str, customer_id: int, desired_slot_ids: list[int], idempotency_key: str,
) -> dict:
    """Atomically reconcile the selected set without renewing the HOLD."""
    if not desired_slot_ids or len(desired_slot_ids) > 5:
        raise HTTPException(422, "Select between one and five time slots")
    if len(desired_slot_ids) != len(set(desired_slot_ids)):
        raise HTTPException(422, "Duplicate slot IDs are not allowed")
    desired_ids = sorted(desired_slot_ids)
    op_type = "REPLACE_SELECTION"
    payload = {"session_id": session_id, "customer_id": customer_id, "desired_slot_ids": desired_ids}
    digest = _payload_hash(op_type, payload)
    replay = _replay(db, idempotency_key, op_type, digest)
    if replay is not None:
        return replay
    session, memberships, slot_rows = _lock_session_and_slots(db, session_id, desired_ids)
    replay = _replay(db, idempotency_key, op_type, digest, current_read=True)
    if replay is not None:
        return replay
    _owner_matches(session, customer_id)
    now = utc_now()
    if _expire_if_needed(db, session, memberships, slot_rows, now):
        raise HTTPException(409, "HOLD session has expired")
    if session.status != "ACTIVE":
        raise HTTPException(409, "Slots can only be changed while the HOLD session is ACTIVE")
    if any(item.state == "CONFIRMED" for item in memberships):
        raise HTTPException(409, "Confirmed slots cannot be changed")
    current_ids = set(_held_ids(memberships))
    desired_set = set(desired_ids)
    removed_ids, added_ids = current_ids - desired_set, desired_set - current_ids
    if any(slot_id not in slot_rows for slot_id in desired_ids):
        raise HTTPException(404, "One or more selected time slots were not found")
    validated = []
    for slot_id in sorted(added_ids):
        slot = slot_rows[slot_id]
        court, venue, amount = _validate_new_slot(db, slot, now, int(session.court_id), session.slot_date, session.id)
        validated.append((slot, court, venue, amount))
    reserved_count = db.scalar(
        select(func.count(HoldSessionSlot.slot_id))
        .join(HoldSession, HoldSession.id == HoldSessionSlot.session_id)
        .where(
            HoldSession.customer_id == customer_id,
            HoldSessionSlot.court_id == int(session.court_id),
            HoldSessionSlot.slot_date == session.slot_date,
            HoldSessionSlot.state.in_(("HELD", "CONFIRMED")),
        )
    ) or 0
    if int(reserved_count) - len(removed_ids) + len(added_ids) > 5:
        raise HTTPException(409, "You can reserve at most five slots for the same court on one day.")
    by_id = {int(item.slot_id): item for item in memberships}
    for slot_id in sorted(removed_ids):
        membership, slot = by_id[slot_id], slot_rows[slot_id]
        if membership.state != "HELD" or membership.active_slot_id != slot_id or slot.status != "HOLD":
            raise HTTPException(409, "A previously selected slot is no longer held by this session")
    for slot_id in sorted(removed_ids):
        membership, slot = by_id[slot_id], slot_rows[slot_id]
        slot.status = "AVAILABLE"
        slot.hold_expires_at = None
        slot.version += 1
        membership.state = "RELEASED"
        membership.active_slot_id = None
        membership.updated_at = _db_utc(now)
    for slot, court, venue, amount in validated:
        _record_hold(db, session, slot, court, venue, amount, now)
    if removed_ids or added_ids:
        session.version += 1
    return _complete_operation(
        db, idempotency_key, op_type, digest, session_id,
        lambda: _snapshot(session, _session_slots(db, session_id)),
    )


@_retry_transaction
def release_slot(
    db: Session, session_id: str, slot_id: int, customer_id: int, idempotency_key: str
) -> dict:
    op_type = "RELEASE_SLOT"
    payload = {"session_id": session_id, "slot_id": slot_id, "customer_id": customer_id}
    digest = _payload_hash(op_type, payload)
    replay = _replay(db, idempotency_key, op_type, digest)
    if replay is not None:
        return replay

    session, memberships, session_slot_rows = _lock_session_and_slots(db, session_id, [slot_id])
    _owner_matches(session, customer_id)
    slot = session_slot_rows.get(slot_id)
    if slot is None:
        raise HTTPException(404, "Time slot not found")
    members = {int(item.slot_id): item for item in memberships}
    membership = members.get(slot_id)
    if membership is None:
        raise HTTPException(404, "Slot is not part of this session")
    now = utc_now()
    expired = _expire_if_needed(db, session, memberships, session_slot_rows, now)
    if expired and membership.state == "RELEASED":
        return _complete_operation(
            db, idempotency_key, op_type, digest, session_id,
            lambda: _snapshot(session, _session_slots(db, session_id)),
        )
    if membership.state == "RELEASED":
        return _complete_operation(
            db, idempotency_key, op_type, digest, session_id,
            lambda: _snapshot(session, _session_slots(db, session_id)),
        )
    if expired:
        raise HTTPException(409, "HOLD session has expired")
    if session.status != "ACTIVE":
        raise HTTPException(409, "Individual release is allowed only in an ACTIVE session")
    if membership.state == "HELD":
        if membership.active_slot_id != slot_id or slot.status != "HOLD":
            raise HTTPException(409, "Slot ownership no longer matches this session")
        slot.status = "AVAILABLE"
        slot.hold_expires_at = None
        slot.version += 1
        membership.state = "RELEASED"
        membership.active_slot_id = None
        membership.updated_at = _db_utc(now)
        remaining = [m for m in memberships if m.slot_id != slot_id and m.state == "HELD"]
        if not remaining:
            session.status = "RELEASED"
        session.version += 1
    return _complete_operation(
        db, idempotency_key, op_type, digest, session_id,
        lambda: _snapshot(session, _session_slots(db, session_id)),
    )


@_retry_transaction
def release_session(db: Session, session_id: str, customer_id: int, idempotency_key: str) -> dict:
    op_type = "RELEASE_SESSION"
    payload = {"session_id": session_id, "customer_id": customer_id}
    digest = _payload_hash(op_type, payload)
    replay = _replay(db, idempotency_key, op_type, digest)
    if replay is not None:
        return replay

    session, memberships, slot_rows = _lock_session_and_slots(db, session_id)
    _owner_matches(session, customer_id)
    now = utc_now()
    if (
        session.status in {"ACTIVE", "CHECKOUT"}
        and _aware_utc(session.expires_at) <= now
    ):
        _expire_locked(db, session, memberships, slot_rows, now)
        return _complete_operation(
            db, idempotency_key, op_type, digest, session_id,
            lambda: _snapshot(session, _session_slots(db, session_id)),
        )
    if session.status not in {"RELEASED", "EXPIRED"}:
        if session.status == "CONFIRMED":
            raise HTTPException(409, "A confirmed session requires the booking cancellation contract")
        # Validate the entire owned set before changing any row.
        for membership in memberships:
            if membership.state == "HELD":
                slot = slot_rows.get(int(membership.slot_id))
                if slot is None or membership.active_slot_id != membership.slot_id or slot.status != "HOLD":
                    raise HTTPException(409, "Session slot ownership is inconsistent")
        for membership in memberships:
            if membership.state != "HELD":
                continue
            slot = slot_rows[int(membership.slot_id)]
            slot.status = "AVAILABLE"
            slot.hold_expires_at = None
            slot.version += 1
            membership.state = "RELEASED"
            membership.active_slot_id = None
            membership.updated_at = _db_utc(now)
        session.status = "RELEASED"
        session.version += 1
    return _complete_operation(
        db, idempotency_key, op_type, digest, session_id,
        lambda: _snapshot(session, _session_slots(db, session_id)),
    )


@_retry_transaction
def cancel_confirmed_session(
    db: Session, session_id: str, customer_id: int, idempotency_key: str
) -> dict:
    """Atomically release a confirmed session without reusing HOLD release semantics."""
    op_type = "CANCEL_CONFIRMED"
    payload = {"session_id": session_id, "customer_id": customer_id}
    digest = _payload_hash(op_type, payload)
    replay = _replay(db, idempotency_key, op_type, digest)
    if replay is not None:
        return replay

    session, memberships, slot_rows = _lock_session_and_slots(db, session_id)
    _owner_matches(session, customer_id)

    if session.status == "RELEASED":
        prior_cancellation = db.scalar(
            select(HoldOperation)
            .where(
                HoldOperation.session_id == session_id,
                HoldOperation.operation_type == op_type,
            )
            .with_for_update()
        )
        if prior_cancellation is None:
            raise HTTPException(409, "Only a CONFIRMED session can be cancelled")
        if not memberships or any(
            item.state != "RELEASED" or item.active_slot_id is not None
            for item in memberships
        ):
            raise HTTPException(409, "Cancelled session membership state is inconsistent")
        return _complete_operation(
            db, idempotency_key, op_type, digest, session_id,
            lambda: _snapshot(session, memberships),
        )

    if session.status != "CONFIRMED" or not memberships:
        raise HTTPException(409, "Only a CONFIRMED session can be cancelled")

    # Validate the complete session before changing any slot or membership.
    # RELEASED memberships are historical selections removed before checkout;
    # their physical slot may since have been acquired by another session.
    validated = []
    confirmed_count = 0
    for membership in memberships:
        slot_id = int(membership.slot_id)
        slot = slot_rows.get(slot_id)
        if (
            membership.session_id != session_id
            or int(membership.court_id) != int(session.court_id)
            or membership.slot_date != session.slot_date
            or slot is None
            or int(slot.id) != slot_id
            or int(slot.court_id) != int(session.court_id)
            or slot.slot_date != session.slot_date
        ):
            raise HTTPException(409, "Confirmed session slot ownership is inconsistent")
        if membership.state == "RELEASED":
            if membership.active_slot_id is not None:
                raise HTTPException(409, "Confirmed session slot ownership is inconsistent")
            active_owner = db.scalar(
                select(HoldSessionSlot).where(HoldSessionSlot.active_slot_id == slot_id)
            )
            if active_owner is not None and active_owner.session_id == session_id:
                raise HTTPException(409, "Confirmed session slot ownership is inconsistent")
            continue
        if (
            membership.state != "CONFIRMED"
            or membership.active_slot_id != slot_id
            or slot.status != "CONFIRMED"
            or slot.hold_expires_at is not None
        ):
            raise HTTPException(409, "Confirmed session slot ownership is inconsistent")
        active_owner = db.scalar(
            select(HoldSessionSlot).where(HoldSessionSlot.active_slot_id == slot_id)
        )
        if active_owner is None or active_owner.session_id != session_id or active_owner.slot_id != slot_id:
            raise HTTPException(409, "Confirmed session slot ownership is inconsistent")
        validated.append((membership, slot))
        confirmed_count += 1

    if not confirmed_count:
        raise HTTPException(409, "Confirmed session slot ownership is inconsistent")

    now = utc_now()
    for membership, slot in validated:
        slot.status = "AVAILABLE"
        slot.hold_expires_at = None
        slot.version += 1
        membership.state = "RELEASED"
        membership.active_slot_id = None
        membership.updated_at = _db_utc(now)
    session.status = "RELEASED"
    session.version += 1

    return _complete_operation(
        db, idempotency_key, op_type, digest, session_id,
        lambda: _snapshot(session, _session_slots(db, session_id)),
    )


@_retry_transaction
def claim_session(
    db: Session,
    session_id: str,
    customer_id: int,
    expected_slot_ids: list[int],
    idempotency_key: str,
) -> dict:
    if len(expected_slot_ids) != len(set(expected_slot_ids)):
        raise HTTPException(422, "Duplicate expected slot IDs are not allowed")
    expected = sorted(expected_slot_ids)
    op_type = "CLAIM"
    payload = {"session_id": session_id, "customer_id": customer_id, "expected_slot_ids": expected}
    digest = _payload_hash(op_type, payload)
    replay = _replay(db, idempotency_key, op_type, digest)
    if replay is not None:
        return replay

    session, memberships, slot_rows = _lock_session_and_slots(db, session_id)
    _owner_matches(session, customer_id)
    now = utc_now()
    if _expire_if_needed(db, session, memberships, slot_rows, now):
        raise HTTPException(409, "HOLD session has expired")
    actual = _held_ids(memberships)
    if actual != expected:
        raise HTTPException(409, "Expected slots do not match the current HOLD session")
    if session.status == "CHECKOUT":
        return _complete_operation(
            db, idempotency_key, op_type, digest, session_id,
            lambda: _snapshot(session, _session_slots(db, session_id)),
        )
    if session.status != "ACTIVE" or not actual:
        raise HTTPException(409, "Only a non-empty ACTIVE session can be claimed")
    for slot_id in actual:
        membership = next(item for item in memberships if int(item.slot_id) == slot_id)
        slot = slot_rows.get(slot_id)
        if not slot or membership.active_slot_id != slot_id or slot.status != "HOLD":
            raise HTTPException(409, "Session slot ownership is inconsistent")
        if slot.hold_expires_at is None or _legacy_expiry_utc(slot) <= now:
            raise HTTPException(409, "A session slot hold has expired")
    session.status = "CHECKOUT"
    session.version += 1
    return _complete_operation(
        db, idempotency_key, op_type, digest, session_id,
        lambda: _snapshot(session, _session_slots(db, session_id)),
    )


@_retry_transaction
def confirm_session(
    db: Session,
    session_id: str,
    customer_id: int,
    expected_slot_ids: list[int],
    idempotency_key: str,
) -> dict:
    if len(expected_slot_ids) != len(set(expected_slot_ids)):
        raise HTTPException(422, "Duplicate expected slot IDs are not allowed")
    expected = sorted(expected_slot_ids)
    op_type = "CONFIRM"
    payload = {"session_id": session_id, "customer_id": customer_id, "expected_slot_ids": expected}
    digest = _payload_hash(op_type, payload)
    replay = _replay(db, idempotency_key, op_type, digest)
    if replay is not None:
        # A prior successful confirmation must not be replayed after a later
        # confirmed-session cancellation. Serialize against cancellation and
        # verify the live session state before acknowledging this retry.
        session, memberships, _ = _lock_session_and_slots(db, session_id)
        _owner_matches(session, customer_id)
        confirmed_ids = sorted(
            int(item.slot_id) for item in memberships if item.state == "CONFIRMED"
        )
        if session.status != "CONFIRMED" or confirmed_ids != expected:
            raise HTTPException(409, "Confirmed session is no longer active")
        return replay

    session, memberships, slot_rows = _lock_session_and_slots(db, session_id)
    _owner_matches(session, customer_id)
    now = utc_now()
    actual = _held_ids(memberships)
    if session.status == "CONFIRMED":
        confirmed_ids = sorted(int(item.slot_id) for item in memberships if item.state == "CONFIRMED")
        if confirmed_ids != expected:
            raise HTTPException(409, "Confirmed slots do not match this retry")
        return _complete_operation(
            db, idempotency_key, op_type, digest, session_id,
            lambda: _snapshot(session, _session_slots(db, session_id)),
        )
    if _expire_if_needed(db, session, memberships, slot_rows, now):
        raise HTTPException(409, "HOLD session has expired")
    if session.status != "CHECKOUT":
        raise HTTPException(409, "Only a CHECKOUT session can be confirmed")
    if actual != expected or not actual:
        raise HTTPException(409, "Expected slots do not match the checkout session")

    validated = []
    for slot_id in actual:
        membership = next(item for item in memberships if int(item.slot_id) == slot_id)
        slot = slot_rows.get(slot_id)
        if not slot or membership.active_slot_id != slot_id or slot.status != "HOLD":
            raise HTTPException(409, "Session slot ownership is inconsistent")
        if slot.hold_expires_at is None or _legacy_expiry_utc(slot) <= now:
            raise HTTPException(409, "A session slot hold has expired")
        if _slot_start_utc(slot) <= now:
            raise HTTPException(409, "A session slot has already started")
        court, venue = _court_and_venue(db, slot)
        validated.append((membership, slot))

    for membership, slot in validated:
        slot.status = "CONFIRMED"
        slot.hold_expires_at = None
        slot.version += 1
        membership.state = "CONFIRMED"
        membership.updated_at = _db_utc(now)
    session.status = "CONFIRMED"
    session.version += 1
    return _complete_operation(
        db, idempotency_key, op_type, digest, session_id,
        lambda: _snapshot(session, _session_slots(db, session_id)),
    )


def expiry_worker_loop(stop_event) -> None:
    while not stop_event.is_set():
        try:
            with SessionLocal() as db:
                expire_due_sessions(db)
        except Exception:
            logger.exception("Court HOLD session expiry pass failed")
        stop_event.wait(EXPIRY_POLL_SECONDS)
