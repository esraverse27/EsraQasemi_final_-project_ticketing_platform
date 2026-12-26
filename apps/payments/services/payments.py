"""Payment initiation, verified callbacks, refunds, and reconciliation."""
import json
import uuid
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, connection, transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.permissions import is_platform_admin
from apps.audit.services.audit import log_action
from apps.orders.models import OrderStatus
from apps.orders.services.orders import money
from apps.notifications.models import NotificationType
from apps.notifications.services.notifications import notify_user
from apps.ticketing.models import (
    ReservationStatus,
    SessionSeatAllocation,
    SessionSeatAllocationStatus,
    TicketReservation,
)
from apps.ticketing.services.ticketing import RESERVATION_HOLD_MINUTES, expire_due_reservations
from apps.ticketing.services.tickets import issue_tickets_for_order

from ..models import (
    Payment,
    PaymentEvent,
    PaymentStatus,
    Refund,
    RefundStatus,
)
from ..providers.registry import get_provider

# Gateway payloads are not stored verbatim; only fields needed for auditing.
SAFE_PAYLOAD_KEYS = (
    "event_id",
    "type",
    "status",
    "amount",
    "currency",
    "provider_transaction_id",
)

_SUCCESS_RAW = {"SUCCESS", "SUCCEEDED", "PAID"}
_FAILED_RAW = {"FAILED", "FAILURE"}
_CANCELLED_RAW = {"CANCELLED", "CANCELED"}
_PENDING_RAW = {"PENDING", "INITIATED"}


def assert_can_manage_payment(actor, payment):
    """Only the order owner or a platform admin may act on a payment."""
    if not actor or not actor.is_authenticated:
        raise PermissionDenied("احراز هویت الزامی است.")
    if not is_platform_admin(actor) and payment.order.user_id != actor.id:
        raise PermissionDenied("شما نمی‌توانید این پرداخت را مدیریت کنید.")


def _safe_payload(payload, payment):
    safe = {key: payload[key] for key in SAFE_PAYLOAD_KEYS if key in payload}
    if payment.gateway_response:
        merged = dict(payment.gateway_response)
        merged.update(safe)
        return merged
    return safe


@transaction.atomic
def initiate_payment(*, actor, order, idempotency_key=None):
    """Create a payment attempt for an unpaid order."""
    if not actor or not actor.is_authenticated:
        raise PermissionDenied("احراز هویت الزامی است.")
    if not is_platform_admin(actor) and order.user_id != actor.id:
        raise PermissionDenied("شما نمی‌توانید این سفارش را پرداخت کنید.")

    # Resolve a replayed key before current-state guards so a client retry
    # after payment still receives the original attempt instead of an error.
    key = str(idempotency_key or uuid.uuid4().hex)[:64]
    existing = Payment.objects.filter(idempotency_key=key).first()
    if existing is not None:
        if existing.order_id != order.id:
            raise ValidationError("این کلید یکتایی (idempotency) قبلاً استفاده شده است.")
        return existing

    if order.status not in {OrderStatus.AWAITING_PAYMENT, OrderStatus.FAILED}:
        raise ValidationError("این سفارش نمی‌تواند پرداخت جدیدی بپذیرد.")
    if order.reservation is None:
        raise ValidationError("این سفارش رزروی برای پرداخت ندارد.")
    if order.reservation.status != ReservationStatus.ACTIVE:
        raise ValidationError("رزرو دیگر فعال نیست.")
    if order.reservation.expires_at <= timezone.now():
        raise ValidationError("رزرو منقضی شده است.")

    provider = get_provider()
    try:
        payment = Payment.objects.create(
            order=order,
            provider=provider.code,
            amount=order.total_amount,
            currency=order.currency,
            status=PaymentStatus.INITIATED,
            idempotency_key=key,
        )
    except IntegrityError as exc:
        raise ValidationError("این کلید یکتایی (idempotency) قبلاً استفاده شده است.") from exc
    result = provider.create_payment(order=order, payment=payment)
    payment.provider_transaction_id = result.get("provider_transaction_id")
    payment.status = result.get("status", PaymentStatus.PENDING)
    payment.gateway_response = result
    payment.save(
        update_fields=[
            "provider_transaction_id",
            "status",
            "gateway_response",
            "updated_at",
        ]
    )
    log_action(
        actor=actor,
        action="payment.initiated",
        obj=payment,
        changes={"order": order.order_number, "provider": provider.code},
    )
    return payment


