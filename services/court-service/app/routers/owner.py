from datetime import date, datetime
import io
import logging
import re
from typing import Any, Dict, List, Optional
import uuid
from urllib.parse import urlparse
from zoneinfo import ZoneInfo
import cloudinary
import cloudinary.uploader
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from starlette.concurrency import run_in_threadpool
from sqlalchemy.orm import Session, joinedload
from app.config import settings
from app.database import get_db
from app.models import Court, CourtMedia, CourtReview, HoldSessionSlot, SportCategory, TimeSlot, Venue
from app.routers.public import serialize_court
from app.schemas import (
    CourtCreate,
    CourtOut,
    CourtUpdate,
    MediaOut,
    ReviewOut,
    ReviewManagementOut,
    ReviewReplyIn,
    ReviewReportIn,
    SlotBatchCreate,
    SlotOut,
    SlotStatusUpdate,
    SlotUpdate,
    VenueCreate,
    VenueOut,
    VenueUpdate,
)
from app.security import require_role

router = APIRouter(prefix="/api/v1/owner", tags=["Owner Court Management"])
logger = logging.getLogger(__name__)

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
ALLOWED_VIDEO_TYPES = {"video/mp4", "video/webm"}


def detect_media_type(header: bytes) -> Optional[str]:
    if header.startswith(b"\xff\xd8\xff"):
        return "IMAGE"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "IMAGE"
    if header.startswith((b"GIF87a", b"GIF89a")):
        return "IMAGE"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "IMAGE"
    if len(header) >= 12 and header[4:8] == b"ftyp":
        return "VIDEO"
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        return "VIDEO"
    return None


def detect_image_content_type(header: bytes) -> Optional[str]:
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if header.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "image/webp"
    return None


def configure_cloudinary() -> None:
    if (
        not settings.CLOUDINARY_CLOUD_NAME
        or not settings.CLOUDINARY_API_KEY
        or not settings.CLOUDINARY_API_SECRET
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cloudinary credentials are not configured on Court Service",
        )
    cloudinary.config(
        cloud_name=settings.CLOUDINARY_CLOUD_NAME,
        api_key=settings.CLOUDINARY_API_KEY,
        api_secret=settings.CLOUDINARY_API_SECRET,
        secure=True,
    )


def _read_cloudinary_url(upload_result: Any, expected_resource_type: str) -> str | None:
    secure_url = upload_result.get("secure_url") if isinstance(upload_result, dict) else None
    try:
        parsed = urlparse(secure_url) if isinstance(secure_url, str) else None
        parsed_port = parsed.port if parsed else None
    except ValueError:
        return None
    path_parts = parsed.path.strip("/").split("/") if parsed else []
    if (
        not parsed
        or parsed.scheme != "https"
        or parsed.hostname != "res.cloudinary.com"
        or parsed.username is not None
        or parsed.password is not None
        or parsed_port is not None
        or len(path_parts) < 4
        or path_parts[0] != settings.CLOUDINARY_CLOUD_NAME
        or path_parts[1] != expected_resource_type
        or path_parts[2] != "upload"
    ):
        return None
    return secure_url


async def _cleanup_cloudinary_upload(upload_result: Any, fallback_public_id: str, resource_type: str) -> None:
    returned_public_id = upload_result.get("public_id") if isinstance(upload_result, dict) else None
    public_id = returned_public_id if isinstance(returned_public_id, str) and returned_public_id else fallback_public_id
    try:
        await run_in_threadpool(
            cloudinary.uploader.destroy,
            public_id,
            resource_type=resource_type,
            invalidate=True,
        )
    except Exception as exc:
        logger.warning("Cloudinary cleanup failed (resource_type=%s, error_type=%s)", resource_type, type(exc).__name__)


