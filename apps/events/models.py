"""Event, category, and session models."""
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import TimeStampedUUIDModel, UUIDModel


class EventCategory(UUIDModel):
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = _("دسته رویداد")
        verbose_name_plural = _("دسته‌های رویداد")
        ordering = ["name"]

    def __str__(self):
        return self.name


class EventStatus(models.TextChoices):
    DRAFT = "DRAFT", "پیش‌نویس"
    PENDING_REVIEW = "PENDING_REVIEW", "در انتظار بررسی"
    APPROVED = "APPROVED", "تأییدشده"
    REJECTED = "REJECTED", "ردشده"
    PUBLISHED = "PUBLISHED", "منتشرشده"
    CANCELLED = "CANCELLED", "لغوشده"
    COMPLETED = "COMPLETED", "تکمیل‌شده"


class EventVisibility(models.TextChoices):
    PUBLIC = "PUBLIC", "عمومی"
    PRIVATE = "PRIVATE", "خصوصی"
    UNLISTED = "UNLISTED", "فهرست‌نشده"


class Event(TimeStampedUUIDModel):
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="events",
    )
    category = models.ForeignKey(
        EventCategory,
        on_delete=models.PROTECT,
        related_name="events",
    )
    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True)
    description = models.TextField()
    short_description = models.CharField(max_length=500, blank=True, default="")
    poster = models.ImageField(upload_to="events/posters/", null=True, blank=True)
    cover_image = models.ImageField(upload_to="events/covers/", null=True, blank=True)
    duration_minutes = models.PositiveIntegerField(null=True, blank=True)
    age_limit = models.PositiveIntegerField(null=True, blank=True)
    language = models.CharField(max_length=80, blank=True, default="")
    status = models.CharField(
        max_length=20, choices=EventStatus.choices, default=EventStatus.DRAFT
    )
    visibility = models.CharField(
        max_length=20, choices=EventVisibility.choices, default=EventVisibility.PUBLIC
    )
    published_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_events",
    )

    class Meta:
        verbose_name = _("رویداد")
        verbose_name_plural = _("رویدادها")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "visibility"], name="event_status_vis_idx"),
            models.Index(fields=["organization"], name="event_org_idx"),
            models.Index(fields=["category"], name="event_category_idx"),
            models.Index(fields=["slug"], name="event_slug_idx"),
        ]

    def __str__(self):
        return self.title


class SessionStatus(models.TextChoices):
    SCHEDULED = "SCHEDULED", "زمان‌بندی‌شده"
    ON_SALE = "ON_SALE", "در حال فروش"
    SOLD_OUT = "SOLD_OUT", "فروخته‌شده"
    POSTPONED = "POSTPONED", "به تعویق افتاده"
    CANCELLED = "CANCELLED", "لغوشده"
    COMPLETED = "COMPLETED", "تکمیل‌شده"


class EventSession(TimeStampedUUIDModel):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="sessions")
    hall = models.ForeignKey(
        "venues.Hall", on_delete=models.PROTECT, related_name="sessions"
    )
    seating_plan = models.ForeignKey(
        "venues.SeatingPlan",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="sessions",
    )
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    doors_open_at = models.DateTimeField(null=True, blank=True)
    sales_start_at = models.DateTimeField()
    sales_end_at = models.DateTimeField()
    status = models.CharField(
        max_length=20, choices=SessionStatus.choices, default=SessionStatus.SCHEDULED
    )

    class Meta:
        verbose_name = _("جلسه رویداد")
        verbose_name_plural = _("جلسات رویداد")
        ordering = ["starts_at"]
        indexes = [
            models.Index(fields=["event", "starts_at"], name="session_event_start_idx"),
            models.Index(fields=["hall", "starts_at"], name="session_hall_start_idx"),
            models.Index(fields=["status"], name="session_status_idx"),
            models.Index(fields=["sales_start_at", "sales_end_at"], name="session_sales_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(ends_at__gt=models.F("starts_at")),
                name="session_ends_after_starts",
            ),
            models.CheckConstraint(
                condition=Q(sales_end_at__gt=models.F("sales_start_at")),
                name="session_sales_end_after_start",
            ),
        ]

    def __str__(self):
        return f"{self.event.title} @ {self.starts_at.isoformat()}"
