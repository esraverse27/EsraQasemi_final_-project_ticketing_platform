"""Orders and order items."""
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import TimeStampedUUIDModel


class OrderStatus(models.TextChoices):
    PENDING = "PENDING", "در انتظار"
    AWAITING_PAYMENT = "AWAITING_PAYMENT", "در انتظار پرداخت"
    PAID = "PAID", "پرداخت‌شده"
    FAILED = "FAILED", "ناموفق"
    CANCELLED = "CANCELLED", "لغوشده"
    EXPIRED = "EXPIRED", "منقضی‌شده"
    REFUNDED = "REFUNDED", "بازگشت وجه‌شده"
    PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED", "بازگشت وجه جزئی"


class Order(TimeStampedUUIDModel):
    """Customer order created from a reservation."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="orders",
    )
    reservation = models.OneToOneField(
        "ticketing.TicketReservation",
        on_delete=models.PROTECT,
        related_name="order",
        null=True,
        blank=True,
    )
    order_number = models.CharField(max_length=32, unique=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    discount_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    service_fee = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(
        max_length=24,
        choices=OrderStatus.choices,
        default=OrderStatus.AWAITING_PAYMENT,
    )
    customer_email = models.EmailField()
    customer_phone = models.CharField(max_length=20, blank=True, default="")
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _("سفارش")
        verbose_name_plural = _("سفارش‌ها")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "status"], name="order_user_status_idx"),
            models.Index(fields=["status", "created_at"], name="order_status_created_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(total_amount__gte=0), name="order_total_non_negative"
            ),
        ]

    def __str__(self):
        return self.order_number


class OrderItem(TimeStampedUUIDModel):
    """Historical snapshot of a purchased ticket line."""

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
    )
    ticket_type = models.ForeignKey(
        "ticketing.TicketType",
        on_delete=models.PROTECT,
        related_name="order_items",
    )
    session = models.ForeignKey(
        "events.EventSession",
        on_delete=models.PROTECT,
        related_name="order_items",
    )
    seat = models.ForeignKey(
        "venues.Seat",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="order_items",
    )
    ticket_title = models.CharField(max_length=120)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    total_price = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        verbose_name = _("آیتم سفارش")
        verbose_name_plural = _("آیتم‌های سفارش")
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1), name="order_item_qty_gte_1"
            ),
            models.CheckConstraint(
                condition=Q(seat__isnull=True) | Q(quantity=1),
                name="order_item_seat_qty_one",
            ),
        ]

    def __str__(self):
        return f"{self.ticket_title} x{self.quantity}"
