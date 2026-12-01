from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, status
from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session, joinedload
from app.database import get_db
from app.models import Court, HoldSessionSlot, TimeSlot, Venue
from app.schemas import (
    HoldSessionAddSlots,
    HoldSessionConfirm,
    HoldSessionCreate,
    HoldSessionOwner,
    HoldSessionRead,
    HoldSessionReplaceSlot,
    HoldSessionReplaceSelection,
    SlotHoldRequest,
    SlotInternalResponse,
    VenueOwnerResponse,
    VenueOwnershipResponse,
)
from app.security import verify_internal_token
from app.hold_sessions import add_slots, cancel_confirmed_session, claim_session, confirm_session, create_session, get_session, release_session, release_slot, replace_slot, replace_selection

router = APIRouter(
    prefix="/internal/api/v1",
    tags=["Internal Service Integration"],
    dependencies=[Depends(verify_internal_token)],
)
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

def now_vn() -> datetime:
    return datetime.now(VN_TZ).replace(tzinfo=None)

def calculate_slot_amount(slot: TimeSlot, price_per_hour: Decimal) -> Decimal:
    start_dt = datetime.combine(slot.slot_date, slot.start_time)
    end_dt = datetime.combine(slot.slot_date, slot.end_time)
    hours = Decimal(str((end_dt - start_dt).total_seconds() / 3600))
    return (price_per_hour * hours).quantize(Decimal("0.01"))


def build_internal_slot_response(slot: TimeSlot) -> SlotInternalResponse:
    court = slot.court
    venue = court.venue
    total_amount = calculate_slot_amount(slot, court.price_per_hour)
    return SlotInternalResponse(
        slot_id=slot.id,
        court_id=court.id,
        court_name=court.name,
        venue_id=venue.id,
        venue_name=venue.name,
        owner_id=venue.owner_id,
        slot_date=slot.slot_date,
        start_time=slot.start_time,
        end_time=slot.end_time,
        price_per_hour=court.price_per_hour,
        total_amount=total_amount,
        status=slot.status,
        # SQL stores the Court-local wall time without tzinfo. Mark the wire
        # timestamp explicitly so Booking can normalize it to UTC.
        hold_expires_at=(slot.hold_expires_at.replace(tzinfo=VN_TZ) if slot.hold_expires_at else None),
        version=slot.version,
    )


@router.post("/slots/{slot_id}/hold", response_model=SlotInternalResponse)
def internal_hold_slot(
    slot_id: int,
    payload: SlotHoldRequest = Body(default=SlotHoldRequest()),
    db: Session = Depends(get_db),
):
    slot = (
        db.query(TimeSlot)
        .options(joinedload(TimeSlot.court).joinedload(Court.venue))
        .filter(TimeSlot.id == slot_id)
        .first()
    )
    if not slot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Time slot not found",
        )

    if db.scalar(select(HoldSessionSlot).where(HoldSessionSlot.active_slot_id == slot_id)):
        raise HTTPException(409, "Session-owned slots must use the HOLD session API")

    if slot.court.status != "ACTIVE" or slot.court.venue.status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Court or venue is not active",
        )

    now = now_vn()
    slot_start = datetime.combine(slot.slot_date, slot.start_time)
    if slot_start <= now:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Time slot has already started",
        )
    expires_at = now + timedelta(minutes=payload.hold_minutes)
    current_version = slot.version

    stmt = (
        update(TimeSlot)
        .where(
            and_(
                TimeSlot.id == slot_id,
                TimeSlot.version == current_version,
                or_(
                    TimeSlot.status == "AVAILABLE",
                    and_(
                        TimeSlot.status == "HOLD",
                        TimeSlot.hold_expires_at <= now,
                    ),
                ),
            )
        )
        .values(
            status="HOLD",
            hold_expires_at=expires_at,
            version=current_version + 1,
        )
    )

    result = db.execute(stmt)
    db.commit()

    if result.rowcount == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Time slot is no longer available",
        )

    db.expire_all()
    updated_slot = (
        db.query(TimeSlot)
        .options(joinedload(TimeSlot.court).joinedload(Court.venue))
        .filter(TimeSlot.id == slot_id)
        .first()
    )
    return build_internal_slot_response(updated_slot)


