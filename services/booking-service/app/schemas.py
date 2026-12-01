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


class BookingSlotSelection(BaseModel):
    slot_ids: list[int] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def validate_selection(self):
        if any(type(slot_id) is not int or slot_id < 1 for slot_id in self.slot_ids):
            raise ValueError("Slot IDs must be positive integers")
        if len(self.slot_ids) != len(set(self.slot_ids)):
            raise ValueError("Duplicate slot IDs are not allowed")
        return self


class BookingSlotReplace(BaseModel):
    new_slot_id: int = Field(gt=0)


class WalkInBookingCreate(BaseModel):
    slot_ids: list[int] = Field(min_length=1, max_length=20)
    guest_name: str = Field(min_length=1, max_length=120)
    guest_phone: str = Field(min_length=7, max_length=32)
    guest_email: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def validate_walk_in(self):
        self.guest_name = self.guest_name.strip()
        self.guest_phone = self.guest_phone.strip()
        if not self.guest_name or not self.guest_phone:
            raise ValueError("Guest name and phone are required")
        if len(self.slot_ids) != len(set(self.slot_ids)):
            raise ValueError("Duplicate slot IDs are not allowed")
        if self.guest_email is not None:
            self.guest_email = self.guest_email.strip() or None
        return self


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
    customer_id: int | None = None
    guest_name: str | None = None
    guest_phone: str | None = None
    guest_email: str | None = None
    customer_name: str | None = None
    customer_phone: str | None = None
    venue_id: int
    court_id: int
    court_name: str | None = None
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
    hold_owner_id: int | None = None
    slots: list[BookingSlotRead] = Field(default_factory=list)


class PaymentContext(BaseModel):
    booking_id: int
    customer_id: int | None
    total_amount: Decimal
    status: str
    hold_expires_at: datetime


class WalkInPaymentContext(BaseModel):
    booking_id: int
    owner_id: int
    total_amount: Decimal
    status: str
    hold_expires_at: datetime


class WalkInPaymentCreate(BaseModel):
    method: str = Field(pattern="^(CASH|BANK_TRANSFER)$")


class WalkInPaymentResult(BaseModel):
    booking: BookingRead
    payment: dict
    notification_status: str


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


class OwnerOverdueBookingRead(BaseModel):
    notification_id: int
    overdue_since: datetime
    overdue_minutes: int
    payment_status: str
    check_in_status: str
    booking: BookingRead


class OwnerBookingIssueCreate(BaseModel):
    issue_type: str = Field(pattern="^(NO_SHOW|LEFT_EARLY|EQUIPMENT|DISPUTE|OTHER)$")
    description: str = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def trim_description(self):
        self.description = self.description.strip()
        if not self.description:
            raise ValueError("Issue description is required")
        return self


class OwnerBookingIssueRead(BaseModel):
    id: int
    booking_id: int
    issue_type: str
    status: str = "RECORDED"
    created_at: datetime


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
