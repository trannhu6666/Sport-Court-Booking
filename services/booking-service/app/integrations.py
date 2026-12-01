from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo
from uuid import uuid4

import httpx
from fastapi import HTTPException

from app.config import get_settings


class CourtGateway:
    """Adapter for the TV2 internal slot API."""

    court_timezone = timezone(timedelta(hours=7))
    business_timezone = ZoneInfo("Asia/Ho_Chi_Minh")

    @classmethod
    def _court_local_datetime(cls, value: datetime) -> datetime:
        """Convert Court's UTC+7 wall-clock values to Booking's naive UTC."""
        localized = value.replace(tzinfo=cls.court_timezone) if value.tzinfo is None else value
        return localized.astimezone(timezone.utc).replace(tzinfo=None)

    def _request(self, method: str, slot_id: int, action: str, idempotency_key: str | None = None, **kwargs) -> dict:
        settings = get_settings()
        base_url = settings.court_service_url.rstrip("/")
        if not base_url or not settings.internal_service_token:
            raise HTTPException(503, "Court Service integration is not configured")
        try:
            response = httpx.request(
                method,
                f"{base_url}/internal/api/v1/slots/{slot_id}/{action}",
                headers={"X-Internal-Token": settings.internal_service_token,
                         "Idempotency-Key": idempotency_key or f"legacy-{uuid4().hex}"},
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

    def hold(self, slot_id: int, idempotency_key: str | None = None) -> dict:
        result = self._request(
            "POST", slot_id, "hold", idempotency_key=idempotency_key, json={"hold_minutes": 10}
        )
        result = self._validate_slot_response(result, slot_id, "HOLD")
        if result["hold_expires_at"] is None:
            raise HTTPException(502, "Court hold response is missing its expiry")
        return result

    def confirm(self, slot_id: int, idempotency_key: str | None = None) -> bool:
        result = self._request("POST", slot_id, "confirm", idempotency_key=idempotency_key)
        self._validate_slot_response(result, slot_id, "CONFIRMED")
        return True

    def release(self, slot_id: int, idempotency_key: str | None = None) -> None:
        result = self._request("POST", slot_id, "release", idempotency_key=idempotency_key)
        self._validate_slot_response(result, slot_id, "AVAILABLE")

    def _session_request(self, method: str, path: str, idempotency_key: str | None = None, **kwargs) -> dict:
        settings = get_settings()
        base_url = settings.court_service_url.rstrip("/")
        if not base_url or not settings.internal_service_token:
            raise HTTPException(503, "Court Service integration is not configured")
        try:
            response = httpx.request(
                method,
                f"{base_url}/internal/api/v1/hold-sessions{path}",
                headers={"X-Internal-Token": settings.internal_service_token,
                         **({"Idempotency-Key": idempotency_key} if idempotency_key else {})},
                timeout=5,
                **kwargs,
            )
        except httpx.HTTPError as exc:
            raise HTTPException(503, "Court Service is unavailable") from exc
        if response.status_code == 404:
            raise HTTPException(404, "Court HOLD session or slot not found")
        if response.status_code == 409:
            # Preserve Court's domain-level reason. Collapsing every conflict into
            # "Court HOLD session or slot conflict" hides whether the customer
            # already has an unpaid HOLD, the requested slot is unavailable, or
            # the existing session can no longer be edited.
            try:
                detail = response.json().get("detail")
            except (ValueError, TypeError, AttributeError):
                detail = None
            if not isinstance(detail, str) or not detail.strip():
                detail = "The booking conflicts with the current HOLD session or slot state."
            raise HTTPException(409, detail.strip())
        if response.status_code in {401, 403} or response.status_code >= 500:
            raise HTTPException(503, "Court Service is unavailable")
        if response.status_code >= 400:
            raise HTTPException(502, "Court Service rejected the HOLD session request")
        try:
            result = response.json()
        except (ValueError, TypeError):
            raise HTTPException(502, "Court Service returned an invalid HOLD session response") from None
        if not isinstance(result, dict):
            raise HTTPException(502, "Court Service returned an invalid HOLD session response")
        return result

    @classmethod
    def _validate_session(cls, result: dict, customer_id: int, requested_ids: list[int] | None = None) -> dict:
        try:
            session_id = result["hold_session_id"]
            status = result["status"]
            created_at = datetime.fromisoformat(str(result["created_at"]).replace("Z", "+00:00"))
            expires_at = datetime.fromisoformat(str(result["expires_at"]).replace("Z", "+00:00"))
            slots = result["slots"]
            if created_at.tzinfo is None or expires_at.tzinfo is None:
                raise ValueError("session timestamps must include a timezone")
            if not isinstance(session_id, str) or not session_id or type(result["customer_id"]) is not int:
                raise ValueError("invalid session identity")
            if result["customer_id"] != customer_id or status not in {"ACTIVE", "CHECKOUT", "CONFIRMED", "RELEASED", "EXPIRED"}:
                raise ValueError("unexpected session owner or status")
            if not isinstance(slots, list) or not slots:
                raise ValueError("session has no slots")
            parsed_slots = []
            seen = set()
            for item in slots:
                if not isinstance(item, dict):
                    raise ValueError("invalid slot snapshot")
                slot_id = item["slot_id"]
                court_id = item["court_id"]
                venue_id = item["venue_id"]
                slot_date = date.fromisoformat(str(item["slot_date"]))
                start = time.fromisoformat(str(item["start_time"]))
                end = time.fromisoformat(str(item["end_time"]))
                amount = Decimal(str(item["total_amount"]))
                price = Decimal(str(item["price_per_hour"]))
                if type(slot_id) is not int or type(court_id) is not int or type(venue_id) is not int:
                    raise ValueError("invalid slot identifiers")
                if slot_id in seen or item["status"] not in {"HELD", "RELEASED", "CONFIRMED"} or amount < 0 or price < 0:
                    raise ValueError("invalid slot state or amount")
                seen.add(slot_id)
                local_start = datetime.combine(slot_date, start, cls.business_timezone)
                local_end = datetime.combine(slot_date, end, cls.business_timezone)
                if local_end <= local_start:
                    raise ValueError("invalid slot interval")
                parsed_slots.append({
                    **item,
                    "start_time": local_start.astimezone(timezone.utc).replace(tzinfo=None),
                    "end_time": local_end.astimezone(timezone.utc).replace(tzinfo=None),
                    "total_amount": amount,
                    "price_per_hour": price,
                    "slot_date": slot_date,
                })
            if len({item["court_id"] for item in parsed_slots}) != 1 or len({item["slot_date"] for item in parsed_slots}) != 1:
                raise ValueError("session slots do not share a court and date")
            held_ids = sorted(item["slot_id"] for item in parsed_slots if item["status"] == "HELD")
            active_ids = sorted(item["slot_id"] for item in parsed_slots if item["status"] in {"HELD", "CONFIRMED"})
            compared_ids = active_ids if status == "CONFIRMED" else held_ids
            if requested_ids is not None and sorted(requested_ids) != compared_ids:
                raise ValueError("Court returned a different held slot set")
            return {
                **result,
                "created_at": created_at.astimezone(timezone.utc).replace(tzinfo=None),
                "expires_at": expires_at.astimezone(timezone.utc).replace(tzinfo=None),
                "slots": parsed_slots,
                "held_slot_ids": held_ids,
                "active_slot_ids": active_ids,
                "total_amount": sum((item["total_amount"] for item in parsed_slots if item["status"] in {"HELD", "CONFIRMED"}), Decimal("0.00")),
            }
        except (KeyError, ValueError, TypeError, ArithmeticError):
            raise HTTPException(502, "Court HOLD session response does not match the integration contract") from None

    def create_session(
        self,
        customer_id: int,
        slot_ids: list[int],
        idempotency_key: str,
        enforce_customer_limits: bool = True,
    ) -> dict:
        result = self._session_request(
            "POST", "", idempotency_key,
            json={
                "customer_id": customer_id,
                "slot_ids": slot_ids,
                "enforce_customer_limits": enforce_customer_limits,
            },
        )
        return self._validate_session(result, customer_id, slot_ids)

    def add_session_slots(self, session_id: str, customer_id: int, slot_ids: list[int], idempotency_key: str) -> dict:
        result = self._session_request(
            "POST", f"/{session_id}/slots", idempotency_key,
            json={"customer_id": customer_id, "slot_ids": slot_ids},
        )
        return self._validate_session(result, customer_id)

    def replace_session_selection(self, session_id: str, customer_id: int, slot_ids: list[int], idempotency_key: str) -> dict:
        result = self._session_request(
            "PUT", f"/{session_id}/slots/selection", idempotency_key,
            json={"customer_id": customer_id, "slot_ids": slot_ids},
        )
        return self._validate_session(result, customer_id)

    def get_session(self, session_id: str, customer_id: int) -> dict:
        result = self._session_request(
            "GET", f"/{session_id}",
            params={"customer_id": customer_id},
        )
        return self._validate_session(result, customer_id)

    def release_session_slot(self, session_id: str, slot_id: int, customer_id: int, idempotency_key: str) -> dict:
        result = self._session_request(
            "POST", f"/{session_id}/slots/{slot_id}/release", idempotency_key,
            json={"customer_id": customer_id},
        )
        return self._validate_session(result, customer_id)

    def replace_session_slot(
        self,
        session_id: str,
        old_slot_id: int,
        new_slot_id: int,
        customer_id: int,
        idempotency_key: str,
    ) -> dict:
        result = self._session_request(
            "POST", f"/{session_id}/slots/{old_slot_id}/replace", idempotency_key,
            json={"customer_id": customer_id, "new_slot_id": new_slot_id},
        )
        return self._validate_session(result, customer_id)

    def release_session(self, session_id: str, customer_id: int, idempotency_key: str) -> dict:
        result = self._session_request(
            "POST", f"/{session_id}/release", idempotency_key,
            json={"customer_id": customer_id},
        )
        return self._validate_session(result, customer_id)

    def cancel_confirmed_session(self, session_id: str, customer_id: int, idempotency_key: str) -> dict:
        result = self._session_request(
            "POST", f"/{session_id}/cancel-confirmed", idempotency_key,
            json={"customer_id": customer_id},
        )
        snapshot = self._validate_session(result, customer_id)
        if (
            snapshot["status"] != "RELEASED"
            or snapshot["held_slot_ids"]
            or snapshot["active_slot_ids"]
            or any(slot["status"] != "RELEASED" for slot in snapshot["slots"])
        ):
            raise HTTPException(502, "Court did not confirm cancellation of the complete session")
        return snapshot

    def claim_session(self, session_id: str, customer_id: int, slot_ids: list[int], idempotency_key: str) -> dict:
        result = self._session_request(
            "POST", f"/{session_id}/claim", idempotency_key,
            json={"customer_id": customer_id, "expected_slot_ids": slot_ids},
        )
        return self._validate_session(result, customer_id, slot_ids)

    def confirm_session(self, session_id: str, customer_id: int, slot_ids: list[int], idempotency_key: str) -> dict:
        result = self._session_request(
            "POST", f"/{session_id}/confirm", idempotency_key,
            json={"customer_id": customer_id, "expected_slot_ids": slot_ids},
        )
        return self._validate_session(result, customer_id, slot_ids)


class VenueOwnershipGateway:
    """Verify venue ownership through Court Service's internal API."""

    def owner_for_venue(self, venue_id: int) -> int:
        settings = get_settings()
        base_url = settings.court_service_url.rstrip("/")
        if not base_url or not settings.internal_service_token:
            raise HTTPException(503, "Court ownership verification is not configured")
        try:
            response = httpx.get(
                f"{base_url}/internal/api/v1/venues/{venue_id}/owner",
                headers={"X-Internal-Token": settings.internal_service_token},
                timeout=5,
            )
        except httpx.HTTPError as exc:
            raise HTTPException(503, "Court Service is unavailable") from exc
        if response.status_code == 404:
            raise HTTPException(404, "Venue not found")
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
                or result["venue_id"] != venue_id
                or result["owner_id"] <= 0
            ):
                raise ValueError("ownership response does not match request")
            return result["owner_id"]
        except (ValueError, TypeError):
            raise HTTPException(502, "Court ownership response is invalid") from None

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


