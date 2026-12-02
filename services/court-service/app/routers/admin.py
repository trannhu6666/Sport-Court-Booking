from datetime import datetime
from typing import Any, Dict, List, Optional
import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session, joinedload
from app.database import get_db
from app.config import settings
from app.models import Court, CourtReview, SportCategory, Venue
from app.routers.owner import save_court_media, save_venue_image
from app.routers.public import serialize_court
from app.schemas import (
    CourtOut,
    AdminCourtCreate,
    AdminVenueCreate,
    CourtUpdate,
    ReviewModerateIn,
    ReviewOut,
    ReviewManagementOut,
    MediaOut,
    SportCreate,
    SportOut,
    SportUpdate,
    StatusPatchIn,
    VenueOut,
    VenueUpdate,
)
from app.security import require_role

router = APIRouter(prefix="/api/v1/admin", tags=["Admin Court & Review Moderation"])


def _require_active_owner(owner_id: int) -> None:
    if not settings.AUTH_SERVICE_URL or not settings.INTERNAL_TOKEN:
        raise HTTPException(503, "Auth Service identity verification is not configured")
    try:
        response = httpx.get(
            f"{settings.AUTH_SERVICE_URL.rstrip('/')}/internal/users/{owner_id}/role",
            headers={"X-Internal-Token": settings.INTERNAL_TOKEN}, timeout=5,
        )
        if response.status_code == 404:
            raise HTTPException(422, "Selected venue owner does not exist")
        if response.status_code in {401, 403} or response.status_code >= 500:
            raise HTTPException(503, "Auth Service identity verification is unavailable")
        response.raise_for_status()
        identity = response.json()
        if (not isinstance(identity, dict) or type(identity.get("user_id")) is not int
                or identity["user_id"] != owner_id or identity.get("role") != "OWNER"
                or identity.get("is_active") is not True):
            raise HTTPException(422, "Selected venue owner must be an active Owner account")
    except HTTPException:
        raise
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Auth Service identity verification is unavailable") from exc
    except (ValueError, TypeError):
        raise HTTPException(502, "Auth Service returned an invalid identity response") from None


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
            image_url=v.image_url,
            created_at=v.created_at,
            updated_at=v.updated_at,
            courts=[serialize_court(c) for c in v.courts],
        )
        for v in venues
    ]


