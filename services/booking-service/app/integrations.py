from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

import httpx
from fastapi import HTTPException

from app.config import get_settings


class CourtGateway:
    """Adapter for the TV2 internal slot API."""

    court_timezone = timezone(timedelta(hours=7))

    @classmethod
    def _court_local_datetime(cls, value: datetime) -> datetime:
        """Convert Court's UTC+7 wall-clock values to Booking's naive UTC."""
        localized = value.replace(tzinfo=cls.court_timezone) if value.tzinfo is None else value
        return localized.astimezone(timezone.utc).replace(tzinfo=None)

    def _request(self, method: str, slot_id: int, action: str, **kwargs) -> dict:
        settings = get_settings()
        base_url = settings.court_service_url.rstrip("/")
        if not base_url or not settings.internal_service_token:
            raise HTTPException(503, "Court Service integration is not configured")
        try:
            response = httpx.request(
                method,
                f"{base_url}/internal/api/v1/slots/{slot_id}/{action}",
                headers={"X-Internal-Token": settings.internal_service_token},
                timeout=5,
                **kwargs,
            )
        except httpx.HTTPError as exc:
            raise HTTPException(503, "Court Service is unavailable") from exc
        if response.status_code == 404:
            raise HTTPException(404, "Court slot not found")
        if response.status_code == 409:
            raise HTTPException(409, "Court slot is unavailable")
        # TV2 returns 403 when its internal-token dependency rejects a call.
        if response.status_code in {401, 403} or response.status_code >= 500:
            raise HTTPException(503, "Court Service is unavailable")
        if response.status_code >= 400:
            raise HTTPException(502, "Court Service rejected the integration request")
        try:
            result = response.json()
        except (ValueError, TypeError):
            raise HTTPException(502, "Court Service returned an invalid slot response") from None
        if not isinstance(result, dict):
            raise HTTPException(502, "Court Service returned an invalid slot response")
        return result

    @staticmethod
    def _validate_slot_response(result: dict, slot_id: int, expected_status: str) -> dict:
        try:
            required = (
                "slot_id", "court_id", "court_name", "venue_id", "venue_name", "owner_id",
                "slot_date", "start_time", "end_time", "price_per_hour", "total_amount",
                "status", "hold_expires_at", "version",
            )
            if any(key not in result for key in required):
                raise ValueError("missing slot fields")
            if int(result["slot_id"]) != slot_id or result["status"] != expected_status:
                raise ValueError("unexpected slot id or status")
            expiry_value = result["hold_expires_at"]
            expiry = datetime.fromisoformat(str(expiry_value)) if expiry_value is not None else None
            if expiry is not None:
                expiry = CourtGateway._court_local_datetime(expiry)
            slot_date = date.fromisoformat(str(result["slot_date"]))
            start_time = time.fromisoformat(str(result["start_time"]))
            end_time = time.fromisoformat(str(result["end_time"]))
            amount = Decimal(str(result["total_amount"]))
            if amount < 0:
                raise ValueError("invalid total amount")
            return {
                **result,
                "slot_id": slot_id,
                "slot_date": slot_date,
                "start_time": CourtGateway._court_local_datetime(datetime.combine(slot_date, start_time)),
                "end_time": CourtGateway._court_local_datetime(datetime.combine(slot_date, end_time)),
                "hold_expires_at": expiry,
                "total_amount": amount,
            }
        except (KeyError, ValueError, TypeError):
            raise HTTPException(502, "Court slot response does not match the TV2 contract") from None

    def hold(self, slot_id: int) -> dict:
        result = self._request(
            "POST", slot_id, "hold", json={"hold_minutes": 10}
        )
        result = self._validate_slot_response(result, slot_id, "HOLD")
        if result["hold_expires_at"] is None:
            raise HTTPException(502, "Court hold response is missing its expiry")
        return result

    def confirm(self, slot_id: int) -> bool:
        result = self._request("POST", slot_id, "confirm")
        self._validate_slot_response(result, slot_id, "CONFIRMED")
        return True

    def release(self, slot_id: int) -> None:
        result = self._request("POST", slot_id, "release")
        self._validate_slot_response(result, slot_id, "AVAILABLE")


class VenueOwnershipGateway:
    """Verify venue ownership through Court Service's internal API."""

    def owns(self, owner_id: int, venue_id: int) -> bool:
        settings = get_settings()
        base_url = settings.court_service_url.rstrip("/")
        if not base_url or not settings.internal_service_token:
            raise HTTPException(503, "Court ownership verification is not configured")

        try:
            response = httpx.get(
                f"{base_url}/internal/api/v1/venues/{venue_id}/ownership",
                params={"owner_id": owner_id},
                headers={"X-Internal-Token": settings.internal_service_token},
                timeout=5,
            )
        except httpx.HTTPError as exc:
            raise HTTPException(503, "Court Service is unavailable") from exc

        if response.status_code == 404:
            raise HTTPException(404, "Venue not found")
        # Court uses 403 for an invalid/missing internal token. This is an
        # integration failure, not a user ownership denial.
        if response.status_code in {401, 403} or response.status_code >= 500:
            raise HTTPException(503, "Court ownership verification is unavailable")
        if response.status_code >= 400:
            raise HTTPException(502, "Court ownership verification returned an unexpected error")

        try:
            result = response.json()
            if (
                not isinstance(result, dict)
                or type(result.get("venue_id")) is not int
                or type(result.get("owner_id")) is not int
                or type(result.get("is_owner")) is not bool
                or result["venue_id"] != venue_id
                or result["owner_id"] != owner_id
            ):
                raise ValueError("ownership response does not match request")
            return result["is_owner"]
        except (ValueError, TypeError):
            raise HTTPException(502, "Court ownership response is invalid") from None
