from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr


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


class EmailLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    recipient_email: EmailStr
    email_type: str
    status: str
    error_message: str | None = None
    sent_at: datetime | None = None
