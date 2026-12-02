from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from secrets import token_hex

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Payment, PaymentAttempt, PaymentNotification
from app.schemas import PaymentByBookingRead, PaymentCreate, PaymentRead, PaymentResult, PaymentSimulate, VnpayUrlResult, WalkInPaymentCreate, WalkInPaymentResult
from app.security import Principal, current_principal, require_internal
import httpx
from app.config import get_settings
from app.integrations import BookingGateway
from app.vnpay import VNPAY_TZ, amount_to_vnp, build_payment_url, credentials_ready, verify_signature
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl
from zoneinfo import ZoneInfo

router = APIRouter()
booking_gateway = BookingGateway()


@router.get("/health", tags=["health"])
def health():
    return {"status": "ok", "service": "payment-service"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _paid_at_bounds(date_from: date | None, date_to: date | None) -> tuple[datetime | None, datetime | None]:
    vn = ZoneInfo("Asia/Ho_Chi_Minh")
    start = datetime.combine(date_from, datetime.min.time(), vn).astimezone(timezone.utc).replace(tzinfo=None) if date_from else None
    end = datetime.combine(date_to + timedelta(days=1), datetime.min.time(), vn).astimezone(timezone.utc).replace(tzinfo=None) if date_to else None
    return start, end


def _get_payment_or_404(db: Session, payment_id: int) -> Payment:
    payment = db.get(Payment, payment_id)
    if payment is None:
        raise HTTPException(404, "Payment not found")
    return payment


def _vnpay_url(payment: Payment, attempt: PaymentAttempt, request: Request) -> str:
    settings = get_settings()
    if attempt.gateway_txn_ref is None:
        raise HTTPException(409, "VNPay transaction reference is unavailable")
    return build_payment_url(
        payment_code=payment.payment_code,
        txn_ref=attempt.gateway_txn_ref,
        amount=payment.amount,
        client_ip=request.client.host if request.client else "127.0.0.1",
        created_at=attempt.attempted_at,
        settings=settings,
    )


def _notify_booking(payment: Payment, notification: PaymentNotification, db: Session) -> None:
    settings = get_settings()
    if not settings.booking_service_url or not settings.internal_service_token:
        notification.status = "PENDING"
        notification.last_error = "Booking Service adapter is not configured"
        notification.attempts += 1
        db.commit()
        return
    try:
        response = httpx.post(
            f"{settings.booking_service_url.rstrip('/')}/internal/bookings/{payment.booking_id}/payment-result",
            headers={"X-Internal-Token": settings.internal_service_token},
            json={"payment_id": payment.id, "status": payment.status, "paid_at": payment.paid_at.isoformat() if payment.paid_at else None},
            timeout=5,
        )
        response.raise_for_status()
        if not response.content:
            raise ValueError("Booking Service returned an empty response")
        booking_result = response.json()
        if not isinstance(booking_result, dict):
            raise ValueError("Booking Service returned a non-object response")
        booking_status = booking_result.get("status")
        if not isinstance(booking_status, str):
            raise ValueError("Booking Service response is missing a string status")
        if booking_status not in {"CONFIRMATION_PENDING", "CONFIRMED", "CHECKED_IN", "CANCELLED", "EXPIRED", "PENDING_PAYMENT", "RECONCILIATION_REQUIRED"}:
            raise ValueError("Booking Service returned an unsupported status")

        if booking_status == "CONFIRMATION_PENDING":
            notification.status = "PENDING"
            notification.last_error = "Court confirmation is still pending"
        elif booking_status in {"CONFIRMED", "CHECKED_IN", "RECONCILIATION_REQUIRED", "PENDING_PAYMENT"}:
            notification.status = "SENT"
            notification.last_error = None
        elif booking_status in {"CANCELLED", "EXPIRED"}:
            notification.status = "PENDING"
            notification.last_error = f"Booking is {booking_status.lower()}; confirmation was not acknowledged"
    except (httpx.HTTPError, ValueError):
        notification.status = "PENDING"
        notification.last_error = "Booking Service notification failed"
    notification.attempts += 1
    db.commit()


@router.post("/api/v1/payments", response_model=PaymentResult, status_code=201, tags=["payments"])
def create_payment(payload: PaymentCreate, idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100), principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "CUSTOMER":
        raise HTTPException(403, "Customers only")
    existing_key = db.scalar(select(Payment).where(Payment.idempotency_key == idempotency_key))
    if existing_key:
        if existing_key.booking_id != payload.booking_id or existing_key.customer_id != principal.user_id or existing_key.method != payload.method:
            raise HTTPException(409, "Idempotency key was already used with a different request")
        return {"payment": existing_key}
    existing_booking = db.scalar(select(Payment).where(Payment.booking_id == payload.booking_id))
    if existing_booking:
        if existing_booking.idempotency_key == idempotency_key and existing_booking.customer_id == principal.user_id and existing_booking.method == payload.method:
            return {"payment": existing_booking}
        raise HTTPException(409, "A payment already exists for this booking")
    context = booking_gateway.payment_context(payload.booking_id)
    if (int(context.get("booking_id", -1)) != payload.booking_id
            or context.get("customer_id") is None
            or int(context.get("customer_id", -1)) != principal.user_id):
        raise HTTPException(403, "Booking does not belong to this customer")
    if context.get("status") != "PENDING_PAYMENT":
        raise HTTPException(409, "Booking is not eligible for payment")
    amount = context.get("total_amount")
    if amount is None or amount < 0:
        raise HTTPException(502, "Booking Service returned an invalid payment amount")
    payment = Payment(
        payment_code=f"PY-{token_hex(8).upper()}", booking_id=payload.booking_id,
        customer_id=principal.user_id, amount=amount, method=payload.method, status="PENDING",
        idempotency_key=idempotency_key,
    )
    db.add(payment)
    try:
        db.commit()
        db.refresh(payment)
        return {"payment": payment}
    except (IntegrityError, OperationalError) as exc:
        db.rollback()
        prior = db.scalar(select(Payment).where(Payment.idempotency_key == idempotency_key))
        if (prior and prior.booking_id == payload.booking_id and prior.customer_id == principal.user_id
                and prior.method == payload.method):
            return {"payment": prior}
        if isinstance(exc, OperationalError):
            raise HTTPException(503, "Payment database is temporarily unavailable") from exc
        raise HTTPException(409, "A payment already exists for this booking or idempotency key") from exc


@router.post("/api/v1/payments/{payment_id}/simulate", response_model=PaymentResult, tags=["payments"])
def simulate_payment(payment_id: int, payload: PaymentSimulate, idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100), principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "CUSTOMER":
        raise HTTPException(403, "Customers only")
    payment = db.scalar(select(Payment).where(Payment.id == payment_id).with_for_update())
    if payment is None:
        raise HTTPException(404, "Payment not found")
    if payment.customer_id is None or payment.customer_id != principal.user_id:
        raise HTTPException(403, "Not allowed to access this payment")
    if payment.method != "MOCK":
        raise HTTPException(409, "Mock simulation is available only for MOCK payments")
    prior_attempt = db.scalar(select(PaymentAttempt).where(PaymentAttempt.idempotency_key == idempotency_key))
    if prior_attempt:
        if prior_attempt.payment_id != payment.id or prior_attempt.result != payload.result or prior_attempt.failure_reason != payload.failure_reason:
            raise HTTPException(409, "Attempt idempotency key was reused with a different request")
        notification = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment.id))
        return {"payment": payment, "attempt_no": prior_attempt.attempt_no, "notification_status": notification.status if notification else None}
    if payment.status == "SUCCESS":
        raise HTTPException(409, "Successful payment cannot be attempted again")
    context = booking_gateway.payment_context(payment.booking_id)
    if context.get("status") != "PENDING_PAYMENT" or int(context.get("customer_id", -1)) != principal.user_id:
        raise HTTPException(409, "Booking is no longer eligible for payment")
    if context.get("total_amount") != payment.amount:
        raise HTTPException(409, "Booking amount changed after payment initiation")
    attempt_no = (db.scalar(select(PaymentAttempt.attempt_no).where(PaymentAttempt.payment_id == payment.id).order_by(PaymentAttempt.attempt_no.desc()).limit(1)) or 0) + 1
    attempt = PaymentAttempt(payment_id=payment.id, attempt_no=attempt_no, idempotency_key=idempotency_key, result=payload.result, failure_reason=payload.failure_reason)
    db.add(attempt)
    if payload.result == "FAILED":
        payment.status = "FAILED"
        notification = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment.id).with_for_update())
        if notification is None:
            notification = PaymentNotification(payment=payment, status="PENDING", attempts=0)
            db.add(notification)
        else:
            notification.status = "PENDING"
            notification.last_error = None
        try:
            db.commit()
            db.refresh(payment)
            db.refresh(notification)
        except IntegrityError as exc:
            db.rollback()
            repeated = db.scalar(select(PaymentAttempt).where(PaymentAttempt.idempotency_key == idempotency_key))
            if repeated and repeated.payment_id == payment_id and repeated.result == payload.result and repeated.failure_reason == payload.failure_reason:
                notice = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment_id))
                return {"payment": _get_payment_or_404(db, payment_id), "attempt_no": repeated.attempt_no, "notification_status": notice.status if notice else None}
            raise HTTPException(409, "Payment attempt conflicts with another request") from exc
        _notify_booking(payment, notification, db)
        db.refresh(notification)
        return {"payment": payment, "attempt_no": attempt_no, "notification_status": notification.status}
    now = utcnow()
    payment.status = "SUCCESS"
    payment.paid_at = now
    notification = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment.id).with_for_update())
    if notification is None:
        notification = PaymentNotification(payment=payment, status="PENDING", attempts=0)
        db.add(notification)
    else:
        notification.status = "PENDING"
        notification.last_error = None
    try:
        db.commit()
        db.refresh(payment)
        db.refresh(notification)
    except IntegrityError as exc:
        db.rollback()
        repeated = db.scalar(select(PaymentAttempt).where(PaymentAttempt.idempotency_key == idempotency_key))
        if repeated and repeated.payment_id == payment_id and repeated.result == payload.result and repeated.failure_reason == payload.failure_reason:
            notice = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment_id))
            return {"payment": _get_payment_or_404(db, payment_id), "attempt_no": repeated.attempt_no, "notification_status": notice.status if notice else None}
        raise HTTPException(409, "Payment attempt conflicts with another request") from exc
    _notify_booking(payment, notification, db)
    db.refresh(notification)
    return {"payment": payment, "attempt_no": attempt_no, "notification_status": notification.status}


