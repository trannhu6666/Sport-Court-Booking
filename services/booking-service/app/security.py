import base64
import binascii
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from email_validator import EmailNotValidError, validate_email

from fastapi import Header, HTTPException

from app.config import get_settings


@dataclass(frozen=True)
class Principal:
    user_id: int
    role: str
    email: str | None = None


def _decode_part(value: str) -> dict:
    padded = value + "=" * (-len(value) % 4)
    return json.loads(base64.urlsafe_b64decode(padded))


def current_principal(authorization: str | None = Header(default=None)) -> Principal:
    settings = get_settings()
    if not settings.jwt_secret:
        raise HTTPException(503, "JWT verification is not configured")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Bearer token required")
    try:
        token = authorization[7:]
        head, body, signature = token.split(".")
        header = _decode_part(head)
        claims = _decode_part(body)
        if header.get("alg") != settings.jwt_algorithm:
            raise ValueError("unsupported algorithm")
        expected = base64.urlsafe_b64encode(
            hmac.new(settings.jwt_secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
        ).rstrip(b"=").decode()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("bad signature")
        if int(claims.get("exp", 0)) <= int(time.time()):
            raise ValueError("expired token")
        if claims.get("iss") != settings.jwt_issuer:
            raise ValueError("invalid issuer")
        if "nbf" in claims and int(claims["nbf"]) > int(time.time()):
            raise ValueError("token not active")
        user_id = int(claims["sub"])
        role = str(claims[settings.jwt_role_claim]).strip().upper()
        email_claim = claims.get(getattr(settings, "jwt_email_claim", "email"))
        email = None
        if isinstance(email_claim, str) and email_claim.strip():
            try:
                email = validate_email(email_claim.strip(), check_deliverability=False).normalized
            except EmailNotValidError:
                email = None
        if role not in {"CUSTOMER", "OWNER", "ADMIN"}:
            raise ValueError("unknown role")
        return Principal(user_id=user_id, role=role, email=email)
    except (ValueError, KeyError, TypeError, AttributeError, binascii.Error):
        raise HTTPException(401, "Invalid bearer token") from None


def require_internal(x_internal_token: str | None = Header(default=None)) -> None:
    configured = get_settings().internal_service_token
    if not configured:
        raise HTTPException(503, "Internal service authentication is not configured")
    if not x_internal_token or not hmac.compare_digest(x_internal_token, configured):
        raise HTTPException(401, "Invalid internal service credential")
