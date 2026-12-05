from datetime import datetime
from typing import Any, Dict
import httpx
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.models import Court, CourtReview, Venue
from app.schemas import (
    CourtReviewsResponse,
    ReviewCreate,
    ReviewOut,
    ReviewUpdate,
)
from app.security import require_role

router = APIRouter(prefix="/api/v1", tags=["Court Reviews"])


async def verify_completed_booking(
    booking_id: int,
    court_id: int,
    raw_token: str,
) -> bool:
    url = f"{settings.BOOKING_SERVICE_URL}/api/v1/bookings/{booking_id}"
    headers = {"Authorization": f"Bearer {raw_token}"}

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url, headers=headers)

            if resp.status_code == 404:
                return False
            if resp.status_code == 403:
                return False
            if resp.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Unable to verify completed booking",
    )

            booking = resp.json()

            return (
                int(booking.get("court_id", 0)) == int(court_id)
                and str(booking.get("status", "")).upper() == "COMPLETED"
            )

    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Booking Service unavailable to verify booking",
        )

@router.get("/courts/{court_id}/reviews", response_model=CourtReviewsResponse)
def get_court_reviews(
    court_id: int,
    limit: int = Query(default=3, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    court = db.query(Court).filter(Court.id == court_id).first()
    if not court:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Court not found",
        )

    visible_filter = (
        CourtReview.court_id == court_id,
        CourtReview.status == "VISIBLE",
    )
    total, average = (
        db.query(func.count(CourtReview.id), func.avg(CourtReview.rating))
        .filter(*visible_filter)
        .one()
    )
    reviews = (
        db.query(CourtReview)
        .filter(*visible_filter)
        .order_by(CourtReview.created_at.desc(), CourtReview.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    total = int(total or 0)
    average_rating = round(float(average or 0), 2)

    return CourtReviewsResponse(
        court_id=court_id,
        average_rating=average_rating,
        total_reviews=total,
        reviews=reviews,
        has_more=offset + len(reviews) < total,
    )


@router.get("/reviews/me/booking-ids", response_model=list[int])
def get_my_reviewed_booking_ids(
    user: Dict[str, Any] = Depends(require_role("CUSTOMER")),
    db: Session = Depends(get_db),
):
    reviewed = (
        db.query(CourtReview.booking_id)
        .filter(
            CourtReview.customer_id == user["user_id"],
            CourtReview.booking_id.isnot(None),
        )
        .all()
    )

    return [int(row[0]) for row in reviewed]


@router.post(
    "/courts/{court_id}/reviews",
    response_model=ReviewOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_court_review(
    court_id: int,
    data: ReviewCreate,
    user: Dict[str, Any] = Depends(require_role("CUSTOMER")),
    db: Session = Depends(get_db),
):
    court = (
        db.query(Court)
        .join(Venue, Court.venue_id == Venue.id)
        .filter(Court.id == court_id, Court.status == "ACTIVE", Venue.status == "ACTIVE")
        .first()
    )
    if not court:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active court not found",
        )

    comment_clean = data.comment.strip()
    if not comment_clean:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Review comment cannot be empty",
        )

    
    eligible = await verify_completed_booking(
        data.booking_id,
        court_id,
        user["raw_token"],
    )

    if not eligible:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only customers with a completed booking for this court can submit a review",
        )

    existing_review = (
        db.query(CourtReview)
        .filter(CourtReview.booking_id == data.booking_id)
        .first()
    )

    if existing_review:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This booking has already been reviewed",
        )

    review = CourtReview(
        booking_id=data.booking_id,
        court_id=court_id,
        customer_id=user["user_id"],
        customer_name=str(user["full_name"])[:100],
        rating=data.rating,
        comment=comment_clean,
        status="VISIBLE",
    )
    
    db.add(review)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This booking has already been reviewed",
        )

    db.refresh(review)
    return review


@router.delete("/reviews/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_own_review(
    review_id: int,
    user: Dict[str, Any] = Depends(require_role("CUSTOMER")),
    db: Session = Depends(get_db),
):
    review = db.query(CourtReview).filter(CourtReview.id == review_id).first()
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found",
        )

    if review.customer_id != user["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own reviews",
        )

    review.status = "DELETED"
    review.updated_at = datetime.utcnow()

    db.commit()
    return None