"""Ticket inventory, reservations, seat allocations, and issued tickets."""
import secrets
import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.common.models import TimeStampedUUIDModel, UUIDModel


class TicketType(TimeStampedUUIDModel):
    """Defines ticket category/pricing for a session."""

    session = models.ForeignKey(
        "events.EventSession",
        on_delete=models.CASCADE,
        related_name="ticket_types",
    )
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    currency = models.CharField(max_length=3, default="USD")
    capacity = models.PositiveIntegerField()
    min_per_order = models.PositiveIntegerField(default=1)
    max_per_order = models.PositiveIntegerField(default=10)
    sales_start_at = models.DateTimeField(null=True, blank=True)
    sales_end_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = _("نوع بلیت")
        verbose_name_plural = _("انواع بلیت")
        ordering = ["price", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["session", "name"], name="unique_ticket_type_name_per_session"
            ),
            models.CheckConstraint(
                condition=Q(max_per_order__gte=models.F("min_per_order")),
                name="ticket_type_max_gte_min_per_order",
            ),
            models.CheckConstraint(
                condition=Q(min_per_order__gte=1),
                name="ticket_type_min_per_order_gte_1",
            ),
        ]

    def __str__(self):
        return f"{self.session} / {self.name}"


class TicketTypeSeat(UUIDModel):
    """Maps a ticket type to a seat for assigned seating."""

    ticket_type = models.ForeignKey(
        TicketType,
        on_delete=models.CASCADE,
        related_name="seat_assignments",
    )
    session = models.ForeignKey(
        "events.EventSession",
        on_delete=models.CASCADE,
        related_name="ticket_type_seats",
    )
    seat = models.ForeignKey(
        "venues.Seat",
        on_delete=models.CASCADE,
        related_name="ticket_type_assignments",
    )

    class Meta:
        verbose_name = _("صندلی نوع بلیت")
        verbose_name_plural = _("صندلی‌های نوع بلیت")
        constraints = [
            models.UniqueConstraint(fields=["ticket_type", "seat"], name="unique_ticket_type_seat"),
            models.UniqueConstraint(fields=["session", "seat"], name="unique_session_seat_ticket_type"),
        ]
        indexes = [
            models.Index(fields=["session", "seat"], name="tts_session_seat_idx"),
        ]

    def __str__(self):
        return f"{self.ticket_type_id} -> {self.seat_id}"


class ReservationStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "فعال"
    CONFIRMED = "CONFIRMED", "تأییدشده"
    EXPIRED = "EXPIRED", "منقضی‌شده"
    CANCELLED = "CANCELLED", "لغوشده"


class TicketReservation(TimeStampedUUIDModel):
    """Temporary hold on ticket inventory."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ticket_reservations",
    )
    session = models.ForeignKey(
        "events.EventSession",
        on_delete=models.CASCADE,
        related_name="reservations",
    )
    status = models.CharField(
        max_length=20,
        choices=ReservationStatus.choices,
        default=ReservationStatus.ACTIVE,
    )
    expires_at = models.DateTimeField()

    class Meta:
        verbose_name = _("رزرو بلیت")
        verbose_name_plural = _("رزروهای بلیت")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "expires_at"], name="reservation_status_expiry_idx"),
            models.Index(fields=["user", "status"], name="reservation_user_status_idx"),
            models.Index(fields=["session", "status"], name="reservation_session_status_idx"),
        ]

    def __str__(self):
        return f"Reservation {self.id} ({self.status})"


class ReservationItem(TimeStampedUUIDModel):
    """Line item in a reservation."""

    reservation = models.ForeignKey(
        TicketReservation,
        on_delete=models.CASCADE,
        related_name="items",
    )
    ticket_type = models.ForeignKey(
        TicketType,
        on_delete=models.PROTECT,
        related_name="reservation_items",
    )
    seat = models.ForeignKey(
        "venues.Seat",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reservation_items",
    )
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        verbose_name = _("آیتم رزرو")
        verbose_name_plural = _("آیتم‌های رزرو")
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="reservation_item_quantity_gte_1",
            ),
            models.CheckConstraint(
                condition=Q(seat__isnull=True) | Q(quantity=1),
                name="reservation_item_seat_qty_one",
            ),
        ]

    def __str__(self):
        return f"{self.ticket_type.name} x{self.quantity}"


class SessionSeatAllocationStatus(models.TextChoices):
    HELD = "HELD", "رزروشده"
    SOLD = "SOLD", "فروخته‌شده"


class SessionSeatAllocation(TimeStampedUUIDModel):
    """
    Database-level allocation for a session seat.

    A row exists only while a seat is actively held or sold. This enforces
    uniqueness for concurrent reservations/checkouts.
    """

    session = models.ForeignKey(
        "events.EventSession",
        on_delete=models.CASCADE,
        related_name="seat_allocations",
    )
    seat = models.ForeignKey(
        "venues.Seat",
        on_delete=models.PROTECT,
        related_name="session_allocations",
    )
    reservation = models.ForeignKey(
        TicketReservation,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="seat_allocations",
    )
    status = models.CharField(max_length=10, choices=SessionSeatAllocationStatus.choices)

    class Meta:
        verbose_name = _("تخصیص صندلی جلسه")
        verbose_name_plural = _("تخصیص صندلی‌های جلسه")
        constraints = [
            models.UniqueConstraint(fields=["session", "seat"], name="unique_active_session_seat_allocation"),
        ]
        indexes = [
            models.Index(fields=["session", "status"], name="seat_alloc_session_status_idx"),
            models.Index(fields=["reservation"], name="seat_alloc_reservation_idx"),
        ]

    def __str__(self):
        return f"{self.session_id}:{self.seat_id} ({self.status})"


class TicketStatus(models.TextChoices):
    VALID = "VALID", "معتبر"
    USED = "USED", "مصرف‌شده"
    CANCELLED = "CANCELLED", "لغوشده"
    REFUNDED = "REFUNDED", "بازگشت وجه‌شده"


class Ticket(TimeStampedUUIDModel):
    """An individually issued entry pass created only after verified payment."""

    ticket_code = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    order_item = models.ForeignKey(
        "orders.OrderItem",
        on_delete=models.PROTECT,
        related_name="tickets",
    )
    session = models.ForeignKey(
        "events.EventSession",
        on_delete=models.PROTECT,
        related_name="tickets",
    )
    seat = models.ForeignKey(
        "venues.Seat",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="tickets",
    )
    holder_name = models.CharField(max_length=150, null=True, blank=True)
    # 256 bits of randomness; contains no customer or order identifiers.
    qr_token = models.CharField(max_length=128, unique=True, default=secrets.token_urlsafe)
    status = models.CharField(
        max_length=20,
        choices=TicketStatus.choices,
        default=TicketStatus.VALID,
    )
    issued_at = models.DateTimeField(default=timezone.now)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    checked_in_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="checked_in_tickets",
    )

    class Meta:
        verbose_name = _("بلیت")
        verbose_name_plural = _("بلیت‌ها")
        ordering = ["-issued_at"]
        indexes = [
            models.Index(fields=["session", "status"], name="ticket_session_status_idx"),
            models.Index(fields=["order_item"], name="ticket_order_item_idx"),
            models.Index(fields=["status", "issued_at"], name="ticket_status_issued_idx"),
        ]

    def __str__(self):
        return f"Ticket {self.ticket_code} ({self.status})"

    def delete(self, *args, **kwargs):
        raise RuntimeError("بلیت‌های صادرشده را نمی‌توان حذف دائمی کرد؛ آن‌ها را لغو کنید.")