def _log_cloudinary_upload_error(operation: str, exc: Exception) -> None:
    """Log useful provider diagnostics without leaking credentials or signed values."""
    error_message = getattr(exc, "message", None)
    if not isinstance(error_message, str) or not error_message.strip():
        error_message = str(exc)
    for secret in (settings.CLOUDINARY_API_SECRET, settings.CLOUDINARY_API_KEY):
        if secret:
            error_message = error_message.replace(secret, "[REDACTED]")
    error_message = re.sub(
        r"(?i)(authorization\s*[:=]\s*)[^\r\n,;]+",
        r"\1[REDACTED]",
        error_message,
    )
    error_message = re.sub(
        r"(?i)(api[_-]?(?:key|secret)|signature|secure[_-]?hash|authorization|token|vnp_[a-z0-9_]*hash)(\s*[:=]\s*)[^\s&,;]+",
        r"\1\2[REDACTED]",
        error_message,
    )
    error_message = " ".join(error_message.split())[:300]
    provider_status = next(
        (value for value in (getattr(exc, "http_code", None), getattr(exc, "status_code", None))
         if isinstance(value, int) and 100 <= value <= 599),
        None,
    )
    logger.warning(
        "Cloudinary upload failed (operation=%s, exception_type=%s, http_status=%s, provider_error=%s)",
        operation,
        type(exc).__name__,
        provider_status if provider_status is not None else "unknown",
        error_message or "No provider message",
    )


async def save_venue_image(venue: Venue, file: UploadFile, db: Session) -> Venue:
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(400, "Unsupported image format. Allowed: JPEG, PNG, WEBP, GIF")
    content = await file.read(settings.MAX_UPLOAD_SIZE + 1)
    if not content or len(content) > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(400, "Image is empty or exceeds 20MB limit")
    if detect_image_content_type(content[:32]) != content_type:
        raise HTTPException(400, "Image signature does not match declared media type")

    configure_cloudinary()
    public_id = f"venue_{venue.id}_{uuid.uuid4().hex}"
    try:
        upload_result = await run_in_threadpool(
            cloudinary.uploader.upload,
            io.BytesIO(content),
            folder="soa_venues",
            public_id=public_id,
            resource_type="image",
            overwrite=False,
        )
    except Exception as exc:
        _log_cloudinary_upload_error("venue_image", exc)
        raise HTTPException(502, "Venue image upload failed. Check Cloudinary configuration and try again.") from None

    secure_url = _read_cloudinary_url(upload_result, "image")
    if not secure_url:
        await _cleanup_cloudinary_upload(upload_result, public_id, "image")
        raise HTTPException(502, "Cloudinary did not return a valid secure image URL")

    venue.image_url = secure_url
    venue.updated_at = datetime.utcnow()
    try:
        db.commit()
        db.refresh(venue)
    except Exception:
        db.rollback()
        await _cleanup_cloudinary_upload(upload_result, public_id, "image")
        raise HTTPException(500, "Venue image could not be saved. Retry the upload.") from None
    return venue


async def save_court_media(court: Court, file: UploadFile, is_primary: bool, db: Session) -> CourtMedia:
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_IMAGE_TYPES and content_type not in ALLOWED_VIDEO_TYPES:
        raise HTTPException(400, "Unsupported media format. Allowed: JPEG, PNG, WEBP, GIF, MP4, WEBM")
    content = await file.read(settings.MAX_UPLOAD_SIZE + 1)
    if not content or len(content) > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(400, "File is empty or exceeds 20MB limit")

    detected_type = detect_media_type(content[:32])
    expected_type = "IMAGE" if content_type in ALLOWED_IMAGE_TYPES else "VIDEO"
    if detected_type != expected_type:
        raise HTTPException(400, "File signature does not match declared media type")

    configure_cloudinary()
    resource_type = "image" if detected_type == "IMAGE" else "video"
    public_id = f"court_{court.id}_{uuid.uuid4().hex}"
    try:
        upload_result = await run_in_threadpool(
            cloudinary.uploader.upload,
            io.BytesIO(content),
            folder="soa_courts",
            public_id=public_id,
            resource_type=resource_type,
            overwrite=False,
        )
    except Exception as exc:
        _log_cloudinary_upload_error("court_media", exc)
        raise HTTPException(502, "Court media upload failed. Check Cloudinary configuration and try again.") from None

    secure_url = _read_cloudinary_url(upload_result, resource_type)
    if not secure_url:
        await _cleanup_cloudinary_upload(upload_result, public_id, resource_type)
        raise HTTPException(502, "Cloudinary did not return a valid secure media URL")

    if is_primary:
        db.query(CourtMedia).filter(CourtMedia.court_id == court.id).update({"is_primary": False})
    media = CourtMedia(
        court_id=court.id, media_url=secure_url, media_type=detected_type, is_primary=is_primary,
    )
    db.add(media)
    try:
        db.commit()
        db.refresh(media)
    except Exception:
        db.rollback()
        await _cleanup_cloudinary_upload(upload_result, public_id, resource_type)
        raise HTTPException(500, "Court media could not be saved. Retry the upload.") from None
    return media