@router.post("/api/v1/payments/{payment_id}/vnpay/create-url", response_model=VnpayUrlResult, tags=["payments", "vnpay"])
def create_vnpay_url(payment_id: int, request: Request, idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100), principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "CUSTOMER":
        raise HTTPException(403, "Customers only")
    settings = get_settings()
    if not credentials_ready(settings):
        raise HTTPException(503, "VNPay Sandbox credentials and callback URLs are not configured")
    payment = db.scalar(select(Payment).where(Payment.id == payment_id).with_for_update())
    if payment is None:
        raise HTTPException(404, "Payment not found")
    if payment.customer_id is None or payment.customer_id != principal.user_id:
        raise HTTPException(403, "Not allowed to access this payment")
    if payment.method != "VNPAY":
        raise HTTPException(409, "VNPay URL is available only for VNPAY payments")
    previous = db.scalar(select(PaymentAttempt).where(PaymentAttempt.idempotency_key == idempotency_key))
    if previous:
        if previous.payment_id != payment.id or not previous.gateway_txn_ref:
            raise HTTPException(409, "Idempotency key was already used for a different request")
        booking_gateway.set_payment_handoff(payment.booking_id, True)
        return {"payment_id": payment.id, "attempt_no": previous.attempt_no, "txn_ref": previous.gateway_txn_ref,
                "payment_url": _vnpay_url(payment, previous, request), "status": previous.result}
    if payment.status == "SUCCESS":
        raise HTTPException(409, "Successful payment cannot be retried")
    context = booking_gateway.payment_context(payment.booking_id)
    if context.get("status") != "PENDING_PAYMENT" or int(context.get("customer_id", -1)) != principal.user_id:
        raise HTTPException(409, "Booking is no longer eligible for payment")
    if context.get("total_amount") != payment.amount:
        raise HTTPException(409, "Booking amount changed after payment initiation")
    pending_attempt = db.scalar(select(PaymentAttempt).where(PaymentAttempt.payment_id == payment.id, PaymentAttempt.result == "PENDING").order_by(PaymentAttempt.attempt_no.desc()).with_for_update())
    if pending_attempt:
        # Reuse the outstanding transaction after the customer closes the VNPay tab.
        booking_gateway.set_payment_handoff(payment.booking_id, True)
        return {"payment_id": payment.id, "attempt_no": pending_attempt.attempt_no,
                "txn_ref": pending_attempt.gateway_txn_ref,
                "payment_url": _vnpay_url(payment, pending_attempt, request), "status": pending_attempt.result}
    amount_to_vnp(payment.amount)
    latest_no = db.scalar(select(PaymentAttempt.attempt_no).where(PaymentAttempt.payment_id == payment.id).order_by(PaymentAttempt.attempt_no.desc()).limit(1)) or 0
    attempt_no = latest_no + 1
    txn_ref = f"{payment.payment_code}-{attempt_no}-{token_hex(5).upper()}"
    attempt = PaymentAttempt(payment_id=payment.id, attempt_no=attempt_no, idempotency_key=idempotency_key,
                             result="PENDING", gateway_txn_ref=txn_ref, attempted_at=utcnow())
    payment.status = "PENDING"
    db.add(attempt)
    try:
        db.commit()
        db.refresh(attempt)
        db.refresh(payment)
    except IntegrityError as exc:
        db.rollback()
        previous = db.scalar(select(PaymentAttempt).where(PaymentAttempt.idempotency_key == idempotency_key))
        if previous and previous.payment_id == payment.id and previous.gateway_txn_ref:
            current = _get_payment_or_404(db, payment.id)
            return {"payment_id": current.id, "attempt_no": previous.attempt_no, "txn_ref": previous.gateway_txn_ref,
                    "payment_url": _vnpay_url(current, previous, request), "status": previous.result}
        raise HTTPException(409, "VNPay attempt conflicts with another request") from exc
    booking_gateway.set_payment_handoff(payment.booking_id, True)
    return {"payment_id": payment.id, "attempt_no": attempt.attempt_no, "txn_ref": txn_ref,
            "payment_url": _vnpay_url(payment, attempt, request), "status": attempt.result}