@router.post("/slots/{slot_id}/confirm", response_model=SlotInternalResponse)
def internal_confirm_slot(slot_id: int, db: Session = Depends(get_db)):
    slot = (
        db.query(TimeSlot)
        .options(joinedload(TimeSlot.court).joinedload(Court.venue))
        .filter(TimeSlot.id == slot_id)
        .first()
    )
    if not slot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Time slot not found",
        )

    if db.scalar(select(HoldSessionSlot).where(HoldSessionSlot.active_slot_id == slot_id)):
        raise HTTPException(409, "Session-owned slots must be confirmed through the HOLD session API")

    if slot.status == "CONFIRMED":
        return build_internal_slot_response(slot)

    now = now_vn()
    if slot.status != "HOLD":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot confirm slot in status {slot.status}",
        )

    if slot.hold_expires_at is not None and slot.hold_expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Slot hold has expired",
        )

    stmt = (
        update(TimeSlot)
        .where(
            and_(
                TimeSlot.id == slot_id,
                TimeSlot.status == "HOLD",
                TimeSlot.version == slot.version,
            )
        )
        .values(
            status="CONFIRMED",
            hold_expires_at=None,
            version=slot.version + 1,
        )
    )
    result = db.execute(stmt)
    db.commit()

    if result.rowcount == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Concurrent slot modification detected",
        )

    db.expire_all()
    updated_slot = (
        db.query(TimeSlot)
        .options(joinedload(TimeSlot.court).joinedload(Court.venue))
        .filter(TimeSlot.id == slot_id)
        .first()
    )
    return build_internal_slot_response(updated_slot)


@router.post("/slots/{slot_id}/release", response_model=SlotInternalResponse)
def internal_release_slot(slot_id: int, db: Session = Depends(get_db)):
    slot = (
        db.query(TimeSlot)
        .options(joinedload(TimeSlot.court).joinedload(Court.venue))
        .filter(TimeSlot.id == slot_id)
        .first()
    )
    if not slot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Time slot not found",
        )

    if db.scalar(select(HoldSessionSlot).where(HoldSessionSlot.active_slot_id == slot_id)):
        raise HTTPException(409, "Session-owned slots must be released through the HOLD session API")

    if slot.status == "AVAILABLE":
        return build_internal_slot_response(slot)

    current_version = slot.version
    stmt = (
        update(TimeSlot)
        .where(
            and_(
                TimeSlot.id == slot_id,
                TimeSlot.status.in_(["HOLD", "CONFIRMED"]),
                TimeSlot.version == current_version,
            )
        )
        .values(
            status="AVAILABLE",
            hold_expires_at=None,
            version=current_version + 1,
        )
    )
    result = db.execute(stmt)
    db.commit()

    db.expire_all()
    latest_slot = (
        db.query(TimeSlot)
        .options(joinedload(TimeSlot.court).joinedload(Court.venue))
        .filter(TimeSlot.id == slot_id)
        .first()
    )

    if result.rowcount == 0:
        if latest_slot and latest_slot.status == "AVAILABLE":
            return build_internal_slot_response(latest_slot)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Concurrent slot modification detected during release",
        )

    return build_internal_slot_response(latest_slot)


@router.post("/hold-sessions", response_model=HoldSessionRead, status_code=status.HTTP_201_CREATED)
def internal_create_hold_session(
    payload: HoldSessionCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    db: Session = Depends(get_db),
):
    return create_session(
        db,
        payload.customer_id,
        payload.slot_ids,
        idempotency_key,
        payload.enforce_customer_limits,
    )