def get_owned_venue(db: Session, venue_id: int, owner_id: int) -> Venue:
    venue = db.query(Venue).filter(Venue.id == venue_id).first()
    if not venue:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Venue not found",
        )
    if venue.owner_id != owner_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not own this venue",
        )
    return venue


def get_owned_court(db: Session, court_id: int, owner_id: int) -> Court:
    court = (
        db.query(Court)
        .options(
            joinedload(Court.venue),
            joinedload(Court.sport_category),
            joinedload(Court.media),
        )
        .filter(Court.id == court_id)
        .first()
    )
    if not court:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Court not found",
        )
    if court.venue.owner_id != owner_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not own the venue for this court",
        )
    return court


@router.get("/venues", response_model=List[VenueOut])
def list_owner_venues(
    user: Dict[str, Any] = Depends(require_role("OWNER")),
    db: Session = Depends(get_db),
):
    venues = (
        db.query(Venue)
        .options(
            joinedload(Venue.courts).joinedload(Court.sport_category),
            joinedload(Venue.courts).joinedload(Court.media),
        )
        .filter(Venue.owner_id == user["user_id"])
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
def create_venue(
    data: VenueCreate,
    user: Dict[str, Any] = Depends(require_role("OWNER")),
    db: Session = Depends(get_db),
):
    venue = Venue(
        owner_id=user["user_id"],
        name=data.name.strip(),
        address=data.address.strip(),
        status=data.status,
    )
    db.add(venue)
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
        courts=[],
    )


@router.put("/venues/{venue_id}", response_model=VenueOut)
def update_venue(
    venue_id: int,
    data: VenueUpdate,
    user: Dict[str, Any] = Depends(require_role("OWNER")),
    db: Session = Depends(get_db),
):
    venue = get_owned_venue(db, venue_id, user["user_id"])
    if data.name is not None:
        venue.name = data.name.strip()
    if data.address is not None:
        venue.address = data.address.strip()
    if data.status is not None:
        venue.status = data.status
    venue.updated_at = datetime.utcnow()
    db.commit()

    refreshed = (
        db.query(Venue)
        .options(
            joinedload(Venue.courts).joinedload(Court.sport_category),
            joinedload(Venue.courts).joinedload(Court.media),
        )
        .filter(Venue.id == venue_id)
        .first()
    )
    return VenueOut(
        id=refreshed.id,
        owner_id=refreshed.owner_id,
        name=refreshed.name,
        status=refreshed.status,
        address=refreshed.address,
        image_url=refreshed.image_url,
        created_at=refreshed.created_at,
        updated_at=refreshed.updated_at,
        courts=[serialize_court(c) for c in refreshed.courts],
    )


@router.post("/venues/{venue_id}/image", response_model=VenueOut)
async def upload_venue_image(
    venue_id: int,
    file: UploadFile = File(...),
    user: Dict[str, Any] = Depends(require_role("OWNER")),
    db: Session = Depends(get_db),
):
    venue = get_owned_venue(db, venue_id, user["user_id"])
    venue = await save_venue_image(venue, file, db)
    return VenueOut(
        id=venue.id, owner_id=venue.owner_id, name=venue.name, status=venue.status,
        address=venue.address, image_url=venue.image_url, created_at=venue.created_at,
        updated_at=venue.updated_at, courts=[],
    )


@router.post(
    "/venues/{venue_id}/courts",
    response_model=CourtOut,
    status_code=status.HTTP_201_CREATED,
)
def create_court(
    venue_id: int,
    data: CourtCreate,
    user: Dict[str, Any] = Depends(require_role("OWNER")),
    db: Session = Depends(get_db),
):
    get_owned_venue(db, venue_id, user["user_id"])
    sport = (
        db.query(SportCategory)
        .filter(
            SportCategory.id == data.sport_category_id,
            SportCategory.status == "ACTIVE",
        )
        .first()
    )
    if not sport:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or inactive sport category",
        )

    court = Court(
        venue_id=venue_id,
        sport_category_id=data.sport_category_id,
        name=data.name.strip(),
        price_per_hour=data.price_per_hour,
        status=data.status,
    )
    db.add(court)
    db.commit()

    created = (
        db.query(Court)
        .options(joinedload(Court.sport_category), joinedload(Court.media))
        .filter(Court.id == court.id)
        .first()
    )
    return serialize_court(created)


