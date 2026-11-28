from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from jose import jwt

import app.security as security


def configure_security(monkeypatch, **overrides):
    values = {
        "JWT_SECRET_KEY": "unit-test-jwt-secret",
        "JWT_ALGORITHM": "HS256",
        "AUTH_JWT_ISSUER": "sport-court-auth",
        "INTERNAL_TOKEN": "unit-test-internal-token",
    }
    values.update(overrides)
    monkeypatch.setattr(security, "settings", SimpleNamespace(**values))


def make_token(**claims):
    return jwt.encode(claims, "unit-test-jwt-secret", algorithm="HS256")


def credentials(token):
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def test_tv1_issuer_and_required_claims_are_accepted(monkeypatch):
    configure_security(monkeypatch)
    token = make_token(sub="8", role="OWNER", full_name="Court Owner", iss="sport-court-auth", exp=4102444800)

    user = security.get_current_user(credentials(token))

    assert user["user_id"] == 8
    assert user["role"] == "OWNER"
    assert user["full_name"] == "Court Owner"


@pytest.mark.parametrize(
    "claims",
    [
        {"sub": "8", "role": "OWNER", "iss": "another-issuer", "exp": 4102444800},
        {"sub": "8", "role": "OWNER", "exp": 4102444800},
        {"sub": "8", "role": "OWNER", "iss": "sport-court-auth"},
        {"user_id": "8", "role": "OWNER", "iss": "sport-court-auth", "exp": 4102444800},
    ],
)
def test_wrong_issuer_or_missing_tv1_claims_are_rejected(monkeypatch, claims):
    configure_security(monkeypatch)

    with pytest.raises(HTTPException) as error:
        security.get_current_user(credentials(make_token(**claims)))

    assert error.value.status_code == 401


def test_jwt_verification_fails_closed_when_shared_secret_is_missing(monkeypatch):
    configure_security(monkeypatch, JWT_SECRET_KEY="")

    with pytest.raises(HTTPException) as error:
        security.get_current_user(credentials("any-token"))

    assert error.value.status_code == 503


def test_internal_auth_fails_closed_when_shared_token_is_missing(monkeypatch):
    configure_security(monkeypatch, INTERNAL_TOKEN="")

    with pytest.raises(HTTPException) as error:
        security.verify_internal_token("unit-test-internal-token")

    assert error.value.status_code == 503


def test_internal_auth_accepts_only_the_shared_token(monkeypatch):
    configure_security(monkeypatch)
    assert security.verify_internal_token("unit-test-internal-token") is None

    with pytest.raises(HTTPException) as error:
        security.verify_internal_token("incorrect-token")

    assert error.value.status_code == 403