class PaymentGateway:
    """Internal adapter for recording an explicitly confirmed walk-in payment."""

    def record_walk_in_payment(self, booking_id: int, owner_id: int, method: str, idempotency_key: str) -> dict:
        settings = get_settings()
        if not settings.payment_service_url or not settings.internal_service_token:
            raise HTTPException(503, "Payment Service integration is not configured")
        try:
            response = httpx.post(
                f"{settings.payment_service_url.rstrip('/')}/internal/payments/walk-in",
                headers={"X-Internal-Token": settings.internal_service_token, "Idempotency-Key": idempotency_key},
                json={"booking_id": booking_id, "owner_id": owner_id, "method": method},
                timeout=8,
            )
        except httpx.HTTPError as exc:
            raise HTTPException(503, "Payment Service is unavailable") from exc
        if response.status_code in {401, 403} or response.status_code >= 500:
            raise HTTPException(503, "Payment Service is unavailable")
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail")
            except (ValueError, TypeError, AttributeError):
                detail = None
            message_by_status = {
                404: "Booking was not found in Payment Service context",
                409: "Booking is not eligible for offline payment",
                422: "Offline payment request is invalid",
            }
            raise HTTPException(response.status_code, message_by_status.get(response.status_code, detail or "Payment Service rejected the offline payment"))
        try:
            result = response.json()
            payment = result["payment"]
            if not isinstance(payment, dict) or int(payment["booking_id"]) != booking_id or payment["method"] != method or payment["status"] != "SUCCESS":
                raise ValueError("unexpected payment response")
            if result.get("notification_status") not in {"SENT", "PENDING"}:
                raise ValueError("missing callback status")
            return result
        except (ValueError, TypeError, KeyError):
            raise HTTPException(502, "Payment Service returned an invalid offline payment response") from None


