from decimal import Decimal

import httpx
from fastapi import HTTPException

from app.config import get_settings


class BookingGateway:
    """HTTP adapter based on the proposed TV3 internal contract; requires team confirmation."""

    def payment_context(self, booking_id: int) -> dict:
        settings = get_settings()
        if not settings.booking_service_url or not settings.internal_service_token:
            raise HTTPException(503, "Booking Service integration is not configured")
        try:
            response = httpx.get(
                f"{settings.booking_service_url.rstrip('/')}/internal/bookings/{booking_id}/payment-context",
                headers={"X-Internal-Token": settings.internal_service_token}, timeout=5,
            )
            response.raise_for_status()
            context = response.json()
            context["total_amount"] = Decimal(str(context["total_amount"]))
            return context
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in {404, 409}:
                raise HTTPException(exc.response.status_code, "Booking is unavailable for payment") from exc
            raise HTTPException(503, "Booking Service is unavailable") from exc
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
            raise HTTPException(503, "Booking Service payment context is unavailable") from exc
