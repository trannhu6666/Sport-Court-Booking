from datetime import date, datetime, timezone
from typing import List, Optional
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, joinedload
from app.database import get_db
from app.models import Court, HoldSessionSlot, SportCategory, TimeSlot, Venue
from app.schemas import CourtOut, SlotOut, SportOut, VenueOut
from app.hold_sessions import expire_due_sessions

router = APIRouter(prefix="/api/v1", tags=["Public Courts & Schedules"])

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

def now_vn() -> datetime:
    return datetime.now(VN_TZ).replace(tzinfo=None)

def serialize_court(court: Court) -> CourtOut:
    return CourtOut(
        id=court.id,
        venue_id=court.venue_id,
        sport_category_id=court.sport_category_id,
        sport_name=court.sport_category.name if court.sport_category else None,
        name=court.name,
        price_per_hour=court.price_per_hour,
        status=court.status,
        media=court.media,
    )


@router.get("/sports", response_model=List[SportOut])
def list_active_sports(db: Session = Depends(get_db)):
    return (
        db.query(SportCategory)
        .filter(SportCategory.status == "ACTIVE")
        .order_by(SportCategory.id.asc())
        .all()
    )


@router.get("/venues", response_model=List[VenueOut])
def search_venues(
    keyword: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    sport_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Venue)
        .options(
            joinedload(Venue.courts).joinedload(Court.sport_category),
            joinedload(Venue.courts).joinedload(Court.media),
        )
        .filter(Venue.status == "ACTIVE")
    )

    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.filter(
            or_(Venue.name.ilike(pattern), Venue.address.ilike(pattern))
        )

    if location:
        query = query.filter(Venue.address.ilike(f"%{location.strip()}%"))

    venues = query.order_by(Venue.id.asc()).all()
    results: List[VenueOut] = []

    for venue in venues:
        active_courts = [
            c for c in venue.courts
            if c.status == "ACTIVE"
            and c.sport_category is not None
            and c.sport_category.status == "ACTIVE"
        ]
        if sport_id is not None:
            active_courts = [
                c for c in active_courts if c.sport_category_id == sport_id
            ]
            if not active_courts:
                continue

        results.append(
            VenueOut(
                id=venue.id,
                owner_id=venue.owner_id,
                name=venue.name,
                status=venue.status,
                address=venue.address,
                image_url=venue.image_url,
                created_at=venue.created_at,
                updated_at=venue.updated_at,
                courts=[serialize_court(c) for c in active_courts],
            )
        )

    return results


@router.get("/venues/{venue_id}/courts", response_model=VenueOut)
def get_venue_courts(venue_id: int, db: Session = Depends(get_db)):
    venue = (
        db.query(Venue)
        .options(
            joinedload(Venue.courts).joinedload(Court.sport_category),
            joinedload(Venue.courts).joinedload(Court.media),
        )
        .filter(Venue.id == venue_id, Venue.status == "ACTIVE")
        .first()
    )
    if not venue:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active venue not found",
        )

    return VenueOut(
        id=venue.id,
        owner_id=venue.owner_id,
        name=venue.name,
        status=venue.status,
        address=venue.address,
        image_url=venue.image_url,
        created_at=venue.created_at,
        updated_at=venue.updated_at,
        courts=[
            serialize_court(c)
            for c in venue.courts
            if c.status == "ACTIVE"
            and c.sport_category is not None
            and c.sport_category.status == "ACTIVE"
        ],
    )


@router.get("/courts/{court_id}/slots", response_model=List[SlotOut])
def get_court_slots(
    court_id: int,
    target_date: date = Query(..., alias="date"),
    db: Session = Depends(get_db),
):
    court = (
        db.query(Court)
        .join(Venue, Court.venue_id == Venue.id)
        .join(SportCategory, Court.sport_category_id == SportCategory.id)
        .filter(Court.id == court_id, Venue.status == "ACTIVE")
        .first()
    )
    if not court:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Court not found",
        )

    if court.status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Court is currently under maintenance",
        )

    if court.sport_category.status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Court not found",
        )

    # Process expired session-owned holds as a unit before exposing availability.
    expire_due_sessions(db)
    now = now_vn()
    slots = (
        db.query(TimeSlot)
        .filter(TimeSlot.court_id == court_id, TimeSlot.slot_date == target_date)
        .order_by(TimeSlot.start_time.asc())
        .all()
    )

    owned_slot_ids = set(
        db.scalars(
            select(HoldSessionSlot.active_slot_id).where(
                HoldSessionSlot.active_slot_id.in_([slot.id for slot in slots])
            )
        )
    ) if slots else set()
    changed = False
    # Match the session APIs' ascending slot-ID lock order even though the
    # public response remains ordered by start time.
    for slot in sorted(slots, key=lambda item: item.id):
        if (
            slot.status == "HOLD"
            and slot.hold_expires_at is not None
            and slot.hold_expires_at <= now
            and slot.id not in owned_slot_ids
        ):
            result = db.execute(
                update(TimeSlot)
                .where(
                    TimeSlot.id == slot.id,
                    TimeSlot.version == slot.version,
                    TimeSlot.status == "HOLD",
                    TimeSlot.hold_expires_at <= now,
                )
                .values(
                    status="AVAILABLE",
                    hold_expires_at=None,
                    version=slot.version + 1,
                )
            )
            changed = changed or result.rowcount > 0

    if changed:
        db.commit()
        slots = (
            db.query(TimeSlot)
            .filter(TimeSlot.court_id == court_id, TimeSlot.slot_date == target_date)
            .order_by(TimeSlot.start_time.asc())
            .all()
        )

    return [
        SlotOut(
            id=slot.id,
            court_id=slot.court_id,
            slot_date=slot.slot_date,
            start_time=slot.start_time,
            end_time=slot.end_time,
            status=slot.status,
            hold_expires_at=(slot.hold_expires_at.replace(tzinfo=VN_TZ) if slot.hold_expires_at else None),
            version=slot.version,
        )
        for slot in slots
    ]
