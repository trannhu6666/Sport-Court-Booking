from datetime import date, datetime, time, timedelta, timezone
import hashlib
import secrets
from secrets import token_hex

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.database import get_db
from app.config import get_settings
from app.integrations import CourtGateway, VenueOwnershipGateway
from app.models import Booking, BookingQRToken, CheckinLog, EmailLog
from app.notifications import send_confirmation_email
from app.schemas import BookingCancelResult, BookingCreate, BookingQRResult, BookingRead, CheckinAuditRead, CheckinRequest, CheckinResult, OwnerRevenueRead, PaymentContext, PaymentResult
from app.security import Principal, current_principal, require_internal

router = APIRouter()
court_gateway = CourtGateway()
ownership_gateway = VenueOwnershipGateway()
ACTIVE_STATUSES = ("PENDING_PAYMENT", "CONFIRMATION_PENDING", "CONFIRMED", "CHECKED_IN")


@router.get("/health", tags=["health"])
def health():
    return {"status": "ok", "service": "booking-service"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _expire_if_needed(booking: Booking, db: Session) -> None:
    if booking.status == "PENDING_PAYMENT" and booking.hold_expires_at <= utcnow():
        booking.status = "EXPIRED"
        db.commit()
    if booking.status == "EXPIRED":
        # Court release is idempotent for an AVAILABLE slot. Retry it on later
        # reads if an earlier request could not reach Court; never hide failure.
        court_gateway.release(booking.slot_id)


def _complete_if_needed(booking: Booking, db: Session) -> None:
    """Complete a checked-in booking when a request observes it past its end time."""
    now = utcnow()
    if booking.status == "CHECKED_IN" and booking.end_time <= now:
        booking.status = "COMPLETED"
        booking.completed_at = now
        db.commit()


def _visible_to(principal: Principal, booking: Booking) -> bool:
    if principal.role == "ADMIN":
        return True
    if principal.role == "CUSTOMER":
        return booking.customer_id == principal.user_id
    if principal.role == "OWNER":
        return ownership_gateway.owns(principal.user_id, booking.venue_id)
    return False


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
            booking_id=booking.id, recipient_email=booking.customer_email or "",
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


@router.post("/api/v1/bookings", response_model=BookingRead, status_code=201, tags=["bookings"])
def create_booking(payload: BookingCreate, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "CUSTOMER":
        raise HTTPException(403, "Customers only")
    for existing in db.scalars(select(Booking).where(Booking.customer_id == principal.user_id, Booking.slot_id == payload.slot_id, Booking.status.in_(ACTIVE_STATUSES))):
        _expire_if_needed(existing, db)
        _complete_if_needed(existing, db)
        if existing.status in ACTIVE_STATUSES:
            raise HTTPException(409, "An active booking already exists for this slot")
    hold = court_gateway.hold(payload.slot_id)
    now = utcnow()
    expiry = hold["hold_expires_at"]
    if expiry.tzinfo:
        expiry = expiry.astimezone(timezone.utc).replace(tzinfo=None)
    if expiry <= now:
        court_gateway.release(int(hold["slot_id"]))
        raise HTTPException(502, "Court returned an expired hold")
    expiry = min(expiry, now + timedelta(minutes=10))
    booking_code = f"BK-{token_hex(8).upper()}"
    try:
        booking = Booking(
            booking_code=booking_code, customer_id=principal.user_id,
            customer_email=principal.email,
            venue_id=int(hold["venue_id"]), court_id=int(hold["court_id"]), slot_id=int(hold["slot_id"]),
            court_name=str(hold["court_name"])[:150] if hold.get("court_name") else None,
            # The existing TV3 schema still requires this unique legacy column.
            # It is a local compatibility value, never a Court-issued hold ID.
            hold_id=booking_code, start_time=datetime.fromisoformat(str(hold["start_time"])),
            end_time=datetime.fromisoformat(str(hold["end_time"])), total_amount=hold["total_amount"],
            status="PENDING_PAYMENT", hold_expires_at=expiry,
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)
        return booking
    except (IntegrityError, ValueError, TypeError, KeyError) as exc:
        db.rollback()
        try:
            court_gateway.release(int(hold["slot_id"]))
        except HTTPException:
            pass
        if isinstance(exc, IntegrityError):
            raise HTTPException(409, "Booking conflicts with an existing record") from exc
        raise HTTPException(502, "Court hold response is invalid") from exc


@router.get("/api/v1/bookings/me", response_model=list[BookingRead], tags=["bookings"])
def my_bookings(principal: Principal = Depends(current_principal), db: Session = Depends(get_db), offset: int = 0, limit: int = Query(50, le=100)):
    if principal.role != "CUSTOMER":
        raise HTTPException(403, "Customers only")
    bookings = list(db.scalars(select(Booking).where(Booking.customer_id == principal.user_id).order_by(Booking.created_at.desc()).offset(offset).limit(limit)))
    for booking in bookings:
        _expire_if_needed(booking, db)
        _complete_if_needed(booking, db)
    return bookings


@router.get("/api/v1/bookings/{booking_id}", response_model=BookingRead, tags=["bookings"])
def get_booking(booking_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(404, "Booking not found")
    _expire_if_needed(booking, db)
    if not _visible_to(principal, booking):
        raise HTTPException(403, "Not allowed to view this booking")
    _complete_if_needed(booking, db)
    return booking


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
    if booking.status != "CONFIRMED" or not booking.paid_at or booking.checked_in_at is not None:
        raise HTTPException(409, "Booking is not eligible for cancellation")
    if now > booking.paid_at + timedelta(minutes=30) or now >= booking.start_time:
        raise HTTPException(409, "Cancellation window has ended")
    # Keep the booking confirmed if Court cannot release the reservation, so the
    # customer can retry cancellation after the Court integration recovers.
    try:
        court_gateway.release(booking.slot_id)
    except HTTPException as exc:
        raise HTTPException(503, "Court Service could not release the reservation") from exc
    booking.status = "CANCELLED"
    booking.cancelled_at = now
    db.commit()
    db.refresh(booking)
    return {"booking": booking, "refund_issued": False}


@router.post("/api/v1/bookings/{booking_id}/qr", response_model=BookingQRResult, tags=["check-in"])
def issue_booking_qr(booking_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "CUSTOMER":
        raise HTTPException(403, "Customers only")
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if not booking:
        raise HTTPException(404, "Booking not found")
    if booking.customer_id != principal.user_id:
        raise HTTPException(403, "Not allowed to issue a QR for this booking")
    if booking.status != "CONFIRMED":
        raise HTTPException(409, "QR is available only for confirmed bookings")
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
    if booking.status != "CONFIRMED":
        _record_checkin(db, principal.user_id, booking.id, "FAILED", "BOOKING_NOT_CONFIRMED")
        raise HTTPException(409, "Booking is not confirmed")
    if qr_record.used_at is not None:
        _record_checkin(db, principal.user_id, booking.id, "FAILED", "QR_ALREADY_USED")
        raise HTTPException(409, "QR was already used")
    now = utcnow()
    if now < booking.start_time - timedelta(minutes=30) or now >= booking.end_time:
        _record_checkin(db, principal.user_id, booking.id, "FAILED", "OUTSIDE_CHECKIN_WINDOW")
        raise HTTPException(409, "Check-in is allowed from 30 minutes before start until before booking end")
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
def owner_bookings(principal: Principal = Depends(current_principal), db: Session = Depends(get_db), offset: int = 0, limit: int = Query(50, le=100)):
    if principal.role != "OWNER":
        raise HTTPException(403, "Owners only")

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

    query = (
        select(Booking)
        .where(Booking.venue_id.in_(owned_venue_ids))
        .order_by(Booking.created_at.desc(), Booking.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(db.scalars(query))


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
    if date_from:
        query = query.where(Booking.paid_at >= datetime.combine(date_from, time.min))
    if date_to:
        query = query.where(Booking.paid_at <= datetime.combine(date_to, time.max))
    count, total = db.execute(query).one()
    return OwnerRevenueRead(venue_id=venue_id,
                            date_from=datetime.combine(date_from, time.min) if date_from else None,
                            date_to=datetime.combine(date_to, time.max) if date_to else None,
                            successful_booking_count=count, total_revenue=total)


@router.get("/api/v1/admin/bookings", response_model=list[BookingRead], tags=["bookings"])
def admin_bookings(principal: Principal = Depends(current_principal), db: Session = Depends(get_db), offset: int = 0, limit: int = Query(50, le=100)):
    if principal.role != "ADMIN":
        raise HTTPException(403, "Admins only")
    bookings = list(db.scalars(select(Booking).order_by(Booking.created_at.desc()).offset(offset).limit(limit)))
    for booking in bookings:
        _complete_if_needed(booking, db)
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


@router.get("/internal/bookings/{booking_id}/payment-context", response_model=PaymentContext, dependencies=[Depends(require_internal)], tags=["internal"])
def payment_context(booking_id: int, db: Session = Depends(get_db)):
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if not booking:
        raise HTTPException(404, "Booking not found")
    _expire_if_needed(booking, db)
    return PaymentContext(booking_id=booking.id, customer_id=booking.customer_id, total_amount=booking.total_amount, status=booking.status, hold_expires_at=booking.hold_expires_at)


@router.post("/internal/bookings/{booking_id}/payment-result", dependencies=[Depends(require_internal)], tags=["internal"])
def payment_result(booking_id: int, result: PaymentResult, db: Session = Depends(get_db)):
    if result.status not in {"SUCCESS", "FAILED"}:
        raise HTTPException(422, "Unsupported payment status")
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if not booking:
        raise HTTPException(404, "Booking not found")
    if result.status == "SUCCESS":
        if booking.status in {"CONFIRMED", "CHECKED_IN"}:
            email_status = _send_confirmation_email_once(booking.id, db)
            return {"status": booking.status, "email_status": email_status}
        if booking.status == "CONFIRMATION_PENDING" and booking.paid_at:
            pass
        elif booking.status != "PENDING_PAYMENT" or booking.hold_expires_at <= utcnow():
            if booking.status == "PENDING_PAYMENT":
                _expire_if_needed(booking, db)
            raise HTTPException(409, "Booking cannot accept payment")
        else:
            booking.status = "CONFIRMATION_PENDING"
            booking.paid_at = result.paid_at or utcnow()
            db.commit()
            db.refresh(booking)
        try:
            court_gateway.confirm(booking.slot_id)
        except HTTPException:
            return {"status": "CONFIRMATION_PENDING", "court_confirmation": "RETRY_REQUIRED"}
        booking.status = "CONFIRMED"
        booking.confirmed_at = utcnow()
        db.commit()
        email_status = _send_confirmation_email_once(booking.id, db)
        return {"status": booking.status, "email_status": email_status}
    if booking.status == "PENDING_PAYMENT" and booking.hold_expires_at > utcnow():
        return {"status": booking.status}
    if booking.status == "PENDING_PAYMENT":
        _expire_if_needed(booking, db)
    return {"status": booking.status}
