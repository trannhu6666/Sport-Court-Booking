from datetime import datetime
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload
from app.database import get_db
from app.models import Court, CourtReview, SportCategory, Venue
from app.routers.public import serialize_court
from app.schemas import (
    CourtOut,
    ReviewModerateIn,
    ReviewOut,
    SportCreate,
    SportOut,
    SportUpdate,
    StatusPatchIn,
    VenueOut,
)
from app.security import require_role

router = APIRouter(prefix="/api/v1/admin", tags=["Admin Court & Review Moderation"])


@router.get("/venues", response_model=List[VenueOut])
def admin_list_all_venues(
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    venues = (
        db.query(Venue)
        .options(
            joinedload(Venue.courts).joinedload(Court.sport_category),
            joinedload(Venue.courts).joinedload(Court.media),
        )
        .order_by(Venue.id.asc())
        .all()
    )
    return [
        VenueOut(
            id=v.id,
            owner_id=v.owner_id,
            name=v.name,
            status=v.status,
            address=v.address,
            created_at=v.created_at,
            updated_at=v.updated_at,
            courts=[serialize_court(c) for c in v.courts],
        )
        for v in venues
    ]


@router.patch("/venues/{venue_id}/status", response_model=VenueOut)
def admin_update_venue_status(
    venue_id: int,
    data: StatusPatchIn,
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    target_status = data.status.upper()
    if target_status not in {"ACTIVE", "INACTIVE"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Venue status must be ACTIVE or INACTIVE",
        )

    venue = (
        db.query(Venue)
        .options(
            joinedload(Venue.courts).joinedload(Court.sport_category),
            joinedload(Venue.courts).joinedload(Court.media),
        )
        .filter(Venue.id == venue_id)
        .first()
    )
    if not venue:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Venue not found",
        )

    venue.status = target_status
    venue.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(venue)
    return VenueOut(
        id=venue.id,
        owner_id=venue.owner_id,
        name=venue.name,
        status=venue.status,
        address=venue.address,
        created_at=venue.created_at,
        updated_at=venue.updated_at,
        courts=[serialize_court(c) for c in venue.courts],
    )


@router.patch("/courts/{court_id}/status", response_model=CourtOut)
def admin_update_court_status(
    court_id: int,
    data: StatusPatchIn,
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    target_status = data.status.upper()
    if target_status not in {"ACTIVE", "MAINTENANCE"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Court status must be ACTIVE or MAINTENANCE",
        )

    court = (
        db.query(Court)
        .options(joinedload(Court.sport_category), joinedload(Court.media))
        .filter(Court.id == court_id)
        .first()
    )
    if not court:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Court not found",
        )

    court.status = target_status
    db.commit()
    db.refresh(court)
    return serialize_court(court)


@router.get("/reviews", response_model=List[ReviewOut])
def admin_list_reviews(
    review_status: Optional[str] = Query(default=None, alias="status"),
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    query = db.query(CourtReview)
    if review_status:
        query = query.filter(CourtReview.status == review_status.upper())
    return query.order_by(CourtReview.created_at.desc()).all()


@router.patch("/reviews/{review_id}/moderate", response_model=ReviewOut)
def admin_moderate_review(
    review_id: int,
    data: ReviewModerateIn,
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    review = db.query(CourtReview).filter(CourtReview.id == review_id).first()
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found",
        )

    review.status = data.status
    review.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(review)
    return review


@router.get("/sports", response_model=List[SportOut])
def admin_list_sports(
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    return db.query(SportCategory).order_by(SportCategory.id.asc()).all()


@router.post("/sports", response_model=SportOut, status_code=status.HTTP_201_CREATED)
def admin_create_sport(
    data: SportCreate,
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    name_clean = data.name.strip()
    existing = (
        db.query(SportCategory)
        .filter(SportCategory.name.ilike(name_clean))
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Sport category already exists",
        )

    sport = SportCategory(name=name_clean, status=data.status)
    db.add(sport)
    db.commit()
    db.refresh(sport)
    return sport


@router.put("/sports/{sport_id}", response_model=SportOut)
def admin_update_sport(
    sport_id: int,
    data: SportUpdate,
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    sport = db.query(SportCategory).filter(SportCategory.id == sport_id).first()
    if not sport:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sport category not found",
        )

    if data.name is not None:
        name_clean = data.name.strip()
        duplicate = (
            db.query(SportCategory)
            .filter(
                SportCategory.name.ilike(name_clean),
                SportCategory.id != sport_id,
            )
            .first()
        )
        if duplicate:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Sport category name already exists",
            )
        sport.name = name_clean

    if data.status is not None:
        sport.status = data.status

    db.commit()
    db.refresh(sport)
    return sport