from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    booking_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    customer_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    customer_email: Mapped[str | None] = mapped_column(String(255))
    guest_name: Mapped[str | None] = mapped_column(String(120))
    guest_phone: Mapped[str | None] = mapped_column(String(32))
    guest_email: Mapped[str | None] = mapped_column(String(255))
    venue_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    court_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    court_name: Mapped[str | None] = mapped_column(String(150))
    slot_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    hold_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    hold_session_id: Mapped[str | None] = mapped_column(String(36), unique=True)
    hold_owner_id: Mapped[int | None] = mapped_column(BigInteger)
    hold_session_status: Mapped[str | None] = mapped_column(String(20))
    payment_handoff_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    payment_failed_at: Mapped[datetime | None] = mapped_column(DateTime)
    create_idempotency_key: Mapped[str | None] = mapped_column(String(52), unique=True)
    start_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    hold_expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime)
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    qr_token: Mapped["BookingQRToken | None"] = relationship(back_populates="booking", uselist=False)
    email_logs: Mapped[list["EmailLog"]] = relationship(back_populates="booking")
    checkin_logs: Mapped[list["CheckinLog"]] = relationship(back_populates="booking")
    slots: Mapped[list["BookingSlot"]] = relationship(
        back_populates="booking", cascade="all, delete-orphan", order_by="BookingSlot.start_time"
    )


class BookingSlot(Base):
    __tablename__ = "booking_slots"
    __table_args__ = (UniqueConstraint("booking_id", "slot_id", name="uq_booking_slot"),)

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), nullable=False, index=True)
    slot_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    venue_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    court_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    slot_date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    price_per_hour: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)

    booking: Mapped[Booking] = relationship(back_populates="slots")


class CheckoutTabPresence(Base):
    __tablename__ = "checkout_tab_presence"
    __table_args__ = (UniqueConstraint("booking_id", "tab_id", name="uq_checkout_tab_booking_tab"),)

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), nullable=False, index=True)
    tab_id: Mapped[str] = mapped_column(String(80), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    left_at: Mapped[datetime | None] = mapped_column(DateTime)


class BookingQRToken(Base):
    __tablename__ = "booking_qr_tokens"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), unique=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    used_at: Mapped[datetime | None] = mapped_column(DateTime)

    booking: Mapped[Booking] = relationship(back_populates="qr_token")


class CheckinLog(Base):
    __tablename__ = "checkin_logs"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    booking_id: Mapped[int | None] = mapped_column(ForeignKey("bookings.id"))
    owner_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(100))
    checked_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    booking: Mapped[Booking | None] = relationship(back_populates="checkin_logs")


class EmailLog(Base):
    __tablename__ = "email_logs"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), nullable=False)
    recipient_email: Mapped[str] = mapped_column(String(255), nullable=False)
    email_type: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    error_message: Mapped[str | None] = mapped_column(String(255))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    booking: Mapped[Booking] = relationship(back_populates="email_logs")


class OwnerBookingNotification(Base):
    __tablename__ = "owner_booking_notifications"
    __table_args__ = (
        UniqueConstraint("booking_id", "notification_type", name="uq_owner_booking_notification"),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), nullable=False, index=True)
    owner_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    notification_type: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())


class OwnerBookingIssue(Base):
    __tablename__ = "owner_booking_issues"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), nullable=False, index=True)
    owner_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    issue_type: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