@router.post("/venues", response_model=VenueOut, status_code=status.HTTP_201_CREATED)
def admin_create_venue(
    data: AdminVenueCreate,
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    _require_active_owner(data.owner_id)
    venue = Venue(owner_id=data.owner_id, name=data.name.strip(), address=data.address.strip(), status=data.status)
    db.add(venue)
    db.commit()
    db.refresh(venue)
    return VenueOut(
        id=venue.id, owner_id=venue.owner_id, name=venue.name, status=venue.status,
        address=venue.address, created_at=venue.created_at, updated_at=venue.updated_at, courts=[],
    )


@router.put("/venues/{venue_id}", response_model=VenueOut)
def admin_update_venue(
    venue_id: int,
    data: VenueUpdate,
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    venue = db.query(Venue).filter(Venue.id == venue_id).first()
    if venue is None:
        raise HTTPException(404, "Venue not found")
    if data.name is not None:
        venue.name = data.name.strip()
    if data.address is not None:
        venue.address = data.address.strip()
    if data.status is not None:
        venue.status = data.status
    venue.updated_at = datetime.utcnow()
    db.commit()
    refreshed = db.query(Venue).options(
        joinedload(Venue.courts).joinedload(Court.sport_category),
        joinedload(Venue.courts).joinedload(Court.media),
    ).filter(Venue.id == venue_id).first()
    return VenueOut(
        id=refreshed.id, owner_id=refreshed.owner_id, name=refreshed.name, status=refreshed.status,
        address=refreshed.address, image_url=refreshed.image_url, created_at=refreshed.created_at, updated_at=refreshed.updated_at,
        courts=[serialize_court(court) for court in refreshed.courts],
    )


@router.post("/venues/{venue_id}/image", response_model=VenueOut)
async def admin_upload_venue_image(
    venue_id: int,
    file: UploadFile = File(...),
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    venue = db.query(Venue).filter(Venue.id == venue_id).first()
    if venue is None:
        raise HTTPException(404, "Venue not found")
    venue = await save_venue_image(venue, file, db)
    return VenueOut(
        id=venue.id, owner_id=venue.owner_id, name=venue.name, status=venue.status,
        address=venue.address, image_url=venue.image_url, created_at=venue.created_at,
        updated_at=venue.updated_at, courts=[],
    )


@router.post("/venues/{venue_id}/courts", response_model=CourtOut, status_code=status.HTTP_201_CREATED)
def admin_create_court(
    venue_id: int,
    data: AdminCourtCreate,
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    if data.venue_id != venue_id:
        raise HTTPException(422, "Court venue_id must match the route venue_id")
    venue = db.get(Venue, venue_id)
    if venue is None:
        raise HTTPException(404, "Venue not found")
    sport = db.query(SportCategory).filter(SportCategory.id == data.sport_category_id, SportCategory.status == "ACTIVE").first()
    if sport is None:
        raise HTTPException(422, "Selected sport is missing or inactive")
    court = Court(venue_id=venue_id, sport_category_id=data.sport_category_id, name=data.name.strip(),
                  price_per_hour=data.price_per_hour, status=data.status)
    db.add(court)
    db.commit()
    created = db.query(Court).options(joinedload(Court.sport_category), joinedload(Court.media)).filter(Court.id == court.id).first()
    return serialize_court(created)


@router.put("/courts/{court_id}", response_model=CourtOut)
def admin_update_court(
    court_id: int,
    data: CourtUpdate,
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    court = db.query(Court).filter(Court.id == court_id).first()
    if court is None:
        raise HTTPException(404, "Court not found")
    if data.sport_category_id is not None:
        sport = db.query(SportCategory).filter(SportCategory.id == data.sport_category_id, SportCategory.status == "ACTIVE").first()
        if sport is None:
            raise HTTPException(422, "Selected sport is missing or inactive")
        court.sport_category_id = data.sport_category_id
    if data.name is not None:
        court.name = data.name.strip()
    if data.price_per_hour is not None:
        court.price_per_hour = data.price_per_hour
    if data.status is not None:
        court.status = data.status
    db.commit()
    refreshed = db.query(Court).options(joinedload(Court.sport_category), joinedload(Court.media)).filter(Court.id == court_id).first()
    return serialize_court(refreshed)


@router.post("/courts/{court_id}/media", response_model=MediaOut, status_code=status.HTTP_201_CREATED)
async def admin_upload_court_media(
    court_id: int,
    file: UploadFile = File(...),
    is_primary: bool = Form(default=False),
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    court = db.query(Court).filter(Court.id == court_id).first()
    if court is None:
        raise HTTPException(404, "Court not found")
    return await save_court_media(court, file, is_primary, db)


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
        image_url=venue.image_url,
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


@router.get("/reviews", response_model=List[ReviewManagementOut])
def admin_list_reviews(
    review_status: Optional[str] = Query(default=None, alias="status"),
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    query = (
        db.query(CourtReview)
        .join(Court, Court.id == CourtReview.court_id)
        .join(Venue, Venue.id == Court.venue_id)
        .options(joinedload(CourtReview.court).joinedload(Court.venue))
    )
    if review_status:
        query = query.filter(CourtReview.status == review_status.upper())
    reviews = query.order_by(CourtReview.created_at.desc(), CourtReview.id.desc()).all()
    return [
        {
            "id": review.id,
            "court_id": review.court_id,
            "court_name": review.court.name,
            "venue_id": review.court.venue.id,
            "venue_name": review.court.venue.name,
            "venue_address": review.court.venue.address,
            "customer_id": review.customer_id,
            "customer_name": review.customer_name,
            "rating": review.rating,
            "comment": review.comment,
            "owner_reply": review.owner_reply,
            "replied_at": review.replied_at,
            "status": review.status,
            "report_reason": review.report_reason,
            "created_at": review.created_at,
            "updated_at": review.updated_at,
        }
        for review in reviews
    ]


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


@router.delete("/reviews/{review_id}")
def admin_delete_review(
    review_id: int,
    user: Dict[str, Any] = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    review = db.query(CourtReview).filter(CourtReview.id == review_id).first()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found")
    db.delete(review)
    db.commit()
    return {"message": "Review deleted successfully", "review_id": review_id}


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
