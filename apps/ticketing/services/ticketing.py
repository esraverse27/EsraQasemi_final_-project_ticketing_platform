"""Ticketing services."""
from datetime import timedelta

from django.db import IntegrityError, connection, transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.permissions import is_platform_admin
from apps.audit.services.audit import log_action
from apps.events.models import EventStatus, SessionStatus
from apps.organizations.models import OrganizationMembershipRole
from apps.organizations.permissions import get_membership

from ..models import (
    ReservationItem,
    ReservationStatus,
    SessionSeatAllocation,
    SessionSeatAllocationStatus,
    TicketReservation,
    TicketType,
    TicketTypeSeat,
)


RESERVATION_HOLD_MINUTES = 15


def _assert_can_manage_session(actor, session):
    if is_platform_admin(actor):
        return
    membership = get_membership(actor, session.event.organization)
    if membership is None or membership.role not in (
        OrganizationMembershipRole.OWNER,
        OrganizationMembershipRole.MANAGER,
        OrganizationMembershipRole.EVENT_EDITOR,
    ):
        raise PermissionDenied("شما مجوز مدیریت بلیت‌فروشی این جلسه را ندارید.")


def _session_is_sellable(session):
    now = timezone.now()
    if session.event.status != EventStatus.PUBLISHED:
        return False, "رویداد منتشر نشده است."
    if session.status != SessionStatus.ON_SALE:
        return False, "جلسه در حال فروش نیست."
    if session.sales_start_at > now or session.sales_end_at < now:
        return False, "جلسه خارج از بازه زمانی فروش است."
    return True, ""


def _validate_ticket_type_window(ticket_type, now=None):
    now = now or timezone.now()
    if ticket_type.sales_start_at and now < ticket_type.sales_start_at:
        raise ValidationError(f"فروش نوع بلیت '{ticket_type.name}' هنوز شروع نشده است.")
    if ticket_type.sales_end_at and now > ticket_type.sales_end_at:
        raise ValidationError(f"فروش نوع بلیت '{ticket_type.name}' پایان یافته است.")


@transaction.atomic
def create_ticket_type(*, actor, session, **data):
    _assert_can_manage_session(actor, session)
    if session.status in {SessionStatus.CANCELLED, SessionStatus.COMPLETED}:
        raise ValidationError("نمی‌توان نوع بلیت برای جلسات لغوشده یا تکمیل‌شده ساخت.")
    if data.get("max_per_order", 10) < data.get("min_per_order", 1):
        raise ValidationError("حداکثر تعداد در هر سفارش باید بزرگ‌تر یا برابر حداقل باشد.")
    if data.get("capacity", 1) < 1:
        raise ValidationError("ظرفیت باید حداقل ۱ باشد.")
    sales_start_at = data.get("sales_start_at")
    sales_end_at = data.get("sales_end_at")
    if sales_start_at and sales_end_at and sales_end_at <= sales_start_at:
        raise ValidationError("پایان فروش باید بعد از شروع فروش باشد.")
    ticket_type = TicketType.objects.create(session=session, **data)
    log_action(actor=actor, action="ticket_type.created", obj=ticket_type, changes={"session": str(session.id)})
    return ticket_type


@transaction.atomic
def update_ticket_type(*, actor, ticket_type, **data):
    _assert_can_manage_session(actor, ticket_type.session)
    for field, value in data.items():
        setattr(ticket_type, field, value)
    if ticket_type.max_per_order < ticket_type.min_per_order:
        raise ValidationError("حداکثر تعداد در هر سفارش باید بزرگ‌تر یا برابر حداقل باشد.")
    if ticket_type.sales_start_at and ticket_type.sales_end_at and ticket_type.sales_end_at <= ticket_type.sales_start_at:
        raise ValidationError("پایان فروش باید بعد از شروع فروش باشد.")
    ticket_type.save()
    log_action(actor=actor, action="ticket_type.updated", obj=ticket_type, changes={"fields": list(data.keys())})
    return ticket_type


@transaction.atomic
def assign_seats_to_ticket_type(*, actor, ticket_type, seat_ids):
    session = ticket_type.session
    _assert_can_manage_session(actor, session)
    if session.seating_plan_id is None:
        raise ValidationError("این جلسه نقشه صندلی ندارد؛ امکان اختصاص صندلی نیست.")
    seats = list(
        session.seating_plan.seats.filter(id__in=seat_ids, is_active=True)
    )
    found_ids = {s.id for s in seats}
    missing = [str(sid) for sid in seat_ids if sid not in found_ids]
    if missing:
        raise ValidationError(f"صندلی‌های زیر در نقشه صندلی جلسه یافت نشدند: {', '.join(missing)}")

    conflicts = TicketTypeSeat.objects.filter(
        seat_id__in=seat_ids,
        ticket_type__session=session,
        ticket_type__is_active=True,
    ).exclude(ticket_type=ticket_type).select_related("ticket_type", "seat")
    if conflicts.exists():
        conflict = conflicts.first()
        raise ValidationError(
            f"صندلی {conflict.seat_id} قبلاً به نوع بلیت '{conflict.ticket_type.name}' اختصاص یافته است."
        )

    existing = set(
        TicketTypeSeat.objects.filter(ticket_type=ticket_type, seat_id__in=seat_ids)
        .values_list("seat_id", flat=True)
    )
    to_create = [
        TicketTypeSeat(ticket_type=ticket_type, session=session, seat=seat)
        for seat in seats
        if seat.id not in existing
    ]
    TicketTypeSeat.objects.bulk_create(to_create)
    return TicketTypeSeat.objects.filter(ticket_type=ticket_type).select_related("seat")


