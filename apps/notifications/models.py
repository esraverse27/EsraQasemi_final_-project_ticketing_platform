"""Notification records for key ticketing/payment events."""
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import TimeStampedUUIDModel


class NotificationType(models.TextChoices):
    ORDER_CONFIRMATION = "ORDER_CONFIRMATION", "تأیید سفارش"
    PAYMENT_SUCCESS = "PAYMENT_SUCCESS", "موفقیت پرداخت"
    PAYMENT_FAILURE = "PAYMENT_FAILURE", "شکست پرداخت"
    TICKET_ISSUED = "TICKET_ISSUED", "صدور بلیت"
    EVENT_POSTPONED = "EVENT_POSTPONED", "تعویق رویداد"
    EVENT_CANCELLED = "EVENT_CANCELLED", "رویداد لغو شد"
    SESSION_SCHEDULE_CHANGED = "SESSION_SCHEDULE_CHANGED", "تغییر زمان‌بندی جلسه"
    REFUND_PROCESSED = "REFUND_PROCESSED", "بازگشت وجه انجام شد"


class NotificationChannel(models.TextChoices):
    IN_APP = "IN_APP", "درون‌برنامه‌ای"
    EMAIL = "EMAIL", "ایمیل"


class Notification(TimeStampedUUIDModel):
    """A notification delivered to a user through an in-app or email channel."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    notification_type = models.CharField(
        max_length=32, choices=NotificationType.choices
    )
    channel = models.CharField(
        max_length=16,
        choices=NotificationChannel.choices,
        default=NotificationChannel.IN_APP,
    )
    is_read = models.BooleanField(default=False)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _("اعلان")
        verbose_name_plural = _("اعلان‌ها")
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["user", "is_read", "created_at"], name="notif_user_read_idx"
            ),
            models.Index(
                fields=["notification_type", "created_at"], name="notif_type_created_idx"
            ),
        ]

    def __str__(self):
        return f"{self.notification_type} -> {self.user_id}"