@router.put("/courts/{court_id}", response_model=CourtOut)
def update_court(
    court_id: int,
    data: CourtUpdate,
    user: Dict[str, Any] = Depends(require_role("OWNER")),
    db: Session = Depends(get_db),
):
    court = get_owned_court(db, court_id, user["user_id"])
    if data.sport_category_id is not None:
        sport = (
            db.query(SportCategory)
            .filter(SportCategory.id == data.sport_category_id)
            .first()
        )
        if not sport:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Sport category not found",
            )
        court.sport_category_id = data.sport_category_id
    if data.name is not None:
        court.name = data.name.strip()
    if data.price_per_hour is not None:
        court.price_per_hour = data.price_per_hour
    if data.status is not None:
        court.status = data.status

    db.commit()
    refreshed = (
        db.query(Court)
        .options(joinedload(Court.sport_category), joinedload(Court.media))
        .filter(Court.id == court_id)
        .first()
    )
    return serialize_court(refreshed)


@router.post(
    "/courts/{court_id}/media",
    response_model=MediaOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_court_media(
    court_id: int,
    file: UploadFile = File(...),
    is_primary: bool = Form(default=False),
    user: Dict[str, Any] = Depends(require_role("OWNER")),
    db: Session = Depends(get_db),
):
    court = get_owned_court(db, court_id, user["user_id"])
    return await save_court_media(court, file, is_primary, db)


@router.post(
    "/courts/{court_id}/slots",
    response_model=List[SlotOut],
    status_code=status.HTTP_201_CREATED,
)
def generate_court_slots(
    court_id: int,
    data: SlotBatchCreate,
    user: Dict[str, Any] = Depends(require_role("OWNER")),
    db: Session = Depends(get_db),
):
    get_owned_court(db, court_id, user["user_id"])
    # Serialize Owner schedule writes for this Court while validating overlaps.
    db.query(Court).filter(Court.id == court_id).with_for_update().first()

    if data.slot_date < datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot generate slots for a past date",
        )

    sorted_inputs = sorted(data.slots, key=lambda s: s.start_time)
    for idx, item in enumerate(sorted_inputs):
        if item.start_time >= item.end_time:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Slot start_time must be strictly earlier than end_time",
            )
        if idx > 0 and item.start_time < sorted_inputs[idx - 1].end_time:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Requested time slots overlap with each other",
            )

    existing_slots = (
        db.query(TimeSlot)
        .filter(TimeSlot.court_id == court_id, TimeSlot.slot_date == data.slot_date)
        .all()
    )

    for item in sorted_inputs:
        for existing in existing_slots:
            if item.start_time < existing.end_time and item.end_time > existing.start_time:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Time slot {item.start_time}-{item.end_time} overlaps with existing slot {existing.start_time}-{existing.end_time}",
                )

    created_slots: List[TimeSlot] = []
    for item in sorted_inputs:
        slot = TimeSlot(
            court_id=court_id,
            slot_date=data.slot_date,
            start_time=item.start_time,
            end_time=item.end_time,
            status="AVAILABLE",
            version=1,
        )
        db.add(slot)
        created_slots.append(slot)

    db.commit()
    for slot in created_slots:
        db.refresh(slot)

    return created_slots