def _active_ticket_type_qs(session):
    return TicketType.objects.filter(session=session, is_active=True)


def _reserved_ga_quantity(ticket_type):
    now = timezone.now()
    active = ReservationItem.objects.filter(
        ticket_type=ticket_type,
        seat__isnull=True,
        reservation__status=ReservationStatus.ACTIVE,
        reservation__expires_at__gt=now,
    )
    confirmed = ReservationItem.objects.filter(
        ticket_type=ticket_type,
        seat__isnull=True,
        reservation__status=ReservationStatus.CONFIRMED,
    )
    active_qty = active.aggregate(total=Sum("quantity"))["total"] or 0
    confirmed_qty = confirmed.aggregate(total=Sum("quantity"))["total"] or 0
    return active_qty + confirmed_qty


def get_availability(*, session):
    """Return availability per active ticket type for a session."""
    now = timezone.now()
    result = []
    for tt in _active_ticket_type_qs(session):
        assigned = TicketTypeSeat.objects.filter(ticket_type=tt).count()
        has_seat_map = assigned > 0
        if has_seat_map:
            sold_or_held = SessionSeatAllocation.objects.filter(
                session=session,
                seat__ticket_type_assignments__ticket_type=tt,
            ).count()
            available = max(tt.capacity - sold_or_held, 0)
        else:
            available = max(tt.capacity - _reserved_ga_quantity(tt), 0)
        result.append({
            "ticket_type_id": tt.id,
            "name": tt.name,
            "price": tt.price,
            "currency": tt.currency,
            "capacity": tt.capacity,
            "available": available,
            "is_active": tt.is_active,
            "has_seat_map": has_seat_map,
            "sales_started": (tt.sales_start_at is None or tt.sales_start_at <= now),
            "sales_ended": (tt.sales_end_at is not None and tt.sales_end_at < now),
        })
    return result