@router.post("/hold-sessions/{session_id}/slots", response_model=HoldSessionRead)
def internal_add_hold_session_slots(
    session_id: str,
    payload: HoldSessionAddSlots,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    db: Session = Depends(get_db),
):
    return add_slots(db, session_id, payload.customer_id, payload.slot_ids, idempotency_key)


@router.post("/hold-sessions/{session_id}/slots/{slot_id}/replace", response_model=HoldSessionRead)
def internal_replace_hold_session_slot(
    session_id: str,
    slot_id: int,
    payload: HoldSessionReplaceSlot,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    db: Session = Depends(get_db),
):
    return replace_slot(
        db, session_id, slot_id, payload.new_slot_id, payload.customer_id, idempotency_key
    )


@router.put("/hold-sessions/{session_id}/slots/selection", response_model=HoldSessionRead)
def internal_replace_hold_session_selection(
    session_id: str,
    payload: HoldSessionReplaceSelection,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    db: Session = Depends(get_db),
):
    return replace_selection(db, session_id, payload.customer_id, payload.slot_ids, idempotency_key)


@router.get("/hold-sessions/{session_id}", response_model=HoldSessionRead)
def internal_get_hold_session(
    session_id: str,
    customer_id: int = Query(..., gt=0),
    db: Session = Depends(get_db),
):
    return get_session(db, session_id, customer_id)


@router.post("/hold-sessions/{session_id}/slots/{slot_id}/release", response_model=HoldSessionRead)
def internal_release_hold_session_slot(
    session_id: str,
    slot_id: int,
    payload: HoldSessionOwner,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    db: Session = Depends(get_db),
):
    return release_slot(db, session_id, slot_id, payload.customer_id, idempotency_key)


@router.post("/hold-sessions/{session_id}/release", response_model=HoldSessionRead)
def internal_release_hold_session(
    session_id: str,
    payload: HoldSessionOwner,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    db: Session = Depends(get_db),
):
    return release_session(db, session_id, payload.customer_id, idempotency_key)


@router.post("/hold-sessions/{session_id}/cancel-confirmed", response_model=HoldSessionRead)
def internal_cancel_confirmed_hold_session(
    session_id: str,
    payload: HoldSessionOwner,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    db: Session = Depends(get_db),
):
    return cancel_confirmed_session(db, session_id, payload.customer_id, idempotency_key)


@router.post("/hold-sessions/{session_id}/claim", response_model=HoldSessionRead)
def internal_claim_hold_session(
    session_id: str,
    payload: HoldSessionConfirm,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    db: Session = Depends(get_db),
):
    return claim_session(db, session_id, payload.customer_id, payload.expected_slot_ids, idempotency_key)


@router.post("/hold-sessions/{session_id}/confirm", response_model=HoldSessionRead)
def internal_confirm_hold_session(
    session_id: str,
    payload: HoldSessionConfirm,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    db: Session = Depends(get_db),
):
    return confirm_session(db, session_id, payload.customer_id, payload.expected_slot_ids, idempotency_key)


@router.get("/venues/{venue_id}/ownership", response_model=VenueOwnershipResponse)
def internal_verify_venue_ownership(
    venue_id: int,
    owner_id: int = Query(...),
    db: Session = Depends(get_db),
):
    venue = db.query(Venue).filter(Venue.id == venue_id).first()
    if not venue:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Venue not found",
        )

    return VenueOwnershipResponse(
        venue_id=venue.id,
        owner_id=owner_id,
        is_owner=(venue.owner_id == owner_id),
    )


@router.get("/venues/{venue_id}/owner", response_model=VenueOwnerResponse)
def internal_get_venue_owner(venue_id: int, db: Session = Depends(get_db)):
    venue = db.query(Venue).filter(Venue.id == venue_id).first()
    if not venue:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venue not found")
    return VenueOwnerResponse(venue_id=venue.id, owner_id=venue.owner_id)
