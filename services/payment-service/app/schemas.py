from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PaymentCreate(BaseModel):
    booking_id: int = Field(gt=0)
    method: Literal["MOCK", "VNPAY"] = "MOCK"


class WalkInPaymentCreate(BaseModel):
    booking_id: int = Field(gt=0)
    owner_id: int = Field(gt=0)
    method: Literal["CASH", "BANK_TRANSFER"]


class PaymentSimulate(BaseModel):
    result: Literal["SUCCESS", "FAILED"]
    failure_reason: str | None = Field(default=None, max_length=255)


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    payment_code: str
    booking_id: int
    customer_id: int | None = None
    owner_id: int | None = None
    amount: Decimal
    method: str
    status: str
    paid_at: datetime | None = None


class PaymentAttemptSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    attempt_no: int
    result: str
    attempted_at: datetime


class PaymentByBookingRead(PaymentRead):
    attempts: list[PaymentAttemptSummary]


class PaymentResult(BaseModel):
    payment: PaymentRead
    attempt_no: int | None = None
    notification_status: str | None = None


class WalkInPaymentResult(BaseModel):
    payment: PaymentRead
    notification_status: Literal["PENDING", "SENT"]


class VnpayUrlResult(BaseModel):
    payment_id: int
    attempt_no: int
    txn_ref: str
    payment_url: str
    status: str
