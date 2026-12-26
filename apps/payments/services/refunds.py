"""Refund request and approval services."""
from datetime import timedelta
from decimal import Decimal

from django.db import connection, transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.permissions import is_platform_admin
from apps.audit.services.audit import log_action
from apps.orders.models import OrderStatus
from apps.orders.services.orders import money
from apps.notifications.models import NotificationType
from apps.notifications.services.notifications import notify_user
from apps.ticketing.services.ticketing import (
    RESERVATION_HOLD_MINUTES,
    expire_due_reservations,
)
from apps.ticketing.services.tickets import cancel_tickets_for_order
from apps.ticketing.models import (
    ReservationStatus,
    SessionSeatAllocation,
)

from ..models import Payment, PaymentStatus, Refund, RefundStatus
from ..providers.registry import get_provider
from .payments import SAFE_PAYLOAD_KEYS, assert_can_manage_payment


def _lock_payment(payment):
    qs = Payment.objects.select_related("order", "order__reservation").filter(pk=payment.pk)
    if connection.features.has_select_for_update:
        # Only lock the Payment row; the nullable reservation join cannot be
        # included in FOR UPDATE on PostgreSQL.
        qs = qs.select_for_update(of=("self",))
    return qs.get()


def _refundable_amount(payment):
    used = Refund.objects.filter(
        payment=payment, status__in=[RefundStatus.REQUESTED, RefundStatus.COMPLETED]
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    return money(payment.amount - used)


@transaction.atomic
def request_refund(*, actor, payment, amount, reason=""):
    """Create a refund request without contacting the gateway."""
    payment = _lock_payment(payment)
    assert_can_manage_payment(actor, payment)
    if payment.status not in {
        PaymentStatus.SUCCESS,
        PaymentStatus.PARTIALLY_REFUNDED,
    }:
        raise ValidationError("فقط پرداخت‌های موفق قابل بازگشت وجه‌اند.")

    amount = money(amount)
    refundable = _refundable_amount(payment)
    if amount <= 0:
        raise ValidationError("مبلغ بازگشت وجه باید مثبت باشد.")
    if amount > refundable:
        raise ValidationError(f"مبلغ بازگشت وجه نمی‌تواند از {refundable} بیشتر باشد.")

    refund = Refund.objects.create(
        payment=payment,
        amount=amount,
        reason=reason or "",
        status=RefundStatus.REQUESTED,
        requested_by=actor,
    )
    log_action(
        actor=actor,
        action="refund.requested",
        obj=refund,
        changes={"payment": str(payment.id), "amount": str(amount)},
    )
    return refund


@transaction.atomic
def complete_refund(*, actor, refund):
    """Approve a refund and call the gateway exactly once."""
    if not is_platform_admin(actor):
        raise PermissionDenied("فقط مدیران پلتفرم می‌توانند بازگشت وجه را تأیید کنند.")

    refund_qs = Refund.objects.select_related("payment")
    if connection.features.has_select_for_update:
        refund_qs = refund_qs.select_for_update()
    refund = refund_qs.get(pk=refund.pk)
    if refund.status != RefundStatus.REQUESTED:
        raise ValidationError("این بازگشت وجه قبلاً پردازش شده است.")

    payment = _lock_payment(refund.payment)
    provider = get_provider(payment.provider)
    result = provider.refund(
        payment=payment,
        amount=refund.amount,
        reason=refund.reason,
        idempotency_key=str(refund.id),
    )
    refund.provider_refund_id = result.get("provider_refund_id")

    result_status = str(result.get("status") or "").upper()
    if result_status in {"FAILED", "FAILURE", "CANCELLED", "CANCELED"}:
        refund.status = RefundStatus.FAILED
        refund.save(update_fields=["status", "provider_refund_id", "updated_at"])
        log_action(actor=actor, action="refund.failed", obj=refund)
        return refund
    if result_status not in {"SUCCESS", "COMPLETED", "SUCCEEDED"}:
        # Pending gateway results must not release inventory or mark money back.
        refund.save(update_fields=["provider_refund_id", "updated_at"])
        return refund

    refund.status = RefundStatus.COMPLETED
    refund.save(update_fields=["status", "provider_refund_id", "updated_at"])

    paid_total = Payment.objects.filter(
        order=payment.order,
        status__in=[
            PaymentStatus.SUCCESS,
            PaymentStatus.PARTIALLY_REFUNDED,
            PaymentStatus.REFUNDED,
        ],
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    refunded_total = Refund.objects.filter(
        payment__order=payment.order, status=RefundStatus.COMPLETED
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    fully_refunded = money(refunded_total) >= money(paid_total)

    payment.status = (
        PaymentStatus.REFUNDED if fully_refunded else PaymentStatus.PARTIALLY_REFUNDED
    )
    response = dict(payment.gateway_response or {})
    response.update({key: result[key] for key in SAFE_PAYLOAD_KEYS if key in result})
    response["provider_refund_id"] = refund.provider_refund_id
    payment.gateway_response = response
    payment.save(update_fields=["status", "gateway_response", "updated_at"])

    order = payment.order
    order.status = OrderStatus.REFUNDED if fully_refunded else OrderStatus.PARTIALLY_REFUNDED
    order.save(update_fields=["status", "updated_at"])

    if fully_refunded and order.reservation is not None:
        reservation = order.reservation
        if reservation.status == ReservationStatus.CONFIRMED:
            reservation.status = ReservationStatus.CANCELLED
            reservation.save(update_fields=["status", "updated_at"])
        SessionSeatAllocation.objects.filter(
            reservation=reservation
        ).delete()

    if fully_refunded:
        cancel_tickets_for_order(order=order, refunded=True)

    log_action(
        actor=actor,
        action="refund.completed",
        obj=refund,
        changes={"payment": str(payment.id), "amount": str(refund.amount)},
    )
    notify_user(
        user=order.user,
        notification_type=NotificationType.REFUND_PROCESSED,
        title="بازگشت وجه انجام شد",
        message=f"مبلغ {refund.amount} {payment.currency} برای سفارش {order.order_number} بازگشت وجه شد.",
    )
    return refund


@transaction.atomic
def reconcile_stale_payments(*, now=None):
    """Cancel unconfirmed attempts whose reservation hold has expired."""
    now = now or timezone.now()
    expire_due_reservations(now=now)
    stale = (
        Payment.objects.select_related("order")
        .filter(
            status__in=[PaymentStatus.INITIATED, PaymentStatus.PENDING],
            created_at__lte=now - timedelta(minutes=RESERVATION_HOLD_MINUTES),
            order__reservation__status__in=[
                ReservationStatus.EXPIRED,
                ReservationStatus.CANCELLED,
            ],
        )
    )
    count = 0
    for payment in stale:
        payment.status = PaymentStatus.CANCELLED
        payment.save(update_fields=["status", "updated_at"])
        order = payment.order
        if order.status in {
            OrderStatus.PENDING,
            OrderStatus.AWAITING_PAYMENT,
            OrderStatus.FAILED,
        }:
            order.status = OrderStatus.EXPIRED
            order.save(update_fields=["status", "updated_at"])
            log_action(
                actor=None,
                action="order.expired",
                obj=order,
                changes={"payment": str(payment.id)},
            )
        count += 1
    return count
