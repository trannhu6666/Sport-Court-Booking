from datetime import date, datetime, time, timedelta, timezone
import hashlib
import logging
import secrets
from secrets import token_hex
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.config import get_settings
from app.integrations import AuthGateway, CourtGateway, PaymentGateway, VenueOwnershipGateway
from app.models import Booking, BookingQRToken, BookingSlot, CheckoutTabPresence, CheckinLog, EmailLog, OwnerBookingIssue, OwnerBookingNotification
from app.notifications import send_confirmation_email
from app.schemas import BookingCancelResult, BookingCreate, BookingSlotReplace, BookingSlotSelection, BookingQRResult, BookingRead, CheckinAuditRead, CheckinRequest, CheckinResult, OwnerBookingIssueCreate, OwnerBookingIssueRead, OwnerOverdueBookingRead, OwnerRevenueRead, PaymentContext, PaymentResult, WalkInBookingCreate, WalkInPaymentContext, WalkInPaymentCreate
from app.security import Principal, current_principal, require_internal

router = APIRouter()
court_gateway = CourtGateway()
ownership_gateway = VenueOwnershipGateway()
payment_gateway = PaymentGateway()
auth_gateway = AuthGateway()
logger = logging.getLogger(__name__)
ACTIVE_STATUSES = ("PENDING_PAYMENT", "CONFIRMATION_PENDING", "CONFIRMED", "CHECKED_IN")


