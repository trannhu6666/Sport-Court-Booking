from app.config import Settings


def test_shared_environment_names_are_used(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "fake-shared-jwt-key")
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("INTERNAL_TOKEN", "fake-shared-internal-token")
    monkeypatch.setenv("AUTH_JWT_SECRET", "fake-legacy-jwt-key")
    monkeypatch.setenv("BOOKING_INTERNAL_SERVICE_TOKEN", "fake-legacy-internal-token")

    settings = Settings(_env_file=None)

    assert settings.jwt_secret == "fake-shared-jwt-key"
    assert settings.jwt_algorithm == "HS256"
    assert settings.internal_service_token == "fake-shared-internal-token"
    assert settings.jwt_issuer == "sport-court-auth"


def test_demo_checkin_mode_defaults_to_disabled(monkeypatch):
    monkeypatch.delenv("BOOKING_DEMO_CHECKIN_MODE", raising=False)
    settings = Settings(_env_file=None)

    assert settings.demo_checkin_mode is False
