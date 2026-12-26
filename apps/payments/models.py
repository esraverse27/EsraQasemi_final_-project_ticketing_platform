"""Payments, refunds, and gateway event records."""
import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import TimeStampedUUIDModel


def generate_idempotency_key():
    """Return a fresh unique key for a payment attempt."""
    return uuid.uuid4().hex


class PaymentStatus(models.TextChoices):
    INITIATED = "INITIATED", "آغازشده"
    PENDING = "PENDING", "در انتظار"
    SUCCESS = "SUCCESS", "موفق"
    FAILED = "FAILED", "ناموفق"
    CANCELLED = "CANCELLED", "لغوشده"
    REFUNDED = "REFUNDED", "بازگشت وجه‌شده"
    PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED", "بازگشت وجه جزئی"


class Payment(TimeStampedUUIDModel):
    """Payment attempt for an order."""

    order = models.ForeignKey(
        "orders.Order",
        on_delete=models.PROTECT,
        related_name="payments",
    )
    provider = models.CharField(max_length=32)
    provider_transaction_id = models.CharField(
        max_length=128, null=True, blank=True
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    currency = models.CharField(max_length=3)
    status = models.CharField(
        max_length=24,
        choices=PaymentStatus.choices,
        default=PaymentStatus.INITIATED,
    )
    idempotency_key = models.CharField(
        max_length=64, unique=True, default=generate_idempotency_key
    )
    gateway_response = models.JSONField(default=dict, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _("پرداخت")
        verbose_name_plural = _("پرداخت‌ها")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["order", "status"], name="payment_order_status_idx"),
            models.Index(fields=["provider", "status"], name="payment_provider_status_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="payment_amount_positive"
            ),
            models.UniqueConstraint(
                fields=["provider", "provider_transaction_id"],
                condition=Q(provider_transaction_id__isnull=False)
                & ~Q(provider_transaction_id=""),
                name="unique_provider_transaction_id",
            ),
        ]

    def __str__(self):
        return f"{self.provider}:{self.provider_transaction_id or self.id}"


class RefundStatus(models.TextChoices):
    REQUESTED = "REQUESTED", "درخواست‌شده"
    COMPLETED = "COMPLETED", "تکمیل‌شده"
    FAILED = "FAILED", "ناموفق"
    CANCELLED = "CANCELLED", "لغوشده"


class Refund(TimeStampedUUIDModel):
    """Full or partial refund for a successful payment."""

    payment = models.ForeignKey(
        Payment,
        on_delete=models.PROTECT,
        related_name="refunds",
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    reason = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=16,
        choices=RefundStatus.choices,
        default=RefundStatus.REQUESTED,
    )
    provider_refund_id = models.CharField(max_length=128, null=True, blank=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="requested_refunds",
    )

    class Meta:
        verbose_name = _("بازگشت وجه")
        verbose_name_plural = _("بازگشت‌های وجه")
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="refund_amount_positive"
            ),
        ]

    def __str__(self):
        return f"Refund {self.amount} ({self.status})"


class PaymentEvent(TimeStampedUUIDModel):
    """Processed gateway event, used for idempotent callbacks."""

    payment = models.ForeignKey(
        Payment,
        on_delete=models.CASCADE,
        related_name="events",
    )
    provider_event_id = models.CharField(max_length=128, unique=True)
    event_type = models.CharField(max_length=64)
    status = models.CharField(max_length=24)
    payload = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = _("رویداد پرداخت")
        verbose_name_plural = _("رویدادهای پرداخت")
        ordering = ["-created_at"]

    def __str__(self):
        return self.provider_event_id