def _normalize_status(payload):
    raw = str(payload.get("status") or "").upper()
    if not raw:
        event_type = str(payload.get("type") or "").lower()
        if event_type.endswith(("succeeded", "success")):
            raw = "SUCCESS"
        elif event_type.endswith("failed"):
            raw = "FAILED"
        elif event_type.endswith(("cancelled", "canceled")):
            raw = "CANCELLED"
        elif event_type.endswith("pending"):
            raw = "PENDING"
    if raw in _SUCCESS_RAW:
        return PaymentStatus.SUCCESS
    if raw in _FAILED_RAW:
        return PaymentStatus.FAILED
    if raw in _CANCELLED_RAW:
        return PaymentStatus.CANCELLED
    if raw in _PENDING_RAW:
        return PaymentStatus.PENDING
    raise ValidationError(f"وضعیت پرداخت پشتیبانی‌نشده: {raw or 'missing'}.")


def _find_payment(*, provider_code, payload):
    qs = Payment.objects.select_related(
        "order", "order__reservation", "order__reservation__session"
    ).filter(provider=provider_code)
    try:
        if payload.get("payment_id"):
            qs = qs.filter(id=payload["payment_id"])
        elif payload.get("idempotency_key"):
            qs = qs.filter(idempotency_key=payload["idempotency_key"])
        elif payload.get("provider_transaction_id"):
            qs = qs.filter(provider_transaction_id=payload["provider_transaction_id"])
        else:
            raise ValidationError("فراخوان بازگشت، پرداختی را مشخص نمی‌کند.")
        payment = qs.get()
    except Payment.DoesNotExist as exc:
        raise ValidationError("پرداخت مربوط به این فراخوان یافت نشد.") from exc
    except (ValueError, TypeError) as exc:
        raise ValidationError("شناسه پرداخت در فراخوان نامعتبر است.") from exc
    return payment


def _lock_payment(payment):
    qs = Payment.objects.select_related("order", "order__reservation").filter(pk=payment.pk)
    if connection.features.has_select_for_update:
        # Only lock the Payment row. The nullable reservation join cannot be
        # locked with FOR UPDATE on PostgreSQL.
        qs = qs.select_for_update(of=("self",))
    return qs.get()


def _lock_reservation(reservation):
    if reservation is None:
        return None
    qs = TicketReservation.objects.filter(pk=reservation.pk)
    if connection.features.has_select_for_update:
        qs = qs.select_for_update()
    return qs.get()


def _verify_amount_and_currency(*, payment, payload):
    try:
        amount = money(Decimal(str(payload.get("amount"))))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError("مبلغ در فراخوان نامعتبر است.") from exc
    if amount <= 0 or amount != money(payment.amount) or amount != money(payment.order.total_amount):
        raise ValidationError("مبلغ فراخوان با مبلغ کل سفارش مطابقت ندارد.")
    currency = str(payload.get("currency") or "").upper()
    if not currency or currency != payment.currency.upper() or currency != payment.order.currency.upper():
        raise ValidationError("ارز فراخوان با ارز سفارش مطابقت ندارد.")


def _mark_paid(*, payment, payload, now, reservation):
    if payment.status not in {
        PaymentStatus.SUCCESS,
        PaymentStatus.REFUNDED,
        PaymentStatus.PARTIALLY_REFUNDED,
    }:
        payment.status = PaymentStatus.SUCCESS
        payment.paid_at = now
        payment.gateway_response = _safe_payload(payload, payment)
        payment.save(
            update_fields=["status", "paid_at", "gateway_response", "updated_at"]
        )

    order = payment.order
    if reservation is not None and reservation.status not in {
        ReservationStatus.ACTIVE,
        ReservationStatus.CONFIRMED,
    }:
        # Money arrived after the hold was released. Do not mark the order as
        # paid or consume inventory; an admin can refund the captured payment.
        response = dict(payment.gateway_response or {})
        response["late_confirmation"] = True
        payment.gateway_response = response
        payment.save(update_fields=["gateway_response", "updated_at"])
        if order.status not in {
            OrderStatus.REFUNDED,
            OrderStatus.PARTIALLY_REFUNDED,
        }:
            order.status = OrderStatus.FAILED
            order.save(update_fields=["status", "updated_at"])
        log_action(
            actor=None,
            action="payment.late_confirmation",
            obj=payment,
            changes={"order": order.order_number, "reservation_status": reservation.status},
        )
        return

    if order.status not in {
        OrderStatus.PAID,
        OrderStatus.REFUNDED,
        OrderStatus.PARTIALLY_REFUNDED,
    }:
        order.status = OrderStatus.PAID
        order.paid_at = order.paid_at or now
        order.save(update_fields=["status", "paid_at", "updated_at"])

    if reservation is not None and reservation.status == ReservationStatus.ACTIVE:
        reservation.status = ReservationStatus.CONFIRMED
        reservation.save(update_fields=["status", "updated_at"])
        SessionSeatAllocation.objects.filter(
            reservation=reservation, status=SessionSeatAllocationStatus.HELD
        ).update(status=SessionSeatAllocationStatus.SOLD)

    log_action(
        actor=None,
        action="payment.succeeded",
        obj=payment,
        changes={"order": order.order_number, "amount": str(payment.amount)},
    )
    if order.status in {OrderStatus.PAID, OrderStatus.PARTIALLY_REFUNDED, OrderStatus.REFUNDED}:
        issue_tickets_for_order(order=order)
    notify_user(
        user=order.user,
        notification_type=NotificationType.PAYMENT_SUCCESS,
        title="پرداخت تأیید شد",
        message=f"پرداخت سفارش {order.order_number} تأیید شد.",
    )


