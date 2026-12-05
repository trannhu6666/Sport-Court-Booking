"""VNPay PAY API 2.1.0 URL and checksum helpers."""

from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha512
import hmac
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from app.config import Settings

VNPAY_VERSION = "2.1.0"
VNPAY_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def credentials_ready(settings: Settings) -> bool:
    return all((settings.vnpay_tmn_code, settings.vnpay_hash_secret, settings.vnpay_payment_url,
                settings.vnpay_return_url, settings.vnpay_ipn_url))


def canonical_params(params: dict[str, str]) -> str:
    unsigned = {
        str(key): str(value)
        for key, value in params.items()
        if key not in {"vnp_SecureHash", "vnp_SecureHashType"} and value is not None
    }
    return urlencode(sorted(unsigned.items()))


def sign_params(params: dict[str, str], secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), canonical_params(params).encode("utf-8"), sha512).hexdigest()


def verify_signature(params: dict[str, str], secret: str) -> bool:
    supplied = params.get("vnp_SecureHash", "")
    if not supplied:
        return False
    return hmac.compare_digest(sign_params(params, secret).lower(), supplied.lower())


def amount_to_vnp(amount: Decimal) -> int:
    scaled = amount * 100
    if amount <= 0 or scaled != scaled.to_integral_value():
        raise HTTPException(422, "VNPay requires a positive amount with at most two decimals")
    return int(scaled)


def build_payment_url(*, payment_code: str, txn_ref: str, amount: Decimal, client_ip: str,
                      created_at: datetime, settings: Settings) -> str:
    if not credentials_ready(settings):
        raise HTTPException(503, "VNPay Sandbox credentials and callback URLs are not configured")
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=ZoneInfo("UTC"))
    local_created = created_at.astimezone(VNPAY_TZ)
    params = {
        "vnp_Version": VNPAY_VERSION,
        "vnp_Command": "pay",
        "vnp_TmnCode": settings.vnpay_tmn_code,
        "vnp_Amount": str(amount_to_vnp(amount)),
        "vnp_CurrCode": "VND",
        "vnp_TxnRef": txn_ref,
        "vnp_OrderInfo": f"Payment {payment_code}",
        "vnp_OrderType": "other",
        "vnp_Locale": "vn",
        "vnp_ReturnUrl": settings.vnpay_return_url,
        "vnp_IpAddr": client_ip or "127.0.0.1",
        "vnp_CreateDate": local_created.strftime("%Y%m%d%H%M%S"),
        "vnp_ExpireDate": (local_created + timedelta(minutes=15)).strftime("%Y%m%d%H%M%S"),
    }
    query = canonical_params(params)
    signature = sign_params(params, settings.vnpay_hash_secret)
    return f"{settings.vnpay_payment_url}?{query}&vnp_SecureHash={signature}"
