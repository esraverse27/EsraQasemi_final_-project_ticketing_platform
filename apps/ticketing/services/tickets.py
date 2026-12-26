"""Ticket issuance, QR verification, and atomic check-in."""
import secrets

from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit.services.audit import log_action
from apps.notifications.models import NotificationType
from apps.notifications.services.notifications import notify_user
from apps.orders.models import OrderStatus

from ..models import Ticket, TicketStatus
from ..permissions import can_validate_tickets

QR_TOKEN_NBYTES = 32  # 256 bits of entropy
MAX_TOKEN_LENGTH = 128


def generate_qr_token() -> str:
    """Return a URL-safe, unpredictable token containing no user data."""
    return secrets.token_urlsafe(QR_TOKEN_NBYTES)


def _clean_token(qr_token):
    token = str(qr_token or "").strip()
    if not token or len(token) > MAX_TOKEN_LENGTH:
        raise ValidationError("کد بلیت نامعتبر است.")
    return token


def assert_can_validate_tickets(actor, ticket):
    organization = ticket.session.event.organization
    if not can_validate_tickets(actor, organization=organization):
        raise PermissionDenied(
            "فقط کارکنان مجاز گیت یا باکس‌آفیس می‌توانند بلیت‌ها را اعتبارسنجی کنند."
        )


def _create_ticket(*, order_item):
    """Create one ticket, retrying on the vanishingly unlikely token collision."""
    for _ in range(5):
        try:
            with transaction.atomic():
                return Ticket.objects.create(
                    order_item=order_item,
                    session=order_item.session,
                    seat=order_item.seat,
                    qr_token=generate_qr_token(),
                )
        except IntegrityError:
            continue
    raise RuntimeError("تولید کد QR منحصربه‌فرد برای بلیت ممکن نشد.")


@transaction.atomic
def issue_tickets_for_order(*, order):
    """Issue one ticket per purchased unit for a verified paid order.

    Safe to call on duplicate webhooks: existing tickets are never duplicated.
    Nothing is issued for unpaid, expired, or refunded orders.
    """
    if order.status != OrderStatus.PAID:
        return []

    issued = []
    items = order.items.select_related("session", "seat", "ticket_type")
    for item in items:
        existing = Ticket.objects.filter(order_item=item).count()
        for _ in range(max(0, item.quantity - existing)):
            issued.append(_create_ticket(order_item=item))

    if issued:
        log_action(
            actor=None,
            action="ticket.issued",
            obj=order,
            changes={"count": len(issued)},
        )
        notify_user(
            user=order.user,
            notification_type=NotificationType.TICKET_ISSUED,
            title="بلیت‌های شما آماده است",
            message=(
                f"{len(issued)} بلیت برای سفارش {order.order_number} "
                "صادر شد."
            ),
        )
    return issued


def _lock_ticket(qr_token):
    qs = Ticket.objects.select_related(
        "session",
        "session__event",
        "session__event__organization",
        "seat",
        "order_item",
        "order_item__order",
    ).filter(qr_token=qr_token)
    if connection.features.has_select_for_update:
        # Only lock the Ticket row; joined nullable seats/relations cannot be
        # included in FOR UPDATE on PostgreSQL.
        qs = qs.select_for_update(of=("self",))
    return qs.first()


@transaction.atomic
def validate_ticket(*, qr_token, actor=None):
    """Verify a QR token and return the ticket without consuming it."""
    token = _clean_token(qr_token)
    ticket = _lock_ticket(token)
    if ticket is None:
        raise ValidationError("بلیت یافت نشد.")
    if actor is not None:
        assert_can_validate_tickets(actor, ticket)
    if ticket.status == TicketStatus.USED:
        raise ValidationError("این بلیت قبلاً چک‌این شده است.")
    if ticket.status != TicketStatus.VALID:
        raise ValidationError(
            f"این بلیت وضعیت {ticket.status.lower()} دارد و قابل استفاده نیست."
        )
    return ticket


@transaction.atomic
def check_in_ticket(*, qr_token, actor, ip_address=None):
    """Atomically validate and consume a ticket exactly once."""
    token = _clean_token(qr_token)
    locked = _lock_ticket(token)
    if locked is None:
        raise ValidationError("بلیت یافت نشد.")
    assert_can_validate_tickets(actor, locked)
    if locked.status == TicketStatus.USED:
        raise ValidationError("این بلیت قبلاً چک‌این شده است.")
    if locked.status != TicketStatus.VALID:
        raise ValidationError(
            f"این بلیت وضعیت {locked.status.lower()} دارد و قابل استفاده نیست."
        )

    locked.status = TicketStatus.USED
    locked.checked_in_at = timezone.now()
    locked.checked_in_by = actor
    locked.save(
        update_fields=["status", "checked_in_at", "checked_in_by", "updated_at"]
    )
    log_action(
        actor=actor,
        action="ticket.checked_in",
        obj=locked,
        ip_address=ip_address,
        changes={"ticket_code": str(locked.ticket_code)},
    )
    return locked


@transaction.atomic
def cancel_tickets_for_order(*, order, refunded=False):
    """Invalidate still-valid tickets when an order is refunded or cancelled."""
    new_status = TicketStatus.REFUNDED if refunded else TicketStatus.CANCELLED
    qs = Ticket.objects.filter(
        order_item__order=order, status=TicketStatus.VALID
    )
    count = qs.count()
    if count:
        qs.update(status=new_status, updated_at=timezone.now())
        log_action(
            actor=None,
            action="tickets.refunded" if refunded else "tickets.cancelled",
            obj=order,
            changes={"count": count},
        )
    return count