@transaction.atomic
def create_reservation(*, actor, session, items):
    """
    Create a reservation.

    items: list of dicts with keys: ticket_type_id, quantity (GA), seat_id (assigned)
    """
    if not actor or not actor.is_authenticated:
        raise PermissionDenied("احراز هویت الزامی است.")

    sellable, reason = _session_is_sellable(session)
    if not sellable:
        raise ValidationError(reason)

    now = timezone.now()
    expires_at = now + timedelta(minutes=RESERVATION_HOLD_MINUTES)

    # Lock session row to serialize reservation checks per session where supported.
    session_model = type(session)
    session_qs = session_model.objects.filter(pk=session.pk)
    if connection.features.has_select_for_update:
        session_qs = session_qs.select_for_update()
    locked_session = session_qs.get()
    if locked_session.status != SessionStatus.ON_SALE:
        raise ValidationError("جلسه در حال فروش نیست.")

    # Pre-validate request shape and aggregate GA quantities per ticket type.
    ga_quantities = {}
    seen_seat_ids = set()
    normalized = []
    for raw in items:
        ticket_type_id = raw.get("ticket_type_id")
        if not ticket_type_id:
            raise ValidationError("تعیین ticket_type_id الزامی است.")
        seat_id = raw.get("seat_id")
        quantity = int(raw.get("quantity") or 1)
        if quantity < 1:
            raise ValidationError("تعداد باید حداقل ۱ باشد.")
        if seat_id:
            if quantity != 1:
                raise ValidationError("رزروهای دارای صندلی باید تعداد ۱ داشته باشند.")
            if seat_id in seen_seat_ids:
                raise ValidationError("صندلی تکراری در درخواست رزرو وجود دارد.")
            seen_seat_ids.add(seat_id)
        else:
            ga_quantities[str(ticket_type_id)] = ga_quantities.get(str(ticket_type_id), 0) + quantity
        normalized.append({"ticket_type_id": ticket_type_id, "seat_id": seat_id, "quantity": quantity})

    # Validate aggregated GA quantities against min/max before locking ticket rows.
    for tt_id, total_qty in ga_quantities.items():
        try:
            tt = TicketType.objects.get(pk=tt_id, session=session, is_active=True)
        except TicketType.DoesNotExist:
            raise ValidationError("نوع بلیت نامعتبر برای این جلسه است.")
        if total_qty < tt.min_per_order or total_qty > tt.max_per_order:
            raise ValidationError(
                f"تعداد برای '{tt.name}' باید بین {tt.min_per_order} و {tt.max_per_order} باشد."
            )

    reservation = TicketReservation.objects.create(
        user=actor,
        session=session,
        status=ReservationStatus.ACTIVE,
        expires_at=expires_at,
    )

    created_items = []
    for item in normalized:
        try:
            ticket_type = TicketType.objects.select_for_update().get(
                pk=item["ticket_type_id"], session=session, is_active=True
            )
        except TicketType.DoesNotExist:
            raise ValidationError("نوع بلیت نامعتبر برای این جلسه است.")
        _validate_ticket_type_window(ticket_type, now=now)

        seat_id = item["seat_id"]
        quantity = item["quantity"]
        has_seat_map = TicketTypeSeat.objects.filter(ticket_type=ticket_type).exists()

        if seat_id:
            if not has_seat_map:
                raise ValidationError("این نوع بلیت از صندلی‌گذاری مشخص استفاده نمی‌کند.")
            if not TicketTypeSeat.objects.filter(ticket_type=ticket_type, seat_id=seat_id).exists():
                raise ValidationError("صندلی انتخاب‌شده برای این نوع بلیت در دسترس نیست.")

            if session.seating_plan_id is None:
                raise ValidationError("برای این جلسه نقشه صندلی تنظیم نشده است.")
            if not session.seating_plan.seats.filter(pk=seat_id, is_active=True).exists():
                raise ValidationError("صندلی انتخاب‌شده برای این جلسه معتبر نیست.")

            try:
                SessionSeatAllocation.objects.create(
                    session=session,
                    seat_id=seat_id,
                    reservation=reservation,
                    status=SessionSeatAllocationStatus.HELD,
                )
            except IntegrityError as exc:
                raise ValidationError("صندلی انتخاب‌شده قبلاً رزرو یا فروخته شده است.") from exc

            created_items.append(
                ReservationItem.objects.create(
                    reservation=reservation,
                    ticket_type=ticket_type,
                    seat_id=seat_id,
                    quantity=1,
                    unit_price=ticket_type.price,
                )
            )
        else:
            if has_seat_map:
                raise ValidationError(f"نوع بلیت '{ticket_type.name}' نیازمند انتخاب صندلی است.")
            # Re-check capacity inside lock. For multiple GA lines of same type, previous
            # items in this same ACTIVE reservation are counted by _reserved_ga_quantity().
            held_qty = _reserved_ga_quantity(ticket_type)
            if held_qty + quantity > ticket_type.capacity:
                raise ValidationError(f"بلیت کافی برای '{ticket_type.name}' موجود نیست.")

            created_items.append(
                ReservationItem.objects.create(
                    reservation=reservation,
                    ticket_type=ticket_type,
                    quantity=quantity,
                    unit_price=ticket_type.price,
                )
            )

    if not created_items:
        raise ValidationError("حداقل یک آیتم رزرو لازم است.")

    log_action(
        actor=actor,
        action="reservation.created",
        obj=reservation,
        changes={"session": str(session.id), "items": len(created_items)},
    )
    return reservation


@transaction.atomic
def cancel_reservation(*, actor, reservation):
    if not is_platform_admin(actor) and reservation.user_id != actor.id:
        raise PermissionDenied("شما نمی‌توانید این رزرو را لغو کنید.")
    if reservation.status != ReservationStatus.ACTIVE:
        raise ValidationError("فقط رزروهای فعال قابل لغو هستند.")
    reservation.status = ReservationStatus.CANCELLED
    reservation.save(update_fields=["status", "updated_at"])
    SessionSeatAllocation.objects.filter(
        reservation=reservation, status=SessionSeatAllocationStatus.HELD
    ).delete()
    log_action(actor=actor, action="reservation.cancelled", obj=reservation)
    return reservation


@transaction.atomic
def expire_due_reservations(*, now=None):
    """Expire active reservations whose hold has passed. Returns count."""
    now = now or timezone.now()
    qs = TicketReservation.objects.filter(status=ReservationStatus.ACTIVE, expires_at__lte=now)
    if connection.features.has_select_for_update:
        qs = qs.select_for_update()
    expired_ids = list(qs.values_list("id", flat=True))
    if not expired_ids:
        return 0
    SessionSeatAllocation.objects.filter(
        reservation_id__in=expired_ids,
        status=SessionSeatAllocationStatus.HELD,
    ).delete()
    count = qs.update(status=ReservationStatus.EXPIRED, updated_at=now)
    return count
