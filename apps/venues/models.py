"""Venues, halls, seating plans, and seats."""
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import TimeStampedUUIDModel, UUIDModel


class VenueStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "فعال"
    INACTIVE = "INACTIVE", "غیرفعال"
    UNDER_MAINTENANCE = "UNDER_MAINTENANCE", "در حال نگهداری"


class SeatType(models.TextChoices):
    STANDARD = "STANDARD", "استاندارد"
    VIP = "VIP", "وی‌آی‌پی"
    ACCESSIBLE = "ACCESSIBLE", "ویژه افراد دارای معلولیت"


class Venue(TimeStampedUUIDModel):
    """A physical location where events take place."""

    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True)
    description = models.TextField(blank=True, default="")
    address = models.TextField()
    city = models.CharField(max_length=120)
    country = models.CharField(max_length=120)
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    owner_organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="venues",
    )
    capacity = models.PositiveIntegerField()
    status = models.CharField(
        max_length=20, choices=VenueStatus.choices, default=VenueStatus.ACTIVE
    )

    class Meta:
        verbose_name = _("مکان")
        verbose_name_plural = _("مکان‌ها")
        ordering = ["name"]
        indexes = [
            models.Index(fields=["city", "country"], name="venue_city_country_idx"),
            models.Index(fields=["status"], name="venue_status_idx"),
            models.Index(fields=["owner_organization"], name="venue_owner_idx"),
        ]

    def __str__(self):
        return f"{self.name} ({self.city})"


class Hall(TimeStampedUUIDModel):
    """A hall inside a venue."""

    venue = models.ForeignKey(Venue, on_delete=models.CASCADE, related_name="halls")
    name = models.CharField(max_length=255)
    capacity = models.PositiveIntegerField()
    description = models.TextField(blank=True, default="")

    class Meta:
        verbose_name = _("سالن")
        verbose_name_plural = _("سالن‌ها")
        ordering = ["venue__name", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["venue", "name"], name="unique_hall_name_per_venue"
            ),
        ]
        indexes = [models.Index(fields=["venue"], name="hall_venue_idx")]

    def __str__(self):
        return f"{self.venue.name} / {self.name}"


class SeatingPlan(UUIDModel):
    """A seating configuration version for a hall."""

    hall = models.ForeignKey(Hall, on_delete=models.CASCADE, related_name="seating_plans")
    name = models.CharField(max_length=255)
    version = models.PositiveIntegerField(default=1)
    layout_data = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("نقشه صندلی")
        verbose_name_plural = _("نقشه‌های صندلی")
        ordering = ["hall", "-version"]
        constraints = [
            models.UniqueConstraint(
                fields=["hall", "version"], name="unique_seating_plan_version"
            ),
        ]
        indexes = [
            models.Index(fields=["hall", "is_active"], name="seating_plan_active_idx"),
        ]

    def __str__(self):
        return f"{self.hall} plan v{self.version}"


class Seat(UUIDModel):
    """A physical seat in a seating plan."""

    seating_plan = models.ForeignKey(
        SeatingPlan, on_delete=models.CASCADE, related_name="seats"
    )
    section = models.CharField(max_length=80)
    row = models.CharField(max_length=40)
    seat_number = models.CharField(max_length=40)
    seat_type = models.CharField(
        max_length=20, choices=SeatType.choices, default=SeatType.STANDARD
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = _("صندلی")
        verbose_name_plural = _("صندلی‌ها")
        ordering = ["section", "row", "seat_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["seating_plan", "section", "row", "seat_number"],
                name="unique_seat_in_plan",
            ),
        ]
        indexes = [
            models.Index(
                fields=["seating_plan", "is_active"], name="seat_plan_active_idx"
            ),
        ]

    def __str__(self):
        return f"{self.section}-{self.row}-{self.seat_number}"
