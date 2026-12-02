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
            if not isinstance(context, dict) or not isinstance(context.get("status"), str):
                raise ValueError("invalid Booking payment context")
            context["total_amount"] = Decimal(str(context["total_amount"]))
            if context["total_amount"] < 0:
                raise ValueError("invalid Booking payment amount")
            return context
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in {404, 409}:
                raise HTTPException(exc.response.status_code, "Booking is unavailable for payment") from exc
            raise HTTPException(503, "Booking Service is unavailable") from exc
        except httpx.HTTPError as exc:
            raise HTTPException(503, "Booking Service is unavailable") from exc
        except (ValueError, KeyError, TypeError, ArithmeticError):
            raise HTTPException(502, "Booking Service returned an invalid payment context") from None

    def walk_in_payment_context(self, booking_id: int, owner_id: int) -> dict:
        settings = get_settings()
        if not settings.booking_service_url or not settings.internal_service_token:
            raise HTTPException(503, "Booking Service integration is not configured")
        try:
            response = httpx.get(
                f"{settings.booking_service_url.rstrip('/')}/internal/bookings/{booking_id}/walk-in-payment-context",
                params={"owner_id": owner_id},
                headers={"X-Internal-Token": settings.internal_service_token}, timeout=5,
            )
            response.raise_for_status()
            context = response.json()
            if (not isinstance(context, dict) or int(context.get("booking_id", -1)) != booking_id
                    or int(context.get("owner_id", -1)) != owner_id):
                raise ValueError("invalid Booking Service context")
            context["total_amount"] = Decimal(str(context["total_amount"]))
            return context
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in {403, 404, 409}:
                raise HTTPException(exc.response.status_code, "Walk-in booking is unavailable for payment") from exc
            raise HTTPException(503, "Booking Service is unavailable") from exc
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
            raise HTTPException(503, "Booking Service payment context is unavailable") from exc

    def owner_booking_ids(self, owner_id: int, venue_id: int) -> list[int]:
        settings = get_settings()
        if not settings.booking_service_url or not settings.internal_service_token:
            raise HTTPException(503, "Booking Service integration is not configured")
        try:
            response = httpx.get(
                f"{settings.booking_service_url.rstrip('/')}/internal/owner/payment-booking-ids",
                params={"owner_id": owner_id, "venue_id": venue_id},
                headers={"X-Internal-Token": settings.internal_service_token}, timeout=5,
            )
            response.raise_for_status()
            result = response.json()
            ids = result["booking_ids"] if isinstance(result, dict) else None
            if not isinstance(ids, list) or any(type(value) is not int or value <= 0 for value in ids):
                raise ValueError("invalid booking ID response")
            return ids
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in {403, 404, 422}:
                raise HTTPException(exc.response.status_code, "Owner does not manage this venue") from exc
            raise HTTPException(503, "Booking Service is unavailable") from exc
        except httpx.HTTPError as exc:
            raise HTTPException(503, "Booking Service is unavailable") from exc
        except (ValueError, KeyError, TypeError):
            raise HTTPException(502, "Booking Service returned invalid payment scope") from None

    def owner_booking_access(self, booking_id: int, owner_id: int) -> dict:
        settings = get_settings()
        if not settings.booking_service_url or not settings.internal_service_token:
            raise HTTPException(503, "Booking Service integration is not configured")
        try:
            response = httpx.get(
                f"{settings.booking_service_url.rstrip('/')}/internal/owner/bookings/{booking_id}/payment-access",
                params={"owner_id": owner_id},
                headers={"X-Internal-Token": settings.internal_service_token}, timeout=5,
            )
            response.raise_for_status()
            result = response.json()
            if (not isinstance(result, dict) or type(result.get("booking_id")) is not int
                    or result["booking_id"] != booking_id):
                raise ValueError("invalid booking access response")
            return result
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in {403, 404}:
                raise HTTPException(exc.response.status_code, "Booking is outside this Owner's access") from exc
            raise HTTPException(503, "Booking Service is unavailable") from exc
        except httpx.HTTPError as exc:
            raise HTTPException(503, "Booking Service is unavailable") from exc
        except (ValueError, TypeError):
            raise HTTPException(502, "Booking Service returned invalid booking access") from None

    def set_payment_handoff(self, booking_id: int, active: bool) -> None:
        settings = get_settings()
        if not settings.booking_service_url or not settings.internal_service_token:
            raise HTTPException(503, "Booking Service integration is not configured")
        try:
            response = httpx.post(
                f"{settings.booking_service_url.rstrip('/')}/internal/bookings/{booking_id}/payment-handoff",
                params={"active": "true" if active else "false"},
                headers={"X-Internal-Token": settings.internal_service_token},
                timeout=5,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 409:
                raise HTTPException(409, "Booking is no longer eligible for payment") from exc
            raise HTTPException(503, "Booking Service is unavailable") from exc
        except httpx.HTTPError as exc:
            raise HTTPException(503, "Booking Service is unavailable") from exc
