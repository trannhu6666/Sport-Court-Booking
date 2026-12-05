from datetime import timezone
from email.message import EmailMessage
import smtplib
from zoneinfo import ZoneInfo

from app.config import Settings
from app.models import Booking


def send_confirmation_email(booking: Booking, settings: Settings) -> None:
    """Send a booking confirmation through configured SMTP; callers persist delivery state."""
    recipient_email = getattr(booking, "guest_email", None) or booking.customer_email
    if not recipient_email:
        raise RuntimeError("Verified customer email is unavailable")
    required = (settings.smtp_host, settings.smtp_from)
    if not all(required):
        raise RuntimeError("SMTP host and sender address are required")
    if bool(settings.smtp_username) != bool(settings.smtp_app_password):
        raise RuntimeError("SMTP username and password must be configured together")

    start = booking.start_time
    end = booking.end_time
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    message = EmailMessage()
    message["Subject"] = f"Xác nhận đặt sân {booking.booking_code}"
    message["From"] = settings.smtp_from
    message["To"] = recipient_email
    local_start = start.astimezone(ZoneInfo("Asia/Ho_Chi_Minh"))
    local_end = end.astimezone(ZoneInfo("Asia/Ho_Chi_Minh"))
    court_name = getattr(booking, "court_name", None) or f"Sân #{booking.court_id}"
    message.set_content(
        "Đặt sân của bạn đã được xác nhận.\n\n"
        f"Mã đặt sân: {booking.booking_code}\n"
        f"Sân: {court_name}\n"
        f"Thời gian: {local_start.strftime('%Y-%m-%d %H:%M')} - {local_end.strftime('%H:%M')} (GMT+7)\n"
        f"Số tiền: {booking.total_amount} VND\n"
    )
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        if settings.smtp_starttls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_app_password)
        smtp.send_message(message)
