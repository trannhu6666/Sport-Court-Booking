from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    payment_code: str
    booking_id: int
    customer_id: int
    amount: Decimal
    method: str
    status: str
    paid_at: datetime | None = None


class PaymentAttemptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    attempt_no: int
    idempotency_key: str
    result: str
    failure_reason: str | None = None
    attempted_at: datetime
