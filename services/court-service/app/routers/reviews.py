from datetime import datetime
from typing import Any, Dict, List
import httpx
from fastapi import APIRouter, Depends, HTTPException, status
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

ELIGIBLE_BOOKING_STATUSES = {"CONFIRMED", "CHECKED_IN", "COMPLETED"}


def _extract_bookings_list(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("items", "data", "results", "bookings"):
            if isinstance(payload.get(key), list):
                return payload[key]
    return []


async def verify_customer_booking_eligibility(court_id: int, raw_token: str) -> bool:
    url = f"{settings.BOOKING_SERVICE_URL}/api/v1/bookings/me"
    headers = {"Authorization": f"Bearer {raw_token}"}
    target_court_id = int(court_id)

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            page = 1
            while page <= 20:
                params = {"page": page, "limit": 100} if page > 1 else None
                resp = await client.get(url, headers=headers, params=params)
                if resp.status_code != 200:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Unable to verify customer booking history",
                    )

                payload = resp.json()
                bookings = _extract_bookings_list(payload)
                for booking in bookings:
                    try:
                        b_court_id = int(booking.get("court_id"))
                    except (TypeError, ValueError):
                        continue
                    b_status = str(booking.get("status", "")).upper()
                    if b_court_id == target_court_id and b_status in ELIGIBLE_BOOKING_STATUSES:
                        return True

                if isinstance(payload, list) or not isinstance(payload, dict):
                    break

                total_pages = payload.get("total_pages") or payload.get("pages")
                has_next = bool(payload.get("next") or payload.get("has_next"))
                if total_pages and page < int(total_pages):
                    page += 1
                elif has_next and bookings:
                    page += 1
                else:
                    break
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Booking Service unavailable to verify booking eligibility",
        )

    return False


@router.get("/courts/{court_id}/reviews", response_model=CourtReviewsResponse)
def get_court_reviews(court_id: int, db: Session = Depends(get_db)):
    court = db.query(Court).filter(Court.id == court_id).first()
    if not court:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Court not found",
        )

    reviews = (
        db.query(CourtReview)
        .filter(
            CourtReview.court_id == court_id,
            CourtReview.status.in_(["VISIBLE", "REPORTED"]),
        )
        .order_by(CourtReview.created_at.desc())
        .all()
    )

    total = len(reviews)
    avg = round(sum(r.rating for r in reviews) / total, 2) if total > 0 else 0.0

    return CourtReviewsResponse(
        court_id=court_id,
        average_rating=avg,
        total_reviews=total,
        reviews=reviews,
    )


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

    eligible = await verify_customer_booking_eligibility(court_id, user["raw_token"])
    if not eligible:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You must have a confirmed, checked-in, or completed booking for this court to submit a review",
        )

    review = CourtReview(
        court_id=court_id,
        customer_id=user["user_id"],
        customer_name=str(user["full_name"])[:100],
        rating=data.rating,
        comment=comment_clean,
        status="VISIBLE",
    )
    db.add(review)
    db.commit()
    db.refresh(review)
    return review


@router.put("/reviews/{review_id}", response_model=ReviewOut)
def update_own_review(
    review_id: int,
    data: ReviewUpdate,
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
            detail="You can only edit your own reviews",
        )

    if data.rating is not None:
        review.rating = data.rating
    if data.comment is not None:
        comment_clean = data.comment.strip()
        if not comment_clean:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Review comment cannot be empty",
            )
        review.comment = comment_clean

    review.updated_at = datetime.utcnow()
    db.commit()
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

    db.delete(review)
    db.commit()
    return None