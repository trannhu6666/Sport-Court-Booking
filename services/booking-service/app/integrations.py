from datetime import datetime
from decimal import Decimal

import httpx
from fastapi import HTTPException

from app.config import get_settings


class CourtGateway:
    """HTTP adapter; its paths/payloads are assumptions pending TV2 contract approval."""

    def _request(self, method: str, path: str, **kwargs):
        base_url = get_settings().court_service_url.rstrip("/")
        if not base_url:
            raise HTTPException(503, "Court Service integration is not configured")
        try:
            response = httpx.request(method, f"{base_url}{path}", timeout=5, **kwargs)
            response.raise_for_status()
            return response.json() if response.content else {}
        except httpx.HTTPError as exc:
            raise HTTPException(503, "Court Service is unavailable") from exc

    def hold(self, slot_id: int, customer_id: int) -> dict:
        result = self._request("POST", "/internal/holds", json={"slot_id": slot_id, "customer_id": customer_id})
        try:
            expiry = datetime.fromisoformat(result["hold_expires_at"])
            amount = Decimal(str(result["total_amount"]))
            required = ("hold_id", "venue_id", "court_id", "slot_id", "start_time", "end_time")
            if any(key not in result for key in required) or amount < 0:
                raise ValueError("missing hold fields")
            return {**result, "hold_expires_at": expiry, "total_amount": amount}
        except (KeyError, ValueError, TypeError):
            raise HTTPException(502, "Court hold response does not match the configured adapter contract") from None

    def confirm(self, hold_id: str) -> bool:
        self._request("POST", f"/internal/holds/{hold_id}/confirm")
        return True

    def release(self, hold_id: str) -> None:
        self._request("POST", f"/internal/holds/{hold_id}/release")


class VenueOwnershipGateway:
    """Venue ownership is intentionally blocked until TV2 defines a verifiable endpoint."""

    def owns(self, owner_id: int, venue_id: int) -> bool:
        raise HTTPException(503, "Venue ownership contract with Court Service is not available")
