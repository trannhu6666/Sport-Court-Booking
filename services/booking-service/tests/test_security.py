import base64
import hashlib
import hmac
import json
import time
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import app.security as security


def token(claims, secret="test-secret"):
    encode = lambda value: base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()
    header, body = encode({"alg":"HS256","typ":"JWT"}), encode(claims)
    signature = base64.urlsafe_b64encode(hmac.new(secret.encode(), f"{header}.{body}".encode(), hashlib.sha256).digest()).rstrip(b"=").decode()
    return f"{header}.{body}.{signature}"


def test_jwt_verified_from_configured_secret(monkeypatch):
    monkeypatch.setattr(security, "get_settings", lambda: SimpleNamespace(jwt_secret="test-secret", jwt_role_claim="role"))
    principal = security.current_principal("Bearer " + token({"sub":"7","role":"Customer","email":"customer@example.com","exp":int(time.time())+30}))
    assert (principal.user_id, principal.role) == (7, "CUSTOMER")
    assert principal.email == "customer@example.com"


@pytest.mark.parametrize("authorization", [None, "Bearer malformed", "Bearer " + token({"sub":"7","role":"ADMIN","exp":1})])
def test_missing_invalid_or_expired_jwt_is_rejected(monkeypatch, authorization):
    monkeypatch.setattr(security, "get_settings", lambda: SimpleNamespace(jwt_secret="test-secret", jwt_role_claim="role"))
    with pytest.raises(HTTPException) as error:
        security.current_principal(authorization)
    assert error.value.status_code == 401


def test_jwt_auth_fails_closed_without_tv1_secret(monkeypatch):
    monkeypatch.setattr(security, "get_settings", lambda: SimpleNamespace(jwt_secret="", jwt_role_claim="role"))
    with pytest.raises(HTTPException) as error:
        security.current_principal("Bearer anything")
    assert error.value.status_code == 503