@router.get("/api/v1/payments/vnpay/return", tags=["vnpay"])
def vnpay_return(request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    params = dict(request.query_params)
    if not credentials_ready(settings) or not verify_signature(params, settings.vnpay_hash_secret):
        raise HTTPException(400, "Invalid VNPay return signature")
    if params.get("vnp_TmnCode") != settings.vnpay_tmn_code:
        raise HTTPException(400, "Invalid VNPay merchant")
    txn_ref = params.get("vnp_TxnRef")
    if not txn_ref:
        raise HTTPException(404, "VNPay transaction not found")
    attempt = db.scalar(select(PaymentAttempt).where(PaymentAttempt.gateway_txn_ref == txn_ref))
    if attempt is None:
        raise HTTPException(404, "VNPay transaction not found")
    payment = db.get(Payment, attempt.payment_id)
    if payment is None:
        raise HTTPException(404, "Payment not found")
    try:
        if int(params.get("vnp_Amount", "")) != amount_to_vnp(payment.amount):
            raise HTTPException(400, "VNPay return amount mismatch")
    except ValueError:
        raise HTTPException(400, "Invalid VNPay return amount") from None
    # Browser return is display-only. Its query values never update payment state.
    if settings.vnpay_frontend_return_url:
        target = urlsplit(settings.vnpay_frontend_return_url)
        query = dict(parse_qsl(target.query, keep_blank_values=True))
        query.update({"booking_id": str(payment.booking_id), "vnpay_return": "1"})
        frontend_url = urlunsplit((target.scheme, target.netloc, target.path, urlencode(query), ""))
        return RedirectResponse(frontend_url, status_code=303)
    return {"payment_id": payment.id, "payment_status": payment.status, "gateway_response_code": params.get("vnp_ResponseCode")}


@router.get("/api/v1/payments/vnpay/ipn", tags=["vnpay"])
def vnpay_ipn(request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    params = dict(request.query_params)

    def reply(code: str, message: str):
        return JSONResponse({"RspCode": code, "Message": message})

    if not credentials_ready(settings):
        return reply("99", "VNPay is not configured")
    if not verify_signature(params, settings.vnpay_hash_secret):
        return reply("97", "Invalid signature")
    if params.get("vnp_TmnCode") != settings.vnpay_tmn_code:
        return reply("97", "Invalid merchant")
    txn_ref = params.get("vnp_TxnRef")
    if not txn_ref:
        return reply("01", "Order not found")
    attempt = db.scalar(select(PaymentAttempt).where(PaymentAttempt.gateway_txn_ref == txn_ref).with_for_update())
    if attempt is None:
        return reply("01", "Order not found")
    payment = db.scalar(select(Payment).where(Payment.id == attempt.payment_id).with_for_update())
    if payment is None:
        return reply("01", "Order not found")
    if payment.method != "VNPAY":
        return reply("01", "Order not found")
    try:
        if int(params.get("vnp_Amount", "")) != amount_to_vnp(payment.amount):
            return reply("04", "Invalid amount")
    except (ValueError, HTTPException):
        return reply("04", "Invalid amount")
    if payment.status == "SUCCESS" or attempt.result in {"SUCCESS", "FAILED"}:
        return reply("02", "Order already confirmed")
    response_code = params.get("vnp_ResponseCode", "")
    transaction_status = params.get("vnp_TransactionStatus", "")
    if not response_code or not transaction_status:
        return reply("99", "Missing transaction result")
    attempt.gateway_transaction_no = params.get("vnp_TransactionNo")
    attempt.gateway_response_code = response_code
    attempt.gateway_transaction_status = transaction_status
    if params.get("vnp_PayDate"):
        try:
            attempt.gateway_paid_at = datetime.strptime(params["vnp_PayDate"], "%Y%m%d%H%M%S").replace(tzinfo=VNPAY_TZ).astimezone(timezone.utc).replace(tzinfo=None)
        except ValueError:
            return reply("99", "Invalid payment date")
    notification_to_notify: PaymentNotification | None = None
    if response_code == "00" and transaction_status == "00":
        attempt.result = "SUCCESS"
        payment.status = "SUCCESS"
        payment.paid_at = attempt.gateway_paid_at or utcnow()
        notification = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment.id).with_for_update())
        if notification is None:
            notification = PaymentNotification(payment=payment, status="PENDING", attempts=0)
            db.add(notification)
        notification_to_notify = notification
    else:
        attempt.result = "FAILED"
        attempt.failure_reason = f"VNPay response={response_code}, status={transaction_status}"[:255]
        payment.status = "FAILED"
        notification = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment.id).with_for_update())
        if notification is None:
            notification = PaymentNotification(payment=payment, status="PENDING", attempts=0)
            db.add(notification)
        notification_to_notify = notification
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return reply("99", "Unable to persist transaction result")
    if notification_to_notify is not None:
        _notify_booking(payment, notification_to_notify, db)
    return reply("00", "Confirm Success")