def _mark_unsuccessful(*, payment, payload, event_status):
    if payment.status in {
        PaymentStatus.SUCCESS,
        PaymentStatus.REFUNDED,
        PaymentStatus.PARTIALLY_REFUNDED,
    }:
        # A later failure notification must not reverse confirmed money.
        return
    payment.status = event_status
    payment.gateway_response = _safe_payload(payload, payment)
    payment.save(update_fields=["status", "gateway_response", "updated_at"])

    if event_status == PaymentStatus.PENDING:
        return

    order = payment.order
    has_success = Payment.objects.filter(
        order=order,
        status__in=[
            PaymentStatus.SUCCESS,
            PaymentStatus.REFUNDED,
            PaymentStatus.PARTIALLY_REFUNDED,
        ],
    ).exists()
    if not has_success and order.status in {
        OrderStatus.PENDING,
        OrderStatus.AWAITING_PAYMENT,
        OrderStatus.FAILED,
    }:
        order.status = OrderStatus.FAILED
        order.save(update_fields=["status", "updated_at"])
    log_action(actor=None, action="payment.unsuccessful", obj=payment, changes={"status": event_status})
    notify_user(
        user=order.user,
        notification_type=NotificationType.PAYMENT_FAILURE,
        title="پرداخت ناموفق بود",
        message=f"پرداخت سفارش {order.order_number} تکمیل نشد.",
    )


@transaction.atomic
def handle_payment_webhook(*, provider_code, raw_body, signature, secret):
    """Verify and process a gateway callback exactly once."""
    provider = get_provider(provider_code)
    provider.verify_signature(raw_body=raw_body, signature=signature, secret=secret)
    try:
        payload = json.loads(raw_body.decode("utf-8") if isinstance(raw_body, bytes) else raw_body)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValidationError("بدنه فراخوان باید JSON معتبر باشد.") from exc
    if not isinstance(payload, dict):
        raise ValidationError("بدنه فراخوان باید یک شیء JSON باشد.")

    event_id = str(payload.get("event_id") or "").strip()
    if not event_id:
        raise ValidationError("تعیین event_id در فراخوان الزامی است.")
    # Prefix with the provider so two gateways cannot collide on the same id.
    stored_event_id = f"{provider_code.upper()}:{event_id}"
    existing = PaymentEvent.objects.select_related("payment").filter(
        provider_event_id=stored_event_id
    ).first()
    if existing is not None:
        return {"payment": existing.payment, "duplicate": True, "status": existing.status}

    event_status = _normalize_status(payload)
    payment = _lock_payment(_find_payment(provider_code=provider_code, payload=payload))
    reservation = _lock_reservation(payment.order.reservation)
    _verify_amount_and_currency(payment=payment, payload=payload)

    try:
        with transaction.atomic():
            event = PaymentEvent.objects.create(
                payment=payment,
                provider_event_id=stored_event_id,
                event_type=str(payload.get("type") or ""),
                status=event_status,
                payload={key: payload[key] for key in SAFE_PAYLOAD_KEYS if key in payload},
            )
    except IntegrityError:
        existing = PaymentEvent.objects.select_related("payment").get(
            provider_event_id=stored_event_id
        )
        return {"payment": existing.payment, "duplicate": True, "status": existing.status}

    if event_status == PaymentStatus.SUCCESS:
        _mark_paid(
            payment=payment,
            payload=payload,
            now=timezone.now(),
            reservation=reservation,
        )
    elif event_status == PaymentStatus.PENDING:
        _mark_unsuccessful(payment=payment, payload=payload, event_status=PaymentStatus.PENDING)
    else:
        _mark_unsuccessful(payment=payment, payload=payload, event_status=event_status)

    return {"payment": payment, "duplicate": False, "status": event.status}
