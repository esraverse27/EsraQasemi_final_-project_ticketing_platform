"""Order creation and pricing services."""
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4

from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.permissions import is_platform_admin
from apps.audit.services.audit import log_action
from apps.events.models import SessionStatus
from apps.ticketing.models import ReservationStatus, TicketReservation

from ..models import Order, OrderItem, OrderStatus


MONEY_QUANTUM = Decimal("0.01")


def money(value):
    """Quantize a Decimal to currency precision."""
    return Decimal(value).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def generate_order_number():
    now = datetime.now(dt_timezone.utc)
    return f"ORD-{now:%Y%m%d}-{uuid4().hex[:10].upper()}"


def calculate_totals(items):
    """
    Calculate totals from reservation snapshots only.

    `items` are dicts/tuples with `unit_price` and `quantity`; current ticket
    type prices are never used here.
    """
    subtotal = Decimal("0.00")
    for item in items:
        subtotal += money(item["unit_price"]) * int(item["quantity"])
    subtotal = money(subtotal)
    discount = money(Decimal("0.00"))
    fee_rate = Decimal(getattr(settings, "SERVICE_FEE_RATE", Decimal("0.05")))
    service_fee = money(subtotal * fee_rate)
    total = money(subtotal - discount + service_fee)
    return subtotal, discount, service_fee, total


def assert_can_create_order(actor, reservation):
    if not actor or not actor.is_authenticated:
        raise PermissionDenied("احراز هویت الزامی است.")
    if not is_platform_admin(actor) and reservation.user_id != actor.id:
        raise PermissionDenied("شما نمی‌توانید برای این رزرو سفارش ایجاد کنید.")


@transaction.atomic
def create_order_from_reservation(
    *, actor, reservation, customer_email=None, customer_phone=None
):
    """Create an order from an active reservation, computing prices server-side."""
    assert_can_create_order(actor, reservation)

    # Lock the reservation so expiry/cancellation and duplicate order creation
    # cannot race with this conversion. PostgreSQL uses row locks; SQLite
    # serializes writes with its database-level lock.
    qs = TicketReservation.objects.select_related("user", "session").filter(pk=reservation.pk)
    if connection.features.has_select_for_update:
        qs = qs.select_for_update()
    reservation = qs.get()

    if reservation.status != ReservationStatus.ACTIVE:
        raise ValidationError("فقط رزروهای فعال را می‌توان به سفارش تبدیل کرد.")
    if reservation.expires_at <= timezone.now():
        raise ValidationError("این رزرو منقضی شده است.")
    if hasattr(reservation, "order"):
        raise ValidationError("برای این رزرو قبلاً سفارش ایجاد شده است.")
    if reservation.session.status in {SessionStatus.CANCELLED, SessionStatus.COMPLETED}:
        raise ValidationError("نمی‌توان برای جلسه لغوشده/تکمیل‌شده سفارش ساخت.")

    reservation_items = list(
        reservation.items.select_related("ticket_type", "ticket_type__session").all()
    )
    if not reservation_items:
        raise ValidationError("رزرو هیچ آیتمی ندارد.")

    currencies = {item.ticket_type.currency for item in reservation_items}
    if len(currencies) != 1:
        raise ValidationError("همه آیتم‌های یک سفارش باید یک ارز داشته باشند.")
    currency = currencies.pop()

    subtotal, discount, service_fee, total = calculate_totals(
        [
            {"unit_price": item.unit_price, "quantity": item.quantity}
            for item in reservation_items
        ]
    )

    try:
        order = Order.objects.create(
            user=reservation.user,
            reservation=reservation,
            order_number=generate_order_number(),
            subtotal=subtotal,
            discount_amount=discount,
            service_fee=service_fee,
            total_amount=total,
            currency=currency,
            status=OrderStatus.AWAITING_PAYMENT,
            customer_email=customer_email or reservation.user.email,
            customer_phone=customer_phone or reservation.user.phone_number or "",
        )
    except IntegrityError as exc:
        raise ValidationError("برای این رزرو قبلاً سفارش ایجاد شده است.") from exc

    OrderItem.objects.bulk_create(
        [
            OrderItem(
                order=order,
                ticket_type=item.ticket_type,
                session=item.ticket_type.session,
                seat=item.seat,
                ticket_title=item.ticket_type.name,
                unit_price=item.unit_price,
                quantity=item.quantity,
                total_price=money(item.unit_price * item.quantity),
            )
            for item in reservation_items
        ]
    )

    log_action(
        actor=actor,
        action="order.created",
        obj=order,
        changes={
            "reservation": str(reservation.id),
            "total": str(total),
            "currency": currency,
        },
    )
    return order