class AuthGateway:
    """Fetches only customer name/phone summaries from Auth for authorized Owner views."""

    def user_summaries(self, user_ids: list[int]) -> dict[int, dict]:
        if not user_ids:
            return {}
        settings = get_settings()
        auth_service_url = getattr(settings, "auth_service_url", "")
        if not auth_service_url or not settings.internal_service_token:
            raise HTTPException(503, "Auth Service integration is not configured")
        try:
            response = httpx.get(
                f"{auth_service_url.rstrip('/')}/internal/users/summaries",
                params=[("user_ids", user_id) for user_id in sorted(set(user_ids))],
                headers={"X-Internal-Token": settings.internal_service_token}, timeout=5,
            )
            response.raise_for_status()
            rows = response.json()
            if not isinstance(rows, list):
                raise ValueError("invalid user summary response")
            result = {}
            for row in rows:
                if (not isinstance(row, dict) or type(row.get("id")) is not int
                        or not isinstance(row.get("full_name"), str)
                        or (row.get("phone") is not None and not isinstance(row.get("phone"), str))):
                    raise ValueError("invalid user summary row")
                result[row["id"]] = {"full_name": row["full_name"], "phone": row.get("phone")}
            return result
        except httpx.HTTPError as exc:
            raise HTTPException(503, "Auth Service customer details are unavailable") from exc
        except (ValueError, TypeError):
            raise HTTPException(502, "Auth Service returned invalid customer details") from None
