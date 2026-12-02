from datetime import date, datetime, time
from decimal import Decimal
from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class SportCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    status: Literal["ACTIVE", "INACTIVE"] = "ACTIVE"


class SportUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=50)
    status: Optional[Literal["ACTIVE", "INACTIVE"]] = None


class SportOut(BaseModel):
    id: int
    name: str
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class MediaOut(BaseModel):
    id: int
    court_id: int
    media_url: str
    media_type: str
    is_primary: bool
    uploaded_at: datetime

    class Config:
        from_attributes = True


class CourtCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    sport_category_id: int
    price_per_hour: Decimal = Field(..., gt=0)
    status: Literal["ACTIVE", "MAINTENANCE"] = "ACTIVE"


class CourtUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=50)
    sport_category_id: Optional[int] = None
    price_per_hour: Optional[Decimal] = Field(None, gt=0)
    status: Optional[Literal["ACTIVE", "MAINTENANCE"]] = None


class CourtOut(BaseModel):
    id: int
    venue_id: int
    sport_category_id: int
    sport_name: Optional[str] = None
    name: str
    price_per_hour: Decimal
    status: str
    media: List[MediaOut] = []

    class Config:
        from_attributes = True


class VenueCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    address: str = Field(..., min_length=1, max_length=255)
    status: Literal["ACTIVE", "INACTIVE"] = "ACTIVE"


class VenueUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    address: Optional[str] = Field(None, min_length=1, max_length=255)
    status: Optional[Literal["ACTIVE", "INACTIVE"]] = None


class AdminVenueCreate(VenueCreate):
    owner_id: int = Field(..., gt=0)


class AdminCourtCreate(CourtCreate):
    venue_id: int = Field(..., gt=0)


class VenueOut(BaseModel):
    id: int
    owner_id: int
    name: str
    status: str
    address: str
    image_url: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    courts: List[CourtOut] = []

    class Config:
        from_attributes = True


class SlotIntervalIn(BaseModel):
    start_time: time
    end_time: time


class SlotBatchCreate(BaseModel):
    slot_date: date
    slots: List[SlotIntervalIn] = Field(..., min_length=1)


class SlotUpdate(BaseModel):
    slot_date: date
    start_time: time
    end_time: time


class SlotStatusUpdate(BaseModel):
    status: Literal["AVAILABLE", "INACTIVE"]


class SlotOut(BaseModel):
    id: int
    court_id: int
    slot_date: date
    start_time: time
    end_time: time
    status: str
    hold_expires_at: Optional[datetime] = None
    version: int

    class Config:
        from_attributes = True


class ReviewCreate(BaseModel):
    booking_id: int = Field(..., gt=0)
    rating: int = Field(..., ge=1, le=5)
    comment: str = Field(..., min_length=1, max_length=500)


class ReviewUpdate(BaseModel):
    rating: Optional[int] = Field(None, ge=1, le=5)
    comment: Optional[str] = Field(None, min_length=1, max_length=500)


class ReviewReplyIn(BaseModel):
    owner_reply: str = Field(..., min_length=1, max_length=500)


class ReviewReportIn(BaseModel):
    report_reason: str = Field(..., min_length=1, max_length=255)


class ReviewModerateIn(BaseModel):
    status: Literal["VISIBLE", "HIDDEN"]


class ReviewOut(BaseModel):
    id: int
    court_id: int
    customer_id: int
    customer_name: str
    rating: int
    comment: str
    owner_reply: Optional[str] = None
    replied_at: Optional[datetime] = None
    status: str
    report_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class CourtReviewsResponse(BaseModel):
    court_id: int
    average_rating: float
    total_reviews: int
    reviews: List[ReviewOut]
    has_more: bool = False


class ReviewManagementOut(BaseModel):
    id: int
    court_id: int
    court_name: str
    venue_id: int
    venue_name: str
    venue_address: str
    customer_id: int
    customer_name: str
    rating: int
    comment: str
    owner_reply: Optional[str] = None
    replied_at: Optional[datetime] = None
    status: str
    report_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class StatusPatchIn(BaseModel):
    status: str


class SlotHoldRequest(BaseModel):
    hold_minutes: int = Field(default=10, ge=10, le=10)


class SlotInternalResponse(BaseModel):
    slot_id: int
    court_id: int
    court_name: str
    venue_id: int
    venue_name: str
    owner_id: int
    slot_date: date
    start_time: time
    end_time: time
    price_per_hour: Decimal
    total_amount: Decimal
    status: str
    hold_expires_at: Optional[datetime] = None
    version: int


class HoldSessionCreate(BaseModel):
    customer_id: int = Field(gt=0)
    slot_ids: List[int] = Field(min_length=1)
    enforce_customer_limits: bool = True


class HoldSessionOwner(BaseModel):
    customer_id: int = Field(gt=0)


class HoldSessionConfirm(HoldSessionOwner):
    expected_slot_ids: List[int] = Field(min_length=1)


class HoldSessionSlotRead(BaseModel):
    slot_id: int
    court_id: int
    venue_id: int
    slot_date: date
    start_time: time
    end_time: time
    price_per_hour: Decimal
    total_amount: Decimal
    status: str


class HoldSessionRead(BaseModel):
    hold_session_id: str
    customer_id: int
    status: str
    created_at: datetime
    expires_at: datetime
    version: int
    slots: List[HoldSessionSlotRead]


class VenueOwnershipResponse(BaseModel):
    venue_id: int
    owner_id: int
    is_owner: bool


class VenueOwnerResponse(BaseModel):
    venue_id: int
    owner_id: int
