"""Organizations and their memberships."""
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import TimeStampedModel, UUIDModel


class OrganizationStatus(models.TextChoices):
    PENDING = "PENDING", "در انتظار"
    ACTIVE = "ACTIVE", "فعال"
    SUSPENDED = "SUSPENDED", "تعلیق‌شده"
    REJECTED = "REJECTED", "ردشده"


class OrganizationMembershipRole(models.TextChoices):
    OWNER = "OWNER", "مالک"
    MANAGER = "MANAGER", "مدیر"
    EVENT_EDITOR = "EVENT_EDITOR", "ویرایشگر رویداد"
    BOX_OFFICE = "BOX_OFFICE", "باکس‌آفیس"


class Organization(TimeStampedModel, UUIDModel):
    """A company or individual responsible for organizing events."""

    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True)
    description = models.TextField(blank=True, default="")
    logo = models.ImageField(
        upload_to="organizations/logos/", null=True, blank=True
    )
    email = models.EmailField()
    phone_number = models.CharField(max_length=20)
    website = models.URLField(blank=True, default="")
    address = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=20,
        choices=OrganizationStatus.choices,
        default=OrganizationStatus.PENDING,
    )

    class Meta:
        verbose_name = _("سازمان")
        verbose_name_plural = _("سازمان‌ها")
        ordering = ["name"]
        indexes = [
            models.Index(fields=["status"], name="org_status_idx"),
            models.Index(fields=["created_at"], name="org_created_idx"),
        ]

    def __str__(self):
        return self.name


class OrganizationMembership(UUIDModel):
    """Connects a user to an organization with an organization-scoped role."""

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="organization_memberships",
    )
    role = models.CharField(
        max_length=20,
        choices=OrganizationMembershipRole.choices,
        default=OrganizationMembershipRole.EVENT_EDITOR,
    )
    is_active = models.BooleanField(default=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("عضویت سازمانی")
        verbose_name_plural = _("عضویت‌های سازمانی")
        ordering = ["joined_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "user"],
                name="unique_organization_membership",
            ),
        ]
        indexes = [
            models.Index(
                fields=["user", "is_active"], name="membership_user_active_idx"
            ),
            models.Index(
                fields=["organization", "role"], name="membership_org_role_idx"
            ),
        ]

    def __str__(self):
        return f"{self.user} @ {self.organization} ({self.role})"
