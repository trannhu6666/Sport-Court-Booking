from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class BookingCreate(BaseModel):
    slot_id: int = Field(gt=0)


class BookingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    booking_code: str
    customer_id: int
    venue_id: int
    court_id: int
    slot_id: int
    hold_id: str
    start_time: datetime
    end_time: datetime
    total_amount: Decimal
    status: str
    hold_expires_at: datetime
    paid_at: datetime | None = None
    confirmed_at: datetime | None = None
    cancelled_at: datetime | None = None


class PaymentContext(BaseModel):
    booking_id: int
    customer_id: int
    total_amount: Decimal
    status: str
    hold_expires_at: datetime


class PaymentResult(BaseModel):
    payment_id: int = Field(gt=0)
    status: str
    paid_at: datetime | None = None


class BookingCancelResult(BaseModel):
    booking: BookingRead
    refund_issued: bool = False


class BookingQRResult(BaseModel):
    booking_id: int
    qr_payload: str
    issued_at: datetime


class CheckinRequest(BaseModel):
    venue_id: int = Field(gt=0)
    qr_token: str = Field(min_length=32, max_length=200)


class CheckinResult(BaseModel):
    booking_id: int
    status: str
    checked_in_at: datetime


class CheckinAuditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    booking_id: int | None
    venue_id: int | None
    result: str
    reason: str | None
    checked_at: datetime


class OwnerRevenueRead(BaseModel):
    venue_id: int
    date_from: datetime | None
    date_to: datetime | None
    currency: str = "VND"
    successful_booking_count: int
    total_revenue: Decimal
