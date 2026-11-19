from datetime import datetime
from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Time,
)
from sqlalchemy.orm import relationship
from app.database import Base


class SportCategory(Base):
    __tablename__ = "sports_categories"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    name = Column(String(50), unique=True, nullable=False)
    status = Column(String(20), nullable=False, default="ACTIVE")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    courts = relationship("Court", back_populates="sport_category")


class Venue(Base):
    __tablename__ = "venues"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    owner_id = Column(BigInteger, nullable=False, index=True)
    name = Column(String(100), nullable=False)
    status = Column(String(20), nullable=False, default="ACTIVE")
    address = Column(String(255), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    courts = relationship("Court", back_populates="venue", cascade="all, delete-orphan")


class Court(Base):
    __tablename__ = "courts"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    venue_id = Column(BigInteger, ForeignKey("venues.id"), nullable=False, index=True)
    sport_category_id = Column(
        BigInteger, ForeignKey("sports_categories.id"), nullable=False, index=True
    )
    name = Column(String(50), nullable=False)
    price_per_hour = Column(Numeric(12, 2), nullable=False)
    status = Column(String(20), nullable=False, default="ACTIVE")

    venue = relationship("Venue", back_populates="courts")
    sport_category = relationship("SportCategory", back_populates="courts")
    media = relationship(
        "CourtMedia", back_populates="court", cascade="all, delete-orphan"
    )
    time_slots = relationship(
        "TimeSlot", back_populates="court", cascade="all, delete-orphan"
    )
    reviews = relationship(
        "CourtReview", back_populates="court", cascade="all, delete-orphan"
    )


class CourtMedia(Base):
    __tablename__ = "court_media"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    court_id = Column(BigInteger, ForeignKey("courts.id"), nullable=False, index=True)
    media_url = Column(String(255), nullable=False)
    media_type = Column(String(20), nullable=False)
    is_primary = Column(Boolean, nullable=False, default=False)
    uploaded_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    court = relationship("Court", back_populates="media")


class TimeSlot(Base):
    __tablename__ = "time_slots"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    court_id = Column(BigInteger, ForeignKey("courts.id"), nullable=False, index=True)
    slot_date = Column(Date, nullable=False, index=True)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    status = Column(String(20), nullable=False, default="AVAILABLE")
    hold_expires_at = Column(DateTime, nullable=True)
    version = Column(Integer, nullable=False, default=1)

    court = relationship("Court", back_populates="time_slots")


class CourtReview(Base):
    __tablename__ = "court_reviews"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    court_id = Column(BigInteger, ForeignKey("courts.id"), nullable=False, index=True)
    customer_id = Column(BigInteger, nullable=False, index=True)
    customer_name = Column(String(100), nullable=False)
    rating = Column(Integer, nullable=False)
    comment = Column(String(500), nullable=False)
    owner_reply = Column(String(500), nullable=True)
    replied_at = Column(DateTime, nullable=True)
    status = Column(String(20), nullable=False, default="VISIBLE")
    report_reason = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    court = relationship("Court", back_populates="reviews")