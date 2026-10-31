from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest

import app.notifications as notifications


class FakeSMTP:
    instances = []

    def __init__(self, host, port, timeout):
        self.host, self.port, self.timeout = host, port, timeout
        self.tls = False
        self.login_args = None
        self.message = None
        self.__class__.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def starttls(self):
        self.tls = True

    def login(self, username, password):
        self.login_args = (username, password)

    def send_message(self, message):
        self.message = message


def test_confirmation_message_uses_configured_smtp_and_booking_data(monkeypatch):
    FakeSMTP.instances.clear()
    monkeypatch.setattr(notifications.smtplib, "SMTP", FakeSMTP)
    settings = SimpleNamespace(
        smtp_host="smtp.gmail.com", smtp_port=587, smtp_username="sender@example.test",
        smtp_app_password="app-password-test-only", smtp_from="Court Booking <sender@example.test>",
        smtp_starttls=True,
    )
    booking = SimpleNamespace(
        customer_email="customer@example.test", booking_code="BK-TEST", court_name="Court Alpha",
        court_id=3, start_time=datetime(2026, 1, 1, 10), end_time=datetime(2026, 1, 1, 11),
        total_amount=Decimal("125.00"),
    )
    notifications.send_confirmation_email(booking, settings)
    smtp = FakeSMTP.instances[-1]
    assert smtp.tls is True
    assert smtp.login_args == ("sender@example.test", "app-password-test-only")
    assert smtp.message["To"] == "customer@example.test"
    body = smtp.message.get_content()
    assert "BK-TEST" in body and "Court Alpha" in body and "125.00" in body


def test_confirmation_message_fails_closed_without_customer_or_smtp_config():
    booking = SimpleNamespace(customer_email=None)
    settings = SimpleNamespace(smtp_host="", smtp_port=587, smtp_username="", smtp_app_password="", smtp_from="")
    with pytest.raises(RuntimeError, match="Verified customer email"):
        notifications.send_confirmation_email(booking, settings)