@router.put("/slots/{slot_id}", response_model=SlotOut)
def update_available_slot(
    slot_id: int,
    data: SlotUpdate,
    user: Dict[str, Any] = Depends(require_role("OWNER")),
    db: Session = Depends(get_db),
):
    slot = db.query(TimeSlot).filter(TimeSlot.id == slot_id).with_for_update().first()
    if slot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Time slot not found")
    court = get_owned_court(db, slot.court_id, user["user_id"])
    db.query(Court).filter(Court.id == court.id).with_for_update().first()
    if slot.status != "AVAILABLE" or db.query(HoldSessionSlot).filter(
        HoldSessionSlot.active_slot_id == slot.id
    ).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only unheld AVAILABLE time slots can be edited",
        )
    now_vn = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh"))
    if data.slot_date < now_vn.date() or (
        data.slot_date == now_vn.date() and data.start_time <= now_vn.time().replace(tzinfo=None)
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot schedule a time slot in the past")
    if data.start_time >= data.end_time:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Slot start_time must be earlier than end_time")
    overlap = db.query(TimeSlot.id).filter(
        TimeSlot.court_id == slot.court_id,
        TimeSlot.slot_date == data.slot_date,
        TimeSlot.id != slot.id,
        TimeSlot.start_time < data.end_time,
        TimeSlot.end_time > data.start_time,
    ).first()
    if overlap:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Updated time slot overlaps an existing slot")
    slot.slot_date = data.slot_date
    slot.start_time = data.start_time
    slot.end_time = data.end_time
    slot.version += 1
    db.commit()
    db.refresh(slot)
    return slot


@router.patch("/slots/{slot_id}/status", response_model=SlotOut)
def update_slot_status(
    slot_id: int,
    data: SlotStatusUpdate,
    user: Dict[str, Any] = Depends(require_role("OWNER")),
    db: Session = Depends(get_db),
):
    slot = db.query(TimeSlot).filter(TimeSlot.id == slot_id).with_for_update().first()
    if slot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Time slot not found")
    court = get_owned_court(db, slot.court_id, user["user_id"])
    db.query(Court).filter(Court.id == court.id).with_for_update().first()

    active_membership = db.query(HoldSessionSlot).filter(
        HoldSessionSlot.active_slot_id == slot.id
    ).first()
    if active_membership or slot.status not in {"AVAILABLE", "INACTIVE"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only unheld AVAILABLE or INACTIVE time slots can change status",
        )

    if data.status == slot.status:
        return slot

    if data.status == "INACTIVE" and slot.status != "AVAILABLE":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only AVAILABLE time slots can be deactivated")
    if data.status == "AVAILABLE" and slot.status != "INACTIVE":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only INACTIVE time slots can be reactivated")

    if data.status == "AVAILABLE":
        now_vn = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh"))
        if slot.slot_date < now_vn.date() or (
            slot.slot_date == now_vn.date() and slot.start_time <= now_vn.time().replace(tzinfo=None)
        ):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot reactivate a time slot in the past")
        overlap = db.query(TimeSlot.id).filter(
            TimeSlot.court_id == slot.court_id,
            TimeSlot.slot_date == slot.slot_date,
            TimeSlot.id != slot.id,
            TimeSlot.start_time < slot.end_time,
            TimeSlot.end_time > slot.start_time,
        ).first()
        if overlap:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An overlapping time slot already exists")

    slot.status = data.status
    slot.version += 1
    db.commit()
    db.refresh(slot)
    return slot


@router.get("/reviews", response_model=List[ReviewManagementOut])
def list_owner_reviews(
    user: Dict[str, Any] = Depends(require_role("OWNER")),
    db: Session = Depends(get_db),
):
    reviews = (
        db.query(CourtReview)
        .join(Court, Court.id == CourtReview.court_id)
        .join(Venue, Venue.id == Court.venue_id)
        .options(joinedload(CourtReview.court).joinedload(Court.venue))
        .filter(Venue.owner_id == user["user_id"])
        .order_by(CourtReview.created_at.desc(), CourtReview.id.desc())
        .all()
    )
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


@router.post("/reviews/{review_id}/reply", response_model=ReviewOut)
def reply_to_review(
    review_id: int,
    data: ReviewReplyIn,
    user: Dict[str, Any] = Depends(require_role("OWNER")),
    db: Session = Depends(get_db),
):
    review = (
        db.query(CourtReview)
        .options(joinedload(CourtReview.court).joinedload(Court.venue))
        .filter(CourtReview.id == review_id)
        .first()
    )
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found",
        )

    if review.court.venue.owner_id != user["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only reply to reviews on venues you own",
        )

    review.owner_reply = data.owner_reply.strip()
    review.replied_at = datetime.utcnow()
    review.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(review)
    return review


@router.post("/reviews/{review_id}/report", response_model=ReviewOut)
def report_review(
    review_id: int,
    data: ReviewReportIn,
    user: Dict[str, Any] = Depends(require_role("OWNER")),
    db: Session = Depends(get_db),
):
    review = (
        db.query(CourtReview)
        .options(joinedload(CourtReview.court).joinedload(Court.venue))
        .filter(CourtReview.id == review_id)
        .first()
    )
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found",
        )

    if review.court.venue.owner_id != user["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only report reviews on venues you own",
        )

    review.status = "REPORTED"
    review.report_reason = data.report_reason.strip()
    review.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(review)
    return review