@router.get("/api/v1/payments/{payment_id}", response_model=PaymentRead, tags=["payments"])
def get_payment(payment_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    payment = _get_payment_or_404(db, payment_id)
    if principal.role != "ADMIN" and not (principal.role == "CUSTOMER" and payment.customer_id == principal.user_id):
        raise HTTPException(403, "Not allowed to access this payment")
    return payment


@router.get("/api/v1/payments/by-booking/{booking_id}", response_model=PaymentByBookingRead, tags=["payments"])
def get_payment_by_booking(booking_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "CUSTOMER":
        raise HTTPException(403, "Customers only")
    payment = db.scalar(select(Payment).where(Payment.booking_id == booking_id))
    if not payment:
        raise HTTPException(404, "Payment not found")
    if payment.customer_id != principal.user_id:
        raise HTTPException(404, "Payment not found")
    return payment


@router.get("/api/v1/admin/payments", response_model=list[PaymentRead], tags=["payments"])
def admin_payments(principal: Principal = Depends(current_principal), db: Session = Depends(get_db),
                   offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
                   booking_id: int | None = Query(None, gt=0),
                   date_from: date | None = None, date_to: date | None = None):
    if principal.role != "ADMIN":
        raise HTTPException(403, "Admins only")
    if date_from and date_to and date_to < date_from:
        raise HTTPException(422, "date_to must not be earlier than date_from")
    # Keep offset pagination stable when records share the same creation time.
    query = select(Payment)
    if booking_id is not None:
        query = query.where(Payment.booking_id == booking_id)
    start, end = _paid_at_bounds(date_from, date_to)
    if start:
        query = query.where(Payment.paid_at >= start)
    if end:
        query = query.where(Payment.paid_at < end)
    return list(db.scalars(query.order_by(Payment.created_at.desc(), Payment.id.desc()).offset(offset).limit(limit)))


@router.get("/api/v1/payments/owner/list", response_model=list[PaymentRead], tags=["payments"])
def owner_payment_list(principal: Principal = Depends(current_principal), db: Session = Depends(get_db),
                       venue_id: int = Query(gt=0), offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
                       date_from: date | None = None, date_to: date | None = None,
                       status: str | None = Query(None, pattern="^(PENDING|SUCCESS|FAILED)$")):
    if principal.role != "OWNER":
        raise HTTPException(403, "Owners only")
    if date_from and date_to and date_to < date_from:
        raise HTTPException(422, "date_to must not be earlier than date_from")
    booking_ids = booking_gateway.owner_booking_ids(principal.user_id, venue_id)
    if not booking_ids:
        return []
    query = select(Payment).where(Payment.booking_id.in_(booking_ids))
    if status:
        query = query.where(Payment.status == status)
    start, end = _paid_at_bounds(date_from, date_to)
    if start:
        query = query.where(Payment.paid_at >= start)
    if end:
        query = query.where(Payment.paid_at < end)
    return list(db.scalars(query.order_by(Payment.created_at.desc(), Payment.id.desc()).offset(offset).limit(limit)))


@router.get("/api/v1/payments/owner/revenue", tags=["payments"])
def owner_payment_revenue(venue_id: int = Query(gt=0), date_from: date | None = None, date_to: date | None = None,
                          principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "OWNER":
        raise HTTPException(403, "Owners only")
    if date_from and date_to and date_to < date_from:
        raise HTTPException(422, "date_to must not be earlier than date_from")
    booking_ids = booking_gateway.owner_booking_ids(principal.user_id, venue_id)
    query = select(func.count(Payment.id), func.coalesce(func.sum(Payment.amount), 0)).where(
        Payment.booking_id.in_(booking_ids), Payment.status == "SUCCESS", Payment.paid_at.is_not(None)
    )
    start, end = _paid_at_bounds(date_from, date_to)
    if start:
        query = query.where(Payment.paid_at >= start)
    if end:
        query = query.where(Payment.paid_at < end)
    count, total = db.execute(query).one()
    return {"venue_id": venue_id, "date_from": date_from, "date_to": date_to,
            "successful_payment_count": count, "total_revenue": total, "currency": "VND"}


@router.get("/api/v1/payments/owner/by-booking/{booking_id}", response_model=PaymentRead, tags=["payments"])
def owner_payment_by_booking(booking_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if principal.role != "OWNER":
        raise HTTPException(403, "Owners only")
    booking_gateway.owner_booking_access(booking_id, principal.user_id)
    payment = db.scalar(select(Payment).where(Payment.booking_id == booking_id))
    if payment is None:
        raise HTTPException(404, "Payment not found")
    return payment


@router.post("/internal/payments/{payment_id}/notify-booking", dependencies=[Depends(require_internal)], tags=["internal"])
def retry_booking_notification(payment_id: int, db: Session = Depends(get_db)):
    payment = db.get(Payment, payment_id)
    if payment is None or payment.status not in {"SUCCESS", "FAILED"}:
        raise HTTPException(404, "Final payment not found")
    notification = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == payment.id).with_for_update())
    if not notification:
        raise HTTPException(409, "Payment notification outbox record is missing")
    if notification.status != "SENT":
        _notify_booking(payment, notification, db)
    db.refresh(notification)
    return {"payment_id": payment.id, "notification_status": notification.status, "attempts": notification.attempts}


@router.post("/internal/payments/walk-in", response_model=WalkInPaymentResult, dependencies=[Depends(require_internal)], tags=["internal"])
def create_walk_in_payment(
    payload: WalkInPaymentCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    db: Session = Depends(get_db),
):
    prior_key = db.scalar(select(Payment).where(Payment.idempotency_key == idempotency_key).with_for_update())
    if prior_key:
        if (prior_key.booking_id != payload.booking_id or prior_key.owner_id != payload.owner_id
                or prior_key.method != payload.method or prior_key.customer_id is not None):
            raise HTTPException(409, "Idempotency key was already used with a different request")
        notice = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == prior_key.id).with_for_update())
        if prior_key.status != "SUCCESS" or notice is None:
            raise HTTPException(409, "Walk-in payment is not in a replayable state")
        if notice.status != "SENT":
            _notify_booking(prior_key, notice, db)
        db.refresh(notice)
        return {"payment": prior_key, "notification_status": notice.status}

    existing_booking = db.scalar(select(Payment).where(Payment.booking_id == payload.booking_id).with_for_update())
    if existing_booking:
        if (existing_booking.customer_id is None and existing_booking.owner_id == payload.owner_id
                and existing_booking.method == payload.method and existing_booking.status == "SUCCESS"):
            notice = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == existing_booking.id).with_for_update())
            if notice and notice.status != "SENT":
                _notify_booking(existing_booking, notice, db)
                db.refresh(notice)
            return {"payment": existing_booking, "notification_status": notice.status if notice else "PENDING"}
        raise HTTPException(409, "A payment already exists for this booking")

    context = booking_gateway.walk_in_payment_context(payload.booking_id, payload.owner_id)
    if context.get("status") != "PENDING_PAYMENT":
        raise HTTPException(409, "Walk-in booking is not eligible for payment")
    amount = context.get("total_amount")
    if amount is None or amount < 0:
        raise HTTPException(502, "Booking Service returned an invalid payment amount")
    payment = Payment(
        payment_code=f"PY-{token_hex(8).upper()}", booking_id=payload.booking_id,
        customer_id=None, owner_id=payload.owner_id, amount=amount, method=payload.method,
        status="SUCCESS", idempotency_key=idempotency_key, paid_at=utcnow(),
    )
    attempt = PaymentAttempt(
        payment=payment, attempt_no=1, idempotency_key=f"{idempotency_key}:offline",
        result="SUCCESS", attempted_at=utcnow(),
    )
    notification = PaymentNotification(payment=payment, status="PENDING", attempts=0)
    db.add_all([payment, attempt, notification])
    try:
        db.commit()
        db.refresh(payment)
        db.refresh(notification)
    except (IntegrityError, OperationalError) as exc:
        db.rollback()
        replay = db.scalar(select(Payment).where(Payment.idempotency_key == idempotency_key))
        if (replay and replay.booking_id == payload.booking_id and replay.owner_id == payload.owner_id
                and replay.method == payload.method and replay.status == "SUCCESS"):
            notice = db.scalar(select(PaymentNotification).where(PaymentNotification.payment_id == replay.id))
            return {"payment": replay, "notification_status": notice.status if notice else "PENDING"}
        if isinstance(exc, OperationalError):
            raise HTTPException(503, "Payment database is temporarily unavailable") from exc
        raise HTTPException(409, "Walk-in payment conflicts with an existing payment") from exc
    _notify_booking(payment, notification, db)
    db.refresh(notification)
    return {"payment": payment, "notification_status": notification.status}