@router.get("/health", tags=["health"])
def health():
    return {"status": "ok", "service": "booking-service"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _hold_owner_id(booking: Booking) -> int:
    identity = booking.hold_owner_id if booking.hold_owner_id is not None else booking.customer_id
    if identity is None:
        raise HTTPException(503, "Booking HOLD session owner is unavailable")
    return int(identity)


def _expire_if_needed(booking: Booking, db: Session) -> None:
    if booking.status == "PENDING_PAYMENT" and booking.hold_expires_at <= utcnow():
        booking.status = "EXPIRED"
        db.commit()
    if booking.status == "EXPIRED":
        if booking.hold_session_id:
            hold_owner_id = _hold_owner_id(booking)
            snapshot = court_gateway.release_session(
                booking.hold_session_id, hold_owner_id,
                f"booking:{booking.booking_code}:expire-release",
            )
            snapshot = court_gateway.get_session(booking.hold_session_id, hold_owner_id)
            if snapshot["status"] not in {"EXPIRED", "RELEASED"} or snapshot["held_slot_ids"]:
                raise HTTPException(503, "Court has not released the expired HOLD session")
            _sync_session_snapshot(db, booking, snapshot)
            db.commit()
        else:
            # Legacy one-slot bookings still use the original Court slot API.
            court_gateway.release(booking.slot_id, f"booking:{booking.booking_code}:legacy-expire-release")


def _booking_slot_ids(booking: Booking, include_confirmed: bool = False) -> list[int]:
    allowed = {"HELD", "CONFIRMED"} if include_confirmed else {"HELD"}
    if booking.slots:
        return sorted(slot.slot_id for slot in booking.slots if slot.status in allowed)
    return [booking.slot_id]


def _booking_all_slot_ids(booking: Booking) -> list[int]:
    return sorted(slot.slot_id for slot in booking.slots) if booking.slots else [booking.slot_id]


def _sync_session_snapshot(db: Session, booking: Booking, snapshot: dict) -> None:
    by_id = {slot.slot_id: slot for slot in booking.slots}
    for data in snapshot["slots"]:
        row = by_id.get(int(data["slot_id"]))
        if row is None:
            row = BookingSlot(booking=booking, slot_id=int(data["slot_id"]))
            db.add(row)
        row.venue_id = int(data["venue_id"])
        row.court_id = int(data["court_id"])
        row.slot_date = data["slot_date"]
        row.start_time = data["start_time"]
        row.end_time = data["end_time"]
        row.price_per_hour = data["price_per_hour"]
        row.total_amount = data["total_amount"]
        row.status = data["status"]
    booking.hold_session_id = snapshot["hold_session_id"]
    booking.hold_session_status = snapshot["status"]
    booking.hold_expires_at = snapshot["expires_at"]
    held = [slot for slot in snapshot["slots"] if slot["status"] in {"HELD", "CONFIRMED"}]
    if held:
        held.sort(key=lambda slot: (slot["start_time"], slot["slot_id"]))
        booking.slot_id = int(held[0]["slot_id"])
        booking.start_time = min(slot["start_time"] for slot in held)
        booking.end_time = max(slot["end_time"] for slot in held)
        booking.total_amount = sum((slot["total_amount"] for slot in held), start=0)
    else:
        booking.total_amount = 0


def _release_unattended_checkout(db: Session, booking: Booking, now: datetime, stale_seconds: int = 45) -> bool:
    if booking.status != "PENDING_PAYMENT" or not booking.hold_session_id:
        return False
    # The absolute ten-minute expiry wins even while VNPay is processing or after a failed attempt.
    if booking.hold_expires_at <= now:
        _expire_if_needed(booking, db)
        return False
    if booking.payment_handoff_active or booking.payment_failed_at is not None:
        return False
    tabs = list(db.scalars(select(CheckoutTabPresence).where(CheckoutTabPresence.booking_id == booking.id)))
    if not tabs:
        return False
    stale_before = now - timedelta(seconds=stale_seconds)
    if any(tab.left_at is None and tab.last_seen_at > stale_before for tab in tabs):
        return False
    snapshot = court_gateway.release_session(
        booking.hold_session_id, _hold_owner_id(booking),
        f"booking:{booking.booking_code}:checkout-unattended-release",
    )
    snapshot = _require_current_session(booking.hold_session_id, _hold_owner_id(booking))
    if snapshot["status"] not in {"RELEASED", "EXPIRED"} or snapshot["held_slot_ids"]:
        raise HTTPException(503, "Court has not released the unattended Checkout HOLD session")
    _sync_session_snapshot(db, booking, snapshot)
    booking.status = "EXPIRED"
    booking.payment_handoff_active = False
    db.commit()
    return True


def process_abandoned_checkouts(db: Session, now: datetime | None = None) -> int:
    observed_at = now or utcnow()
    candidates = list(db.scalars(select(Booking).where(
        Booking.status == "PENDING_PAYMENT",
        Booking.hold_session_status.in_(("ACTIVE", "CHECKOUT")),
    ).order_by(Booking.id.asc())))
    released = 0
    for candidate in candidates:
        try:
            booking = db.scalar(select(Booking).where(Booking.id == candidate.id).with_for_update())
            if booking and _release_unattended_checkout(db, booking, observed_at):
                released += 1
        except Exception:
            db.rollback()
            logger.exception("Unattended Checkout release failed (booking_id=%s)", candidate.id)
    return released


def _idempotency_key(value: str | None, operation: str) -> str:
    source = value or uuid4().hex
    digest = hashlib.sha256(f"{operation}:{source}".encode("utf-8")).hexdigest()[:48]
    return f"bkg-{digest}"


def _release_new_session(snapshot: dict, customer_id: int, booking_code: str) -> tuple[bool, str | None]:
    session_id = snapshot.get("hold_session_id")
    try:
        released = court_gateway.release_session(
            session_id, customer_id,
            f"booking:{booking_code}:compensate-release",
        )
        if (
            released.get("status") != "RELEASED"
            or released.get("held_slot_ids")
            or released.get("active_slot_ids")
        ):
            reason = "release_response_not_fully_released"
        else:
            current = court_gateway.get_session(session_id, customer_id)
            if (
                current.get("status") == "RELEASED"
                and not current.get("held_slot_ids")
                and not current.get("active_slot_ids")
            ):
                return True, None
            reason = "current_session_not_fully_released"
    except Exception as exc:
        reason = f"court_error_{getattr(exc, 'status_code', 'unknown')}"
    logger.warning("Court HOLD compensation needs reconciliation (session_id=%s, reason=%s)", session_id, reason)
    return False, reason


def _require_current_session(session_id: str, customer_id: int) -> dict:
    return court_gateway.get_session(session_id, customer_id)


def _final_reserved_slot_end(booking: Booking) -> datetime:
    reserved = [slot.end_time for slot in booking.slots if slot.status == "CONFIRMED"]
    return max(reserved) if reserved else booking.end_time


def process_overdue_notifications(db: Session, now: datetime | None = None) -> int:
    """Create one durable Owner notification per ended, paid booking."""
    observed_at = now or utcnow()
    cutoff = observed_at - timedelta(minutes=15)
    candidates = list(db.scalars(
        select(Booking)
        .where(
            Booking.status.in_(("CONFIRMED", "CHECKED_IN")),
            Booking.paid_at.is_not(None),
            Booking.end_time <= cutoff,
        )
        .order_by(Booking.id.asc())
    ))
    created = 0
    for booking in candidates:
        active_slots = [slot for slot in booking.slots if slot.status == "CONFIRMED"]
        if booking.slots and not active_slots:
            continue
        overdue_since = _final_reserved_slot_end(booking) + timedelta(minutes=15)
        if overdue_since > observed_at:
            continue
        try:
            owner_id = ownership_gateway.owner_for_venue(booking.venue_id)
        except HTTPException as exc:
            logger.warning(
                "Could not resolve Owner for overdue Booking (booking_id=%s, status=%s)",
                booking.id, exc.status_code,
            )
            continue
        notification = db.scalar(
            select(OwnerBookingNotification).where(
                OwnerBookingNotification.booking_id == booking.id,
                OwnerBookingNotification.notification_type == "AWAITING_COMPLETION",
            )
        )
        if notification is not None:
            if notification.owner_id != owner_id:
                notification.owner_id = owner_id
                db.commit()
            continue
        db.add(OwnerBookingNotification(
            booking_id=booking.id,
            owner_id=owner_id,
            notification_type="AWAITING_COMPLETION",
            created_at=observed_at,
        ))
        try:
            db.commit()
            created += 1
        except IntegrityError:
            # A second worker may have inserted the unique booking/type key.
            db.rollback()
    return created


def _owner_overdue_payloads(rows: list[tuple[OwnerBookingNotification, Booking]], now: datetime) -> list[dict]:
    bookings = [booking for _notification, booking in rows]
    owner_payloads = {item["id"]: item for item in _owner_booking_payloads(bookings)}
    result = []
    for notification, booking in rows:
        if booking.status not in {"CONFIRMED", "CHECKED_IN"}:
            continue
        overdue_since = _final_reserved_slot_end(booking) + timedelta(minutes=15)
        if overdue_since > now:
            continue
        result.append({
            "notification_id": notification.id,
            "overdue_since": overdue_since,
            "overdue_minutes": max(0, int((now - overdue_since).total_seconds() // 60)),
            "payment_status": "SUCCESS" if booking.paid_at is not None else "NOT_PAID",
            "check_in_status": "CHECKED_IN" if booking.checked_in_at is not None else "NOT_CHECKED_IN",
            "booking": owner_payloads[booking.id],
        })
    return result


def _visible_to(principal: Principal, booking: Booking) -> bool:
    if principal.role == "ADMIN":
        return True
    if principal.role == "CUSTOMER":
        return booking.customer_id == principal.user_id
    if principal.role == "OWNER":
        return ownership_gateway.owns(principal.user_id, booking.venue_id)
    return False


def _owner_booking_payloads(bookings: list[Booking], summaries: dict | None = None) -> list[dict]:
    ids = [int(booking.customer_id) for booking in bookings if booking.customer_id is not None]
    if summaries is None:
        try:
            summaries = auth_gateway.user_summaries(ids)
        except HTTPException as exc:
            logger.warning("Auth customer summaries unavailable for Owner booking view (status=%s)", exc.status_code)
            summaries = {}
    result = []
    for booking in bookings:
        item = BookingRead.model_validate(booking).model_dump()
        summary = summaries.get(booking.customer_id) if booking.customer_id is not None else None
        item["customer_name"] = summary.get("full_name") if summary else None
        item["customer_phone"] = summary.get("phone") if summary else None
        result.append(item)
    return result


def _send_confirmation_email_once(booking_id: int, db: Session) -> str:
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if not booking or booking.status not in {"CONFIRMED", "CHECKED_IN"}:
        return "NOT_ELIGIBLE"
    email_log = db.scalar(
        select(EmailLog).where(EmailLog.booking_id == booking.id, EmailLog.email_type == "CONFIRMATION")
        .order_by(EmailLog.id.desc()).with_for_update()
    )
    if email_log and email_log.status in {"SUCCESS", "PENDING"}:
        return email_log.status
    if email_log is None:
        email_log = EmailLog(
            booking_id=booking.id, recipient_email=booking.guest_email or booking.customer_email or "",
            email_type="CONFIRMATION", status="PENDING",
        )
        db.add(email_log)
    else:
        email_log.recipient_email = booking.customer_email or ""
        email_log.status = "PENDING"
        email_log.error_message = None
    db.commit()
    try:
        send_confirmation_email(booking, get_settings())
    except Exception:
        email_log.status = "FAILED"
        email_log.error_message = "SMTP delivery failed or verified customer email is unavailable"
    else:
        email_log.status = "SUCCESS"
        email_log.sent_at = utcnow()
        email_log.error_message = None
    db.commit()
    return email_log.status


def _record_checkin(db: Session, owner_id: int, booking_id: int | None, result: str, reason: str) -> None:
    db.add(CheckinLog(owner_id=owner_id, booking_id=booking_id, result=result, reason=reason))
    db.commit()


def _first_reserved_slot_window(booking: Booking) -> tuple[datetime, datetime]:
    reserved_slots = sorted(
        (slot for slot in booking.slots if slot.status == "CONFIRMED"),
        key=lambda slot: (slot.start_time, slot.slot_id),
    )
    if reserved_slots:
        return reserved_slots[0].start_time, reserved_slots[0].end_time
    # Legacy single-slot bookings predate booking_slots and keep UTC-naive values
    # directly on the Booking row.
    return booking.start_time, booking.end_time


@router.post("/api/v1/bookings", response_model=BookingRead, status_code=201, tags=["bookings"])
def create_booking(
    payload: BookingCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=100),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    if principal.role != "CUSTOMER":
        raise HTTPException(403, "Customers only")
    selected_ids = payload.selected_slot_ids
    request_key = _idempotency_key(idempotency_key, f"create:{principal.user_id}")
    if idempotency_key:
        replay = db.scalar(select(Booking).where(Booking.create_idempotency_key == request_key))
        if replay:
            if _booking_all_slot_ids(replay) != sorted(selected_ids):
                raise HTTPException(409, "Idempotency-Key was already used for another slot selection")
            return replay
    active_child_bookings = select(BookingSlot.booking_id).where(BookingSlot.slot_id.in_(selected_ids))
    existing_bookings = db.scalars(select(Booking).where(
        Booking.status.in_(ACTIVE_STATUSES),
        or_(Booking.slot_id.in_(selected_ids), Booking.id.in_(active_child_bookings)),
    ))
    for existing in existing_bookings:
        _expire_if_needed(existing, db)
        if existing.status in ACTIVE_STATUSES:
            if any(slot_id in _booking_slot_ids(existing, include_confirmed=True) for slot_id in selected_ids):
                raise HTTPException(409, "An active booking already exists for one or more selected slots")
    booking_code = f"BK-{token_hex(8).upper()}"
    key = request_key
    hold = court_gateway.create_session(principal.user_id, selected_ids, key)
    # The create idempotency response may be a saved snapshot. Read current state
    # before persisting so a previously released/expired session cannot be revived.
    try:
        hold = court_gateway.get_session(hold["hold_session_id"], principal.user_id)
    except HTTPException as exc:
        compensated, reason = _release_new_session(hold, principal.user_id, booking_code)
        if not compensated:
            raise HTTPException(
                503,
                f"Court HOLD session requires reconciliation (session_id={hold['hold_session_id']}, reason={reason})",
            ) from exc
        raise exc
    if hold["expires_at"] <= utcnow() or hold["held_slot_ids"] != sorted(selected_ids):
        compensated, reason = _release_new_session(hold, principal.user_id, booking_code)
        if not compensated:
            raise HTTPException(
                503,
                f"Court HOLD session requires reconciliation (session_id={hold['hold_session_id']}, reason={reason})",
            )
        raise HTTPException(502, "Court returned an expired or incomplete HOLD session")
    try:
        booking = Booking(
            booking_code=booking_code, customer_id=principal.user_id,
            customer_email=principal.email,
            venue_id=int(hold["slots"][0]["venue_id"]), court_id=int(hold["slots"][0]["court_id"]),
            slot_id=int(hold["slots"][0]["slot_id"]), hold_id=booking_code,
            hold_session_id=hold["hold_session_id"], hold_session_status=hold["status"],
            create_idempotency_key=request_key if idempotency_key else None,
            start_time=min(item["start_time"] for item in hold["slots"]),
            end_time=max(item["end_time"] for item in hold["slots"]), total_amount=hold["total_amount"],
            status="PENDING_PAYMENT", hold_expires_at=hold["expires_at"], created_at=utcnow(),
        )
        db.add(booking)
        db.flush()
        _sync_session_snapshot(db, booking, hold)
        db.commit()
        db.refresh(booking)
        return booking
    except Exception as exc:
        db.rollback()
        persisted = db.scalar(select(Booking).where(Booking.hold_session_id == hold["hold_session_id"]))
        if persisted:
            if persisted.customer_id == principal.user_id and _booking_all_slot_ids(persisted) == sorted(selected_ids):
                return persisted
            raise HTTPException(409, "Court HOLD session is already associated with another booking") from exc
        if idempotency_key:
            replay = db.scalar(select(Booking).where(Booking.create_idempotency_key == request_key))
            if replay:
                if _booking_all_slot_ids(replay) == sorted(selected_ids):
                    return replay
                raise HTTPException(409, "Idempotency-Key was already used for another slot selection") from exc
        compensated, reason = _release_new_session(hold, principal.user_id, booking_code)
        if not compensated:
            raise HTTPException(
                503,
                f"Booking persistence failed; Court HOLD session requires reconciliation "
                f"(session_id={hold['hold_session_id']}, reason={reason})",
            ) from exc
        if isinstance(exc, IntegrityError):
            raise HTTPException(409, "Booking conflicts with an existing record") from exc
        if isinstance(exc, HTTPException):
            raise
        if isinstance(exc, (ValueError, TypeError, KeyError)):
            raise HTTPException(502, "Court HOLD session response is invalid") from exc
        if isinstance(exc, SQLAlchemyError):
            raise HTTPException(500, "Booking could not be saved") from exc
        raise HTTPException(500, "Booking could not be saved") from exc


@router.post("/api/v1/owner/bookings/walk-in", response_model=BookingRead, status_code=201, tags=["bookings"])
def create_walk_in_booking(
    payload: WalkInBookingCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", min_length=1, max_length=100),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    if principal.role != "OWNER":
        raise HTTPException(403, "Owners only")
    if not idempotency_key:
        raise HTTPException(422, "Idempotency-Key header is required")
    selected_ids = sorted(payload.slot_ids)
    request_key = _idempotency_key(idempotency_key, f"walk-in:{principal.user_id}")
    replay = db.scalar(select(Booking).where(Booking.create_idempotency_key == request_key))
    if replay:
        if (
            replay.customer_id is not None or replay.hold_owner_id != principal.user_id
            or _booking_all_slot_ids(replay) != selected_ids
            or replay.guest_name != payload.guest_name or replay.guest_phone != payload.guest_phone
            or replay.guest_email != payload.guest_email
        ):
            raise HTTPException(409, "Idempotency-Key was already used for another walk-in booking")
        return replay

    active_child_bookings = select(BookingSlot.booking_id).where(BookingSlot.slot_id.in_(selected_ids))
    existing_bookings = db.scalars(select(Booking).where(
        Booking.status.in_(ACTIVE_STATUSES),
        or_(Booking.slot_id.in_(selected_ids), Booking.id.in_(active_child_bookings)),
    ))
    for existing in existing_bookings:
        _expire_if_needed(existing, db)
        if existing.status in ACTIVE_STATUSES and any(
            slot_id in _booking_slot_ids(existing, include_confirmed=True) for slot_id in selected_ids
        ):
            raise HTTPException(409, "An active booking already exists for one or more selected slots")

    booking_code = f"BK-{token_hex(8).upper()}"
    hold = court_gateway.create_session(
        principal.user_id, selected_ids, request_key, enforce_customer_limits=False
    )
    try:
        hold = court_gateway.get_session(hold["hold_session_id"], principal.user_id)
        if hold["expires_at"] <= utcnow() or hold["held_slot_ids"] != selected_ids:
            raise HTTPException(409, "Court returned an expired or incomplete HOLD session")
        venue_ids = {int(slot["venue_id"]) for slot in hold["slots"]}
        if len(venue_ids) != 1 or not ownership_gateway.owns(principal.user_id, next(iter(venue_ids))):
            raise HTTPException(403, "The selected slots are not in a venue managed by this Owner")
    except HTTPException as exc:
        compensated, reason = _release_new_session(hold, principal.user_id, booking_code)
        if not compensated:
            raise HTTPException(503, f"Court HOLD session requires reconciliation (session_id={hold.get('hold_session_id')}, reason={reason})") from exc
        raise

    held_slots = [slot for slot in hold["slots"] if slot["status"] == "HELD"]
    if not held_slots:
        compensated, reason = _release_new_session(hold, principal.user_id, booking_code)
        if not compensated:
            raise HTTPException(503, f"Court HOLD session requires reconciliation (session_id={hold['hold_session_id']}, reason={reason})")
        raise HTTPException(409, "Court returned no held slots")
    booking = Booking(
        booking_code=booking_code, customer_id=None,
        guest_name=payload.guest_name, guest_phone=payload.guest_phone, guest_email=payload.guest_email,
        venue_id=int(held_slots[0]["venue_id"]), court_id=int(held_slots[0]["court_id"]),
        court_name=held_slots[0].get("court_name"), slot_id=int(held_slots[0]["slot_id"]),
        hold_id=f"walkin-{hold['hold_session_id']}", hold_session_id=hold["hold_session_id"],
        hold_owner_id=principal.user_id, hold_session_status=hold["status"],
        create_idempotency_key=request_key,
        start_time=min(slot["start_time"] for slot in held_slots),
        end_time=max(slot["end_time"] for slot in held_slots), total_amount=hold["total_amount"],
        status="PENDING_PAYMENT", hold_expires_at=hold["expires_at"], created_at=utcnow(),
    )
    try:
        db.add(booking)
        db.flush()
        _sync_session_snapshot(db, booking, hold)
        db.commit()
        db.refresh(booking)
        return booking
    except Exception as exc:
        db.rollback()
        persisted = db.scalar(select(Booking).where(Booking.hold_session_id == hold["hold_session_id"]))
        if persisted:
            if persisted.customer_id is None and persisted.hold_owner_id == principal.user_id and _booking_all_slot_ids(persisted) == selected_ids:
                return persisted
            raise HTTPException(409, "Court HOLD session is already associated with another booking") from exc
        compensated, reason = _release_new_session(hold, principal.user_id, booking_code)
        if not compensated:
            raise HTTPException(503, f"Booking persistence failed; Court HOLD session requires reconciliation (session_id={hold['hold_session_id']}, reason={reason})") from exc
        if isinstance(exc, IntegrityError):
            raise HTTPException(409, "Booking conflicts with an existing record") from exc
        if isinstance(exc, SQLAlchemyError):
            raise HTTPException(500, "Booking could not be saved") from exc
        raise HTTPException(500, "Booking could not be saved") from exc


@router.post("/api/v1/owner/bookings/{booking_id}/offline-payment", tags=["bookings"])
def record_walk_in_payment(
    booking_id: int,
    payload: WalkInPaymentCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", min_length=1, max_length=100),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    if principal.role != "OWNER":
        raise HTTPException(403, "Owners only")
    if not idempotency_key:
        raise HTTPException(422, "Idempotency-Key header is required")
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(404, "Booking not found")
    if booking.customer_id is not None or booking.hold_owner_id != principal.user_id:
        raise HTTPException(403, "Not allowed to record payment for this walk-in booking")
    if not ownership_gateway.owns(principal.user_id, booking.venue_id):
        raise HTTPException(403, "Owner does not manage this booking venue")
    stable_key = _idempotency_key(idempotency_key, f"walk-in-payment:{booking.booking_code}:{principal.user_id}")
    result = payment_gateway.record_walk_in_payment(booking.id, principal.user_id, payload.method, stable_key)
    db.refresh(booking)
    return {"booking": booking, "payment": result["payment"], "notification_status": result["notification_status"]}


def _customer_booking(db: Session, booking_id: int, principal: Principal) -> Booking:
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if booking is None:
        raise HTTPException(404, "Booking not found")
    if principal.role != "CUSTOMER" or booking.customer_id != principal.user_id:
        raise HTTPException(403, "Not allowed to modify this booking")
    return booking


@router.post("/api/v1/bookings/{booking_id}/slots", response_model=BookingRead, tags=["bookings"])
def add_booking_slots(
    booking_id: int,
    payload: BookingCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    booking = _customer_booking(db, booking_id, principal)
    if booking.status != "PENDING_PAYMENT" or not booking.hold_session_id or booking.hold_session_status != "ACTIVE":
        raise HTTPException(409, "Slots can only be added to an active selection before checkout")
    if booking.hold_expires_at <= utcnow():
        _expire_if_needed(booking, db)
        raise HTTPException(409, "HOLD session has expired")
    add_ids = payload.selected_slot_ids
    current_ids = _booking_slot_ids(booking)
    overlap = set(current_ids).intersection(add_ids)
    if overlap and not set(add_ids).issubset(current_ids):
        raise HTTPException(409, "One or more slots are already selected")
    new_ids = sorted(set(add_ids) - set(current_ids))
    court_key = _idempotency_key(idempotency_key, booking.booking_code)
    if not new_ids:
        # Let Court validate the operation key as well as replay a matching
        # prior add. Returning locally here would silently accept key reuse
        # with a different payload.
        court_gateway.add_session_slots(booking.hold_session_id, principal.user_id, add_ids, court_key)
        current = _require_current_session(booking.hold_session_id, principal.user_id)
        if current["status"] != "ACTIVE" or set(current["held_slot_ids"]) != set(current_ids):
            raise HTTPException(409, "Court selection changed while replaying the add request")
        if current["expires_at"] != booking.hold_expires_at:
            raise HTTPException(502, "Court changed the HOLD session expiry")
        return booking
    snapshot = court_gateway.add_session_slots(booking.hold_session_id, principal.user_id, add_ids, court_key)
    snapshot = _require_current_session(booking.hold_session_id, principal.user_id)
    expected_ids = set(current_ids).union(new_ids)
    if snapshot["status"] != "ACTIVE" or set(snapshot["held_slot_ids"]) != expected_ids:
        raise HTTPException(409, "Court selection changed; retry with a new Idempotency-Key if needed")
    if snapshot["expires_at"] != booking.hold_expires_at:
        raise HTTPException(502, "Court changed the HOLD session expiry")
    try:
        _sync_session_snapshot(db, booking, snapshot)
        db.commit()
        db.refresh(booking)
        return booking
    except Exception as exc:
        db.rollback()
        persisted = db.get(Booking, booking_id)
        if persisted and set(_booking_slot_ids(persisted)) == expected_ids:
            return persisted
        # Compensate only this request's newly added slots. Verify the live
        # session afterwards; a successful HTTP response alone is not proof.
        unreleased = []
        for slot_id in new_ids:
            try:
                court_gateway.release_session_slot(
                    booking.hold_session_id, slot_id, principal.user_id,
                    _idempotency_key(idempotency_key, f"{booking.booking_code}:compensate-add:{slot_id}"),
                )
            except Exception:
                unreleased.append(slot_id)
        try:
            current = _require_current_session(booking.hold_session_id, principal.user_id)
            if current["status"] != "ACTIVE" or set(current["held_slot_ids"]) != set(current_ids):
                unreleased = sorted(set(unreleased) | set(new_ids))
        except Exception:
            unreleased = sorted(set(unreleased) | set(new_ids))
        if unreleased:
            logger.warning(
                "Court add-slot compensation needs reconciliation (booking_code=%s, session_id=%s, slot_ids=%s)",
                booking.booking_code, booking.hold_session_id, unreleased,
            )
            raise HTTPException(
                503,
                f"Booking update failed; Court slots require reconciliation "
                f"(session_id={booking.hold_session_id}, slot_ids={unreleased})",
            ) from exc
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(500, "Booking selection could not be saved") from exc


@router.put("/api/v1/bookings/{booking_id}/slots/selection", response_model=BookingRead, tags=["bookings"])
def replace_booking_selection(
    booking_id: int,
    payload: BookingSlotSelection,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    booking = _customer_booking(db, booking_id, principal)
    if booking.status != "PENDING_PAYMENT" or not booking.hold_session_id or booking.hold_session_status != "ACTIVE":
        raise HTTPException(409, "Slots can only be changed before checkout starts")
    if booking.hold_expires_at <= utcnow():
        _expire_if_needed(booking, db)
        raise HTTPException(409, "HOLD session has expired")
    previous_ids = set(_booking_slot_ids(booking))
    desired_ids = sorted(payload.slot_ids)
    stable_key = _idempotency_key(idempotency_key, f"{booking.booking_code}:replace-selection")
    court_gateway.replace_session_selection(booking.hold_session_id, principal.user_id, desired_ids, stable_key)
    snapshot = _require_current_session(booking.hold_session_id, principal.user_id)
    if snapshot["status"] != "ACTIVE" or set(snapshot["held_slot_ids"]) != set(desired_ids) or snapshot["expires_at"] != booking.hold_expires_at:
        raise HTTPException(409, "Court selection changed or the HOLD expiry was modified")
    try:
        _sync_session_snapshot(db, booking, snapshot)
        db.commit()
        db.refresh(booking)
        return booking
    except Exception as exc:
        db.rollback()
        persisted = db.get(Booking, booking_id)
        if persisted and set(_booking_slot_ids(persisted)) == set(desired_ids):
            return persisted
        try:
            court_gateway.replace_session_selection(
                booking.hold_session_id, principal.user_id, sorted(previous_ids),
                _idempotency_key(idempotency_key, f"{booking.booking_code}:compensate-selection"),
            )
            current = _require_current_session(booking.hold_session_id, principal.user_id)
            if current["status"] == "ACTIVE" and set(current["held_slot_ids"]) == previous_ids:
                raise HTTPException(500, "Booking selection could not be saved; the previous slots were restored") from exc
        except HTTPException as compensation_error:
            if compensation_error.status_code == 500:
                raise
        except Exception:
            pass
        logger.warning("Court selection compensation needs reconciliation (booking_code=%s, session_id=%s)", booking.booking_code, booking.hold_session_id)
        raise HTTPException(503, f"Booking update failed; Court selection requires reconciliation (session_id={booking.hold_session_id})") from exc


@router.post("/api/v1/bookings/{booking_id}/slots/{slot_id}/replace", response_model=BookingRead, tags=["bookings"])
def replace_booking_slot(
    booking_id: int,
    slot_id: int,
    payload: BookingSlotReplace,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    booking = _customer_booking(db, booking_id, principal)
    if booking.status != "PENDING_PAYMENT" or not booking.hold_session_id or booking.hold_session_status != "ACTIVE":
        raise HTTPException(409, "A time can only be changed before checkout starts")
    if booking.hold_expires_at <= utcnow():
        _expire_if_needed(booking, db)
        raise HTTPException(409, "HOLD session has expired")
    new_slot_id = payload.new_slot_id
    if new_slot_id == slot_id:
        raise HTTPException(422, "Choose a different time slot")

    previous_ids = set(_booking_slot_ids(booking))
    expected_ids = (previous_ids - {slot_id}) | {new_slot_id}
    if slot_id not in previous_ids and new_slot_id not in previous_ids:
        raise HTTPException(409, "Original slot is not part of the active booking")
    if slot_id in previous_ids and new_slot_id in previous_ids:
        raise HTTPException(409, "Replacement slot is already selected")

    stable_key = _idempotency_key(idempotency_key, f"{booking.booking_code}:replace")
    snapshot = court_gateway.replace_session_slot(
        booking.hold_session_id, slot_id, new_slot_id, principal.user_id, stable_key,
    )
    snapshot = _require_current_session(booking.hold_session_id, principal.user_id)
    if (
        snapshot["status"] != "ACTIVE"
        or set(snapshot["held_slot_ids"]) != expected_ids
        or snapshot["expires_at"] != booking.hold_expires_at
    ):
        raise HTTPException(409, "Court selection changed or the HOLD expiry was modified")

    try:
        _sync_session_snapshot(db, booking, snapshot)
        db.commit()
        db.refresh(booking)
        return booking
    except Exception as exc:
        db.rollback()
        persisted = db.get(Booking, booking_id)
        if persisted and set(_booking_slot_ids(persisted)) == expected_ids:
            return persisted

        # Cross-service writes cannot share one DB transaction. Attempt an
        # atomic reverse replacement and verify Court's durable session state.
        try:
            court_gateway.replace_session_slot(
                booking.hold_session_id, new_slot_id, slot_id, principal.user_id,
                _idempotency_key(idempotency_key, f"{booking.booking_code}:compensate-replace:{new_slot_id}:{slot_id}"),
            )
            current = _require_current_session(booking.hold_session_id, principal.user_id)
            if current["status"] == "ACTIVE" and set(current["held_slot_ids"]) == previous_ids:
                raise HTTPException(500, "Booking selection could not be saved; the previous slot was restored") from exc
        except HTTPException as compensation_error:
            if compensation_error.status_code == 500:
                raise
        except Exception:
            pass
        logger.warning(
            "Court replace-slot compensation needs reconciliation (booking_code=%s, session_id=%s, old=%s, new=%s)",
            booking.booking_code, booking.hold_session_id, slot_id, new_slot_id,
        )
        raise HTTPException(
            503,
            f"Booking update failed; Court selection requires reconciliation (session_id={booking.hold_session_id})",
        ) from exc


@router.post("/api/v1/bookings/{booking_id}/slots/{slot_id}/release", response_model=BookingRead, tags=["bookings"])
def release_booking_slot(
    booking_id: int,
    slot_id: int,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    booking = _customer_booking(db, booking_id, principal)
    selected_slot = next((item for item in booking.slots if item.slot_id == slot_id), None)
    if selected_slot is None:
        raise HTTPException(404, "Selected slot not found")
    if selected_slot.status == "RELEASED":
        return booking
    if booking.hold_expires_at <= utcnow():
        _expire_if_needed(booking, db)
        raise HTTPException(409, "HOLD session has expired")
    if booking.status != "PENDING_PAYMENT" or not booking.hold_session_id or booking.hold_session_status != "ACTIVE":
        raise HTTPException(409, "Slots can only be released from an active selection before checkout")
    if slot_id not in _booking_slot_ids(booking):
        raise HTTPException(409, "Selected slot is not releasable in the current booking state")
    snapshot = court_gateway.release_session_slot(
        booking.hold_session_id, slot_id, principal.user_id,
        _idempotency_key(idempotency_key, booking.booking_code),
    )
    previous_ids = set(_booking_slot_ids(booking))
    snapshot = _require_current_session(booking.hold_session_id, principal.user_id)
    if set(snapshot["held_slot_ids"]) != previous_ids - {slot_id}:
        raise HTTPException(409, "Court selection changed while releasing the slot")
    _sync_session_snapshot(db, booking, snapshot)
    if not snapshot["held_slot_ids"]:
        booking.status = "EXPIRED"
    db.commit()
    db.refresh(booking)
    return booking


@router.post("/api/v1/bookings/{booking_id}/release", response_model=BookingRead, tags=["bookings"])
def release_booking_selection(
    booking_id: int,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    booking = _customer_booking(db, booking_id, principal)
    if (booking.hold_session_id and booking.hold_session_status == "RELEASED"
            and booking.status in {"CANCELLED", "EXPIRED"} and booking.paid_at is None):
        return booking
    if booking.hold_expires_at <= utcnow():
        _expire_if_needed(booking, db)
        raise HTTPException(409, "HOLD session has expired")
    if booking.status != "PENDING_PAYMENT" or not booking.hold_session_id or booking.hold_session_status != "ACTIVE":
        raise HTTPException(409, "Only an active selection before checkout can be released")
    snapshot = court_gateway.release_session(
        booking.hold_session_id, principal.user_id,
        _idempotency_key(idempotency_key, booking.booking_code),
    )
    snapshot = _require_current_session(booking.hold_session_id, principal.user_id)
    if snapshot["status"] != "RELEASED" or snapshot["held_slot_ids"]:
        raise HTTPException(503, "Court has not released the complete HOLD session")
    _sync_session_snapshot(db, booking, snapshot)
    booking.status = "EXPIRED"
    db.commit()
    db.refresh(booking)
    return booking


@router.post("/api/v1/bookings/{booking_id}/claim-checkout", response_model=BookingRead, tags=["bookings"])
def claim_booking_checkout(
    booking_id: int,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    booking = _customer_booking(db, booking_id, principal)
    if booking.status != "PENDING_PAYMENT" or not booking.hold_session_id:
        raise HTTPException(409, "Booking is not eligible for checkout")
    slot_ids = _booking_slot_ids(booking)
    if not slot_ids or booking.hold_expires_at <= utcnow():
        _expire_if_needed(booking, db)
        raise HTTPException(409, "HOLD session has expired")
    snapshot = court_gateway.claim_session(
        booking.hold_session_id, principal.user_id, slot_ids,
        _idempotency_key(idempotency_key, booking.booking_code),
    )
    snapshot = _require_current_session(booking.hold_session_id, principal.user_id)
    if snapshot["status"] != "CHECKOUT" or snapshot["held_slot_ids"] != slot_ids:
        raise HTTPException(409, "Court did not claim checkout for the current slot selection")
    if snapshot["expires_at"] != booking.hold_expires_at:
        raise HTTPException(502, "Court changed the HOLD session expiry")
    _sync_session_snapshot(db, booking, snapshot)
    db.commit()
    db.refresh(booking)
    return booking



@router.post("/api/v1/bookings/{booking_id}/checkout-tabs/{tab_id}/heartbeat", tags=["checkout"])
def checkout_tab_heartbeat(booking_id: int, tab_id: str, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if not tab_id or len(tab_id) > 80 or not all(ch.isalnum() or ch in "-_" for ch in tab_id):
        raise HTTPException(422, "Invalid Checkout tab identifier")
    booking = _customer_booking(db, booking_id, principal)
    if booking.status != "PENDING_PAYMENT" or booking.hold_expires_at <= utcnow():
        _expire_if_needed(booking, db)
        raise HTTPException(409, "Checkout is no longer active")
    if booking.hold_session_status not in {"ACTIVE", "CHECKOUT"}:
        raise HTTPException(409, "Checkout HOLD session is no longer active")
    now = utcnow()
    tab = db.scalar(select(CheckoutTabPresence).where(
        CheckoutTabPresence.booking_id == booking.id,
        CheckoutTabPresence.tab_id == tab_id,
    ).with_for_update())
    if tab is None:
        tab = CheckoutTabPresence(booking_id=booking.id, tab_id=tab_id, last_seen_at=now)
        db.add(tab)
    else:
        tab.last_seen_at = now
        tab.left_at = None
    db.commit()
    return {"booking_id": booking.id, "tab_id": tab_id, "last_seen_at": now}


@router.post("/api/v1/bookings/{booking_id}/checkout-tabs/{tab_id}/leave", tags=["checkout"])
def checkout_tab_leave(booking_id: int, tab_id: str, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    booking = _customer_booking(db, booking_id, principal)
    tab = db.scalar(select(CheckoutTabPresence).where(
        CheckoutTabPresence.booking_id == booking.id,
        CheckoutTabPresence.tab_id == tab_id,
    ).with_for_update())
    if tab is None:
        return {"booking_id": booking.id, "released": False}
    now = utcnow()
    tab.left_at = now
    tab.last_seen_at = now
    db.flush()
    released = _release_unattended_checkout(db, booking, now)
    if not released:
        db.commit()
    return {"booking_id": booking.id, "released": released}


@router.post("/internal/bookings/{booking_id}/payment-handoff", dependencies=[Depends(require_internal)], tags=["internal"])
def set_payment_handoff(booking_id: int, active: bool = Query(...), db: Session = Depends(get_db)):
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if not booking:
        raise HTTPException(404, "Booking not found")
    if active:
        if booking.status != "PENDING_PAYMENT" or booking.hold_expires_at <= utcnow():
            raise HTTPException(409, "Booking is no longer eligible for VNPay handoff")
        booking.payment_handoff_active = True
    else:
        booking.payment_handoff_active = False
    db.commit()
    return {"booking_id": booking.id, "payment_handoff_active": booking.payment_handoff_active}

@router.get("/api/v1/bookings/me", response_model=list[BookingRead], tags=["bookings"])
def my_bookings(principal: Principal = Depends(current_principal), db: Session = Depends(get_db), offset: int = 0, limit: int = Query(50, le=100)):
    if principal.role != "CUSTOMER":
        raise HTTPException(403, "Customers only")
    abandoned_release = and_(
        Booking.hold_session_status == "RELEASED",
        Booking.paid_at.is_(None),
        Booking.status.in_(("CANCELLED", "EXPIRED")),
    )
    visible_booking = or_(
        Booking.status != "PENDING_PAYMENT",
        Booking.payment_failed_at.is_not(None),
        Booking.paid_at.is_not(None),
    )
    unpaid_terminal = and_(
        Booking.status.in_(("CANCELLED", "EXPIRED")),
        Booking.paid_at.is_(None),
    )
    bookings = list(db.scalars(
        select(Booking).where(
            Booking.customer_id == principal.user_id,
            ~abandoned_release,
            visible_booking,
            ~unpaid_terminal,
        ).order_by(Booking.created_at.desc()).offset(offset).limit(limit)
    ))
    for booking in bookings:
        _expire_if_needed(booking, db)
    return bookings


@router.get("/api/v1/bookings/{booking_id}", response_model=BookingRead, tags=["bookings"])
def get_booking(booking_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(404, "Booking not found")
    _expire_if_needed(booking, db)
    if not _visible_to(principal, booking):
        raise HTTPException(403, "Not allowed to view this booking")
    if principal.role == "OWNER":
        return _owner_booking_payloads([booking])[0]
    return booking


@router.post("/api/v1/owner/bookings/{booking_id}/complete", response_model=BookingRead, tags=["bookings"])
def complete_owner_booking(booking_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "OWNER":
        raise HTTPException(403, "Owners only")
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if not booking:
        raise HTTPException(404, "Booking not found")
    if not ownership_gateway.owns(principal.user_id, booking.venue_id):
        raise HTTPException(403, "Owner does not manage the booking venue")
    if booking.status == "COMPLETED":
        return booking
    if booking.status != "CHECKED_IN":
        raise HTTPException(409, "Only checked-in bookings can be completed")

    now = utcnow()
    completed = db.connection().execute(
        update(Booking)
        .where(Booking.id == booking.id, Booking.status == "CHECKED_IN")
        .values(status="COMPLETED", completed_at=now)
    )
    if completed.rowcount != 1:
        db.rollback()
        current = db.get(Booking, booking_id)
        if current and current.status == "COMPLETED":
            return current
        raise HTTPException(409, "Booking state changed before completion")
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(503, "Booking completion could not be saved; refresh and retry") from exc
    db.refresh(booking)
    return booking


@router.get("/api/v1/owner/overdue-bookings", response_model=list[OwnerOverdueBookingRead], tags=["bookings"])
def owner_overdue_bookings(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "OWNER":
        raise HTTPException(403, "Owners only")
    rows = db.execute(
        select(OwnerBookingNotification, Booking)
        .join(Booking, Booking.id == OwnerBookingNotification.booking_id)
        .where(
            OwnerBookingNotification.owner_id == principal.user_id,
            OwnerBookingNotification.notification_type == "AWAITING_COMPLETION",
            Booking.status.in_(("CONFIRMED", "CHECKED_IN")),
        )
        .order_by(OwnerBookingNotification.created_at.desc())
    ).all()
    visible_rows = []
    for notification, booking in rows:
        try:
            if ownership_gateway.owns(principal.user_id, booking.venue_id):
                visible_rows.append((notification, booking))
        except HTTPException as exc:
            raise HTTPException(503, "Court ownership verification is unavailable") from exc
    return _owner_overdue_payloads(visible_rows, utcnow())


@router.post("/api/v1/owner/bookings/{booking_id}/issues", response_model=OwnerBookingIssueRead, status_code=201, tags=["bookings"])
def report_booking_issue(
    booking_id: int,
    payload: OwnerBookingIssueCreate,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    if principal.role != "OWNER":
        raise HTTPException(403, "Owners only")
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(404, "Booking not found")
    if booking.status not in {"CONFIRMED", "CHECKED_IN"}:
        raise HTTPException(409, "An issue can only be reported for an active confirmed booking")
    if not ownership_gateway.owns(principal.user_id, booking.venue_id):
        raise HTTPException(403, "Owner does not manage this booking venue")
    issue = OwnerBookingIssue(
        booking_id=booking.id,
        owner_id=principal.user_id,
        issue_type=payload.issue_type,
        description=payload.description,
    )
    db.add(issue)
    db.commit()
    db.refresh(issue)
    return {
        "id": issue.id,
        "booking_id": issue.booking_id,
        "issue_type": issue.issue_type,
        "status": "RECORDED",
        "created_at": issue.created_at,
    }


@router.post("/api/v1/bookings/{booking_id}/cancel", response_model=BookingCancelResult, tags=["bookings"])
def cancel_booking(booking_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "CUSTOMER":
        raise HTTPException(403, "Customers only")
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if not booking:
        raise HTTPException(404, "Booking not found")
    now = utcnow()
    if booking.customer_id != principal.user_id:
        raise HTTPException(403, "Not allowed to cancel this booking")
    if (
        booking.status == "CANCELLED"
        and booking.hold_session_id
        and booking.hold_session_status == "RELEASED"
        and booking.paid_at is not None
        and booking.cancelled_at is not None
    ):
        return {"booking": booking, "refund_issued": False}
    if booking.status != "CONFIRMED" or not booking.paid_at or booking.checked_in_at is not None:
        raise HTTPException(409, "Booking is not eligible for cancellation")
    cancellation_window_ended = now > booking.paid_at + timedelta(minutes=30) or now >= booking.start_time
    if cancellation_window_ended:
        # A previous request may have cancelled Court successfully but failed
        # before Booking committed. Reconcile only when Court proves the session
        # is already fully released; never initiate a new late cancellation.
        if not booking.hold_session_id:
            raise HTTPException(409, "Cancellation window has ended")
        try:
            current = court_gateway.get_session(booking.hold_session_id, booking.customer_id)
        except HTTPException as exc:
            raise HTTPException(503, "Could not verify a previous Court cancellation") from exc
        if (
            current["status"] != "RELEASED"
            or current["held_slot_ids"]
            or current["active_slot_ids"]
            or any(item["status"] != "RELEASED" for item in current["slots"])
        ):
            raise HTTPException(409, "Cancellation window has ended")
    if booking.hold_session_id:
        # The deterministic key lets a retry replay Court's completed cancellation
        # if the Booking database commit failed after Court released the slots.
        idempotency_key = f"booking:{booking.booking_code}:cancel-confirmed"
        try:
            snapshot = court_gateway.cancel_confirmed_session(
                booking.hold_session_id, booking.customer_id, idempotency_key,
            )
        except HTTPException as exc:
            if exc.status_code in {404, 409}:
                raise
            raise HTTPException(503, "Court Service could not cancel the confirmed reservation") from exc

        expected_slot_ids = _booking_all_slot_ids(booking)
        returned_slots = {int(item["slot_id"]): item for item in snapshot["slots"]}
        if (
            snapshot["status"] != "RELEASED"
            or set(returned_slots) != set(expected_slot_ids)
            or any(item["status"] != "RELEASED" for item in returned_slots.values())
        ):
            raise HTTPException(503, "Court cancellation response does not match the Booking slots")

        booking.hold_session_status = "RELEASED"
        for slot in booking.slots:
            slot.status = returned_slots[slot.slot_id]["status"]
        booking.status = "CANCELLED"
        booking.cancelled_at = now
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception(
                "Court cancelled confirmed session but Booking persistence failed "
                "(booking_code=%s, session_id=%s)",
                booking.booking_code, booking.hold_session_id,
            )
            raise HTTPException(
                503,
                "Court cancelled the reservation but Booking could not save the result; retry cancellation to reconcile",
            ) from exc
        db.refresh(booking)
        return {"booking": booking, "refund_issued": False}
    # Keep the booking confirmed if Court cannot release the reservation, so the
    # customer can retry cancellation after the Court integration recovers.
    try:
        court_gateway.release(booking.slot_id, f"booking:{booking.booking_code}:legacy-cancel-release")
    except HTTPException as exc:
        raise HTTPException(503, "Court Service could not release the reservation") from exc
    booking.status = "CANCELLED"
    booking.cancelled_at = now
    db.commit()
    db.refresh(booking)
    return {"booking": booking, "refund_issued": False}


@router.post("/api/v1/owner/bookings/{booking_id}/cancel", response_model=BookingCancelResult, tags=["bookings"])
def owner_cancel_booking(booking_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "OWNER":
        raise HTTPException(403, "Owners only")
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if not booking:
        raise HTTPException(404, "Booking not found")
    if not ownership_gateway.owns(principal.user_id, booking.venue_id):
        raise HTTPException(403, "Owner does not manage this booking venue")
    if booking.status == "CANCELLED" and booking.hold_session_status == "RELEASED" and booking.cancelled_at:
        return {"booking": booking, "refund_issued": False}
    now = utcnow()
    if booking.status != "CONFIRMED" or not booking.paid_at or booking.checked_in_at is not None:
        raise HTTPException(409, "Booking is not eligible for cancellation")
    if now > booking.paid_at + timedelta(minutes=30) or now >= booking.start_time:
        raise HTTPException(409, "Cancellation window has ended")
    if booking.hold_session_id:
        try:
            snapshot = court_gateway.cancel_confirmed_session(
                booking.hold_session_id, _hold_owner_id(booking),
                f"booking:{booking.booking_code}:cancel-confirmed",
            )
            snapshot = _require_current_session(booking.hold_session_id, _hold_owner_id(booking))
        except HTTPException as exc:
            if exc.status_code in {404, 409}:
                raise
            raise HTTPException(503, "Court Service could not cancel the confirmed reservation") from exc
        rows = {int(item["slot_id"]): item for item in snapshot["slots"]}
        if snapshot["status"] != "RELEASED" or set(rows) != set(_booking_all_slot_ids(booking)) or any(item["status"] != "RELEASED" for item in rows.values()):
            raise HTTPException(503, "Court cancellation response does not match the Booking slots")
        booking.hold_session_status = "RELEASED"
        for slot in booking.slots:
            slot.status = rows[slot.slot_id]["status"]
    else:
        try:
            court_gateway.release(booking.slot_id, f"booking:{booking.booking_code}:owner-legacy-cancel")
        except HTTPException as exc:
            raise HTTPException(503, "Court Service could not release the reservation") from exc
    booking.status = "CANCELLED"
    booking.cancelled_at = now
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Court released Owner-cancelled booking but local persistence failed (booking_code=%s)", booking.booking_code)
        raise HTTPException(503, "Court released the reservation but Booking could not save the result; retry cancellation to reconcile") from exc
    db.refresh(booking)
    return {"booking": booking, "refund_issued": False}


def _issue_booking_qr(booking: Booking, db: Session) -> dict:
    raw_token = secrets.token_urlsafe(32)
    issued_at = utcnow()
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    qr_record = db.scalar(select(BookingQRToken).where(BookingQRToken.booking_id == booking.id).with_for_update())
    if qr_record is None:
        qr_record = BookingQRToken(booking_id=booking.id, token_hash=token_hash, created_at=issued_at)
        db.add(qr_record)
    else:
        if qr_record.used_at is not None:
            raise HTTPException(409, "A used booking QR cannot be reissued")
        qr_record.token_hash = token_hash
        qr_record.created_at = issued_at
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "A QR was issued concurrently; retry the request") from exc
    # The raw token is returned once for the client to encode as a QR image. It is never stored.
    return {"booking_id": booking.id, "qr_payload": raw_token, "issued_at": issued_at}


@router.post("/api/v1/bookings/{booking_id}/qr", response_model=BookingQRResult, tags=["check-in"])
def issue_booking_qr(booking_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "CUSTOMER":
        raise HTTPException(403, "Customers only")
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if not booking:
        raise HTTPException(404, "Booking not found")
    if booking.customer_id != principal.user_id:
        raise HTTPException(403, "Not allowed to issue a QR for this booking")
    if booking.status != "CONFIRMED" or booking.paid_at is None:
        raise HTTPException(409, "QR is available only for paid, confirmed bookings")
    return _issue_booking_qr(booking, db)


@router.post("/api/v1/owner/bookings/{booking_id}/qr", response_model=BookingQRResult, tags=["check-in"])
def issue_owner_booking_qr(booking_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "OWNER":
        raise HTTPException(403, "Owners only")
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if not booking:
        raise HTTPException(404, "Booking not found")
    try:
        owns_venue = ownership_gateway.owns(principal.user_id, booking.venue_id)
    except HTTPException:
        raise
    if not owns_venue:
        raise HTTPException(403, "Owner does not manage this booking venue")
    if booking.status != "CONFIRMED" or booking.paid_at is None:
        raise HTTPException(409, "QR is available only for paid, confirmed bookings")
    return _issue_booking_qr(booking, db)


@router.post("/api/v1/owner/check-ins", response_model=CheckinResult, tags=["check-in"])
def check_in_booking(payload: CheckinRequest, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "OWNER":
        raise HTTPException(403, "Owners only")
    token_hash = hashlib.sha256(payload.qr_token.encode("utf-8")).hexdigest()
    qr_record = db.scalar(select(BookingQRToken).where(BookingQRToken.token_hash == token_hash).with_for_update())
    if qr_record is None:
        _record_checkin(db, principal.user_id, None, "FAILED", "INVALID_QR")
        raise HTTPException(404, "QR is invalid")
    booking = db.scalar(select(Booking).where(Booking.id == qr_record.booking_id).with_for_update())
    if booking is None:
        _record_checkin(db, principal.user_id, qr_record.booking_id, "FAILED", "BOOKING_NOT_FOUND")
        raise HTTPException(404, "Booking not found")
    try:
        owns_venue = ownership_gateway.owns(principal.user_id, payload.venue_id)
    except HTTPException:
        _record_checkin(db, principal.user_id, booking.id, "FAILED", "OWNERSHIP_UNAVAILABLE")
        raise
    if not owns_venue or booking.venue_id != payload.venue_id:
        _record_checkin(db, principal.user_id, booking.id, "FAILED", "WRONG_VENUE")
        raise HTTPException(403, "Owner does not manage the booking venue")
    if booking.status == "CANCELLED":
        _record_checkin(db, principal.user_id, booking.id, "FAILED", "BOOKING_CANCELLED")
        raise HTTPException(409, "Cancelled bookings cannot check in")
    if booking.status != "CONFIRMED" or booking.paid_at is None:
        _record_checkin(db, principal.user_id, booking.id, "FAILED", "BOOKING_NOT_CONFIRMED")
        raise HTTPException(409, "Booking is not paid and confirmed")
    if qr_record.used_at is not None:
        _record_checkin(db, principal.user_id, booking.id, "FAILED", "QR_ALREADY_USED")
        raise HTTPException(409, "QR was already used")
    now = utcnow()
    first_start, first_end = _first_reserved_slot_window(booking)
    if (
        not get_settings().demo_checkin_mode
        and (now < first_start - timedelta(minutes=30) or now >= first_end)
    ):
        _record_checkin(db, principal.user_id, booking.id, "FAILED", "OUTSIDE_CHECKIN_WINDOW")
        raise HTTPException(409, "Check-in is allowed from 30 minutes before the first slot until it ends")
    consumed = db.connection().execute(
        update(BookingQRToken).where(BookingQRToken.id == qr_record.id, BookingQRToken.used_at.is_(None))
        .values(used_at=now)
    )
    if consumed.rowcount != 1:
        db.rollback()
        _record_checkin(db, principal.user_id, booking.id, "FAILED", "QR_ALREADY_USED")
        raise HTTPException(409, "QR was consumed by another check-in request")
    checked_in = db.connection().execute(
        update(Booking).where(Booking.id == booking.id, Booking.status == "CONFIRMED")
        .values(status="CHECKED_IN", checked_in_at=now)
    )
    if checked_in.rowcount != 1:
        db.rollback()
        _record_checkin(db, principal.user_id, booking.id, "FAILED", "BOOKING_STATE_CHANGED")
        raise HTTPException(409, "Booking state changed during check-in")
    db.add(CheckinLog(owner_id=principal.user_id, booking_id=booking.id, result="SUCCESS", reason=None))
    try:
        db.commit()
    except (IntegrityError, OperationalError) as exc:
        db.rollback()
        raise HTTPException(409, "QR was consumed by another check-in request") from exc
    return {"booking_id": booking.id, "status": "CHECKED_IN", "checked_in_at": now}


@router.get("/api/v1/owner/bookings", response_model=list[BookingRead], tags=["bookings"])
def owner_bookings(principal: Principal = Depends(current_principal), db: Session = Depends(get_db),
                   offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
                   q: str | None = Query(None, max_length=100),
                   status: str | None = Query(None, pattern="^(PENDING_PAYMENT|CONFIRMATION_PENDING|CONFIRMED|CHECKED_IN|COMPLETED|CANCELLED|EXPIRED|RECONCILIATION_REQUIRED)$"),
                   date_from: date | None = None, date_to: date | None = None):
    if principal.role != "OWNER":
        raise HTTPException(403, "Owners only")
    if date_from and date_to and date_to < date_from:
        raise HTTPException(422, "date_to must not be earlier than date_from")

    # Booking stores the Court-issued venue_id directly; verify every distinct
    # candidate before applying pagination so other owners' rows cannot affect
    # this owner's page boundaries.
    candidate_venue_ids = db.scalars(
        select(Booking.venue_id).distinct().order_by(Booking.venue_id)
    ).all()
    owned_venue_ids: list[int] = []
    for venue_id in candidate_venue_ids:
        try:
            owns_venue = ownership_gateway.owns(principal.user_id, venue_id)
        except HTTPException as exc:
            if exc.status_code == 404:
                continue
            raise
        if owns_venue:
            owned_venue_ids.append(venue_id)

    if not owned_venue_ids:
        return []

    filters = [Booking.venue_id.in_(owned_venue_ids)]
    if status:
        filters.append(Booking.status == status)
    vn_timezone = ZoneInfo("Asia/Ho_Chi_Minh")
    if date_from:
        start_utc = datetime.combine(date_from, time.min, vn_timezone).astimezone(timezone.utc).replace(tzinfo=None)
        filters.append(Booking.start_time >= start_utc)
    if date_to:
        end_utc = datetime.combine(date_to + timedelta(days=1), time.min, vn_timezone).astimezone(timezone.utc).replace(tzinfo=None)
        filters.append(Booking.start_time < end_utc)
    summaries = None
    if q and q.strip():
        term = q.strip()
        search = [Booking.booking_code.ilike(f"%{term}%"), Booking.guest_name.ilike(f"%{term}%"), Booking.guest_phone.ilike(f"%{term}%")]
        if term.isdigit():
            number = int(term)
            search.extend((Booking.id == number, Booking.customer_id == number, Booking.venue_id == number, Booking.court_id == number))
        # Customer names and phone numbers live in Auth. Only fetch summaries
        # for this Owner's already-verified booking set and fail closed if Auth
        # cannot provide them; never silently return an incomplete search.
        customer_ids = db.scalars(
            select(Booking.customer_id).where(*filters, Booking.customer_id.is_not(None)).distinct()
        ).all()
        summaries = auth_gateway.user_summaries([int(user_id) for user_id in customer_ids])
        matching_customer_ids = [user_id for user_id, summary in summaries.items()
                                 if term.casefold() in str(summary.get("full_name") or "").casefold()
                                 or term.casefold() in str(summary.get("phone") or "").casefold()]
        if matching_customer_ids:
            search.append(Booking.customer_id.in_(matching_customer_ids))
        filters.append(or_(*search))
    query = select(Booking).where(*filters)
    query = query.order_by(Booking.created_at.desc(), Booking.id.desc()).offset(offset).limit(limit)
    return _owner_booking_payloads(list(db.scalars(query)), summaries=summaries)


@router.get("/api/v1/owner/revenue", response_model=OwnerRevenueRead, tags=["bookings"])
def owner_revenue(venue_id: int = Query(gt=0), date_from: date | None = None, date_to: date | None = None,
                  principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "OWNER":
        raise HTTPException(403, "Owners only")
    if date_from and date_to and date_to < date_from:
        raise HTTPException(422, "date_to must not be earlier than date_from")
    # The production ownership adapter fails closed until TV2 supplies its contract.
    if not ownership_gateway.owns(principal.user_id, venue_id):
        raise HTTPException(403, "Owner does not manage this venue")
    query = select(func.count(Booking.id), func.coalesce(func.sum(Booking.total_amount), 0)).where(
        Booking.venue_id == venue_id,
        Booking.status.in_(("CONFIRMED", "CHECKED_IN", "COMPLETED")),
        Booking.paid_at.is_not(None),
        Booking.cancelled_at.is_(None),
    )
    vn_timezone = ZoneInfo("Asia/Ho_Chi_Minh")
    if date_from:
        start_utc = datetime.combine(date_from, time.min, vn_timezone).astimezone(timezone.utc).replace(tzinfo=None)
        query = query.where(Booking.paid_at >= start_utc)
    if date_to:
        end_utc = datetime.combine(date_to + timedelta(days=1), time.min, vn_timezone).astimezone(timezone.utc).replace(tzinfo=None)
        query = query.where(Booking.paid_at < end_utc)
    count, total = db.execute(query).one()
    return OwnerRevenueRead(venue_id=venue_id,
                            date_from=datetime.combine(date_from, time.min) if date_from else None,
                            date_to=datetime.combine(date_to, time.max) if date_to else None,
                            successful_booking_count=count, total_revenue=total)


@router.get("/api/v1/admin/bookings", response_model=list[BookingRead], tags=["bookings"])
def admin_bookings(principal: Principal = Depends(current_principal), db: Session = Depends(get_db),
                   offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
                   q: str | None = Query(None, max_length=100),
                   status: str | None = Query(None, pattern="^(PENDING_PAYMENT|CONFIRMATION_PENDING|CONFIRMED|CHECKED_IN|COMPLETED|CANCELLED|EXPIRED)$"),
                   date_from: date | None = None, date_to: date | None = None):
    if principal.role != "ADMIN":
        raise HTTPException(403, "Admins only")
    if date_from and date_to and date_to < date_from:
        raise HTTPException(422, "date_to must not be earlier than date_from")
    query = select(Booking)
    if q:
        term = q.strip()
        if term:
            clauses = [Booking.booking_code.ilike(f"%{term}%")]
            if term.isdigit():
                numeric_id = int(term)
                clauses.extend((Booking.id == numeric_id, Booking.customer_id == numeric_id,
                                Booking.venue_id == numeric_id, Booking.court_id == numeric_id))
            query = query.where(or_(*clauses))
    if status:
        query = query.where(Booking.status == status)
    vn_timezone = ZoneInfo("Asia/Ho_Chi_Minh")
    if date_from:
        local_start = datetime.combine(date_from, time.min, vn_timezone).astimezone(timezone.utc).replace(tzinfo=None)
        query = query.where(Booking.start_time >= local_start)
    if date_to:
        local_end_exclusive = datetime.combine(date_to + timedelta(days=1), time.min, vn_timezone).astimezone(timezone.utc).replace(tzinfo=None)
        query = query.where(Booking.start_time < local_end_exclusive)
    bookings = list(db.scalars(query.order_by(Booking.created_at.desc(), Booking.id.desc()).offset(offset).limit(limit)))
    return bookings


@router.get("/api/v1/admin/check-ins", response_model=list[CheckinAuditRead], tags=["check-in"])
def admin_checkin_audit(principal: Principal = Depends(current_principal), db: Session = Depends(get_db),
                        offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
                        result: str | None = Query(None, pattern="^(SUCCESS|FAILED)$"),
                        date_from: datetime | None = None, date_to: datetime | None = None):
    if principal.role != "ADMIN":
        raise HTTPException(403, "Admins only")
    if date_from and date_to and date_to < date_from:
        raise HTTPException(422, "date_to must not be earlier than date_from")
    query = select(CheckinLog, Booking.venue_id).outerjoin(Booking, Booking.id == CheckinLog.booking_id)
    if result:
        query = query.where(CheckinLog.result == result)
    if date_from:
        query = query.where(CheckinLog.checked_at >= date_from)
    if date_to:
        query = query.where(CheckinLog.checked_at <= date_to)
    rows = db.execute(query.order_by(CheckinLog.checked_at.desc(), CheckinLog.id.desc()).offset(offset).limit(limit)).all()
    return [CheckinAuditRead(id=log.id, booking_id=log.booking_id, venue_id=venue_id,
                             result=log.result, reason=log.reason, checked_at=log.checked_at)
            for log, venue_id in rows]


@router.get("/internal/owner/payment-booking-ids", dependencies=[Depends(require_internal)], tags=["internal"])
def owner_payment_booking_ids(owner_id: int = Query(gt=0), venue_id: int = Query(gt=0), db: Session = Depends(get_db)):
    if not ownership_gateway.owns(owner_id, venue_id):
        raise HTTPException(403, "Owner does not manage this venue")
    ids = db.scalars(select(Booking.id).where(Booking.venue_id == venue_id).order_by(Booking.id)).all()
    return {"booking_ids": [int(value) for value in ids]}


@router.get("/internal/owner/bookings/{booking_id}/payment-access", dependencies=[Depends(require_internal)], tags=["internal"])
def owner_payment_booking_access(booking_id: int, owner_id: int = Query(gt=0), db: Session = Depends(get_db)):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(404, "Booking not found")
    if not ownership_gateway.owns(owner_id, booking.venue_id):
        raise HTTPException(403, "Owner does not manage this booking")
    return {"booking_id": booking.id, "venue_id": booking.venue_id}


@router.get("/internal/bookings/{booking_id}/payment-context", response_model=PaymentContext, dependencies=[Depends(require_internal)], tags=["internal"])
def payment_context(booking_id: int, db: Session = Depends(get_db)):
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if not booking:
        raise HTTPException(404, "Booking not found")
    _expire_if_needed(booking, db)
    if booking.hold_session_id and booking.status == "PENDING_PAYMENT":
        slot_ids = _booking_slot_ids(booking)
        if not slot_ids or booking.hold_expires_at <= utcnow():
            _expire_if_needed(booking, db)
            raise HTTPException(409, "Booking HOLD session has expired")
        hold_owner_id = _hold_owner_id(booking)
        snapshot = court_gateway.claim_session(
            booking.hold_session_id, hold_owner_id, slot_ids,
            f"booking:{booking.booking_code}:checkout-claim",
        )
        snapshot = _require_current_session(booking.hold_session_id, hold_owner_id)
        if snapshot["status"] != "CHECKOUT" or snapshot["held_slot_ids"] != slot_ids:
            raise HTTPException(409, "Court did not claim checkout for the current slot selection")
        if snapshot["expires_at"] != booking.hold_expires_at:
            raise HTTPException(502, "Court changed the HOLD session expiry")
        _sync_session_snapshot(db, booking, snapshot)
        db.commit()
    return PaymentContext(booking_id=booking.id, customer_id=booking.customer_id, total_amount=booking.total_amount, status=booking.status, hold_expires_at=booking.hold_expires_at)


@router.get("/internal/bookings/{booking_id}/walk-in-payment-context", response_model=WalkInPaymentContext, dependencies=[Depends(require_internal)], tags=["internal"])
def walk_in_payment_context(booking_id: int, owner_id: int = Query(gt=0), db: Session = Depends(get_db)):
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if not booking:
        raise HTTPException(404, "Booking not found")
    if booking.customer_id is not None or booking.hold_owner_id != owner_id:
        raise HTTPException(403, "Walk-in booking does not belong to this Owner")
    if not ownership_gateway.owns(owner_id, booking.venue_id):
        raise HTTPException(403, "Owner does not manage this booking venue")
    _expire_if_needed(booking, db)
    if booking.status != "PENDING_PAYMENT" or booking.hold_expires_at <= utcnow():
        raise HTTPException(409, "Walk-in booking is not eligible for payment")
    slot_ids = _booking_slot_ids(booking)
    if not slot_ids:
        raise HTTPException(409, "Walk-in booking has no active slots")
    hold_owner_id = _hold_owner_id(booking)
    snapshot = court_gateway.claim_session(
        booking.hold_session_id, hold_owner_id, slot_ids,
        f"booking:{booking.booking_code}:checkout-claim",
    )
    snapshot = _require_current_session(booking.hold_session_id, hold_owner_id)
    if snapshot["status"] != "CHECKOUT" or snapshot["held_slot_ids"] != slot_ids:
        raise HTTPException(409, "Court did not claim checkout for the current slot selection")
    if snapshot["expires_at"] != booking.hold_expires_at:
        raise HTTPException(502, "Court changed the HOLD session expiry")
    _sync_session_snapshot(db, booking, snapshot)
    db.commit()
    return WalkInPaymentContext(booking_id=booking.id, owner_id=owner_id, total_amount=booking.total_amount,
                                status=booking.status, hold_expires_at=booking.hold_expires_at)


@router.post("/internal/bookings/{booking_id}/payment-result", dependencies=[Depends(require_internal)], tags=["internal"])
def payment_result(booking_id: int, result: PaymentResult, db: Session = Depends(get_db)):
    if result.status not in {"SUCCESS", "FAILED"}:
        raise HTTPException(422, "Unsupported payment status")
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if not booking:
        raise HTTPException(404, "Booking not found")
    if result.status == "SUCCESS":
        booking.payment_handoff_active = False
        if booking.status in {"CONFIRMED", "CHECKED_IN"}:
            email_status = _send_confirmation_email_once(booking.id, db)
            return {"status": booking.status, "email_status": email_status}
        if booking.status == "PENDING_PAYMENT" and booking.hold_expires_at <= utcnow():
            _expire_if_needed(booking, db)
        if (
            booking.status in {"EXPIRED", "CANCELLED"}
            or booking.hold_expires_at <= utcnow()
            or booking.hold_session_status in {"RELEASED", "EXPIRED"}
        ):
            booking.status = "RECONCILIATION_REQUIRED"
            booking.paid_at = result.paid_at or utcnow()
            booking.payment_handoff_active = False
            db.commit()
            return {"status": booking.status, "message": "Payment received after the reservation was released; manual reconciliation is required"}
        if booking.status == "CONFIRMATION_PENDING" and booking.paid_at:
            pass
        elif booking.status != "PENDING_PAYMENT":
            raise HTTPException(409, "Booking cannot accept payment")
        else:
            booking.status = "CONFIRMATION_PENDING"
            booking.paid_at = result.paid_at or utcnow()
            db.commit()
            db.refresh(booking)
        try:
            if booking.hold_session_id:
                slot_ids = _booking_slot_ids(booking, include_confirmed=True)
                snapshot = court_gateway.confirm_session(
                    booking.hold_session_id, _hold_owner_id(booking), slot_ids,
                    f"booking:{booking.booking_code}:confirm",
                )
                snapshot = _require_current_session(booking.hold_session_id, _hold_owner_id(booking))
                _sync_session_snapshot(db, booking, snapshot)
                if snapshot["status"] != "CONFIRMED" or snapshot["active_slot_ids"] != slot_ids:
                    raise HTTPException(409, "Court did not confirm the full HOLD session")
            else:
                court_gateway.confirm(booking.slot_id, f"booking:{booking.booking_code}:legacy-confirm")
        except HTTPException:
            return {"status": "CONFIRMATION_PENDING", "court_confirmation": "RETRY_REQUIRED"}
        booking.status = "CONFIRMED"
        booking.confirmed_at = utcnow()
        db.commit()
        email_status = _send_confirmation_email_once(booking.id, db)
        return {"status": booking.status, "email_status": email_status}
    booking.payment_handoff_active = False
    if booking.status == "PENDING_PAYMENT" and booking.hold_expires_at > utcnow():
        booking.payment_failed_at = result.paid_at or utcnow()
        db.commit()
        return {"status": booking.status, "payment_failed": True}
    if booking.status == "PENDING_PAYMENT":
        _expire_if_needed(booking, db)
    return {"status": booking.status}
