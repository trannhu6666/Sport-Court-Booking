from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class BookingCreate(BaseModel):
    slot_id: int | None = Field(default=None, gt=0)
    slot_ids: list[int] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_slot_selection(self):
        if (self.slot_id is None) == (self.slot_ids is None):
            raise ValueError("Provide either slot_id or slot_ids")
        selected = self.slot_ids if self.slot_ids is not None else [self.slot_id]
        if len(selected) != len(set(selected)):
            raise ValueError("Duplicate slot IDs are not allowed")
        return self

    @property
    def selected_slot_ids(self) -> list[int]:
        return self.slot_ids if self.slot_ids is not None else [int(self.slot_id)]


class BookingSlotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slot_id: int
    venue_id: int
    court_id: int
    slot_date: date
    start_time: datetime
    end_time: datetime
    price_per_hour: Decimal
    total_amount: Decimal
    status: str


class BookingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    booking_code: str
    customer_id: int
    venue_id: int
    court_id: int
    slot_id: int
    start_time: datetime
    end_time: datetime
    total_amount: Decimal
    status: str
    hold_expires_at: datetime
    created_at: datetime | None = None
    paid_at: datetime | None = None
    confirmed_at: datetime | None = None
    cancelled_at: datetime | None = None
    completed_at: datetime | None = None
    hold_session_id: str | None = None
    hold_session_status: str | None = None
    slots: list[BookingSlotRead] = Field(default_factory=list)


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
