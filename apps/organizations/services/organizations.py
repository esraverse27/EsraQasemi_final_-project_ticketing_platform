"""Organization lifecycle and membership services."""
from rest_framework.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils.text import slugify

from apps.accounts.roles import Role
from apps.accounts.services.users import grant_role

from ..models import (
    Organization,
    OrganizationMembership,
    OrganizationMembershipRole,
    OrganizationStatus,
)
from ..permissions import can_assign_role


def build_unique_slug(name):
    base = slugify(name)[:200] or "organization"
    slug = base
    suffix = 2
    while Organization.objects.filter(slug=slug).exists():
        slug = f"{base}-{suffix}"
        suffix += 1
    return slug


@transaction.atomic
def create_organization(*, actor, **data):
    """Create an organization and make the creator its owner."""
    if not actor or not actor.is_authenticated:
        raise PermissionDenied("احراز هویت الزامی است.")

    organization = Organization.objects.create(
        slug=build_unique_slug(data["name"]),
        status=OrganizationStatus.PENDING,
        **data,
    )
    OrganizationMembership.objects.create(
        organization=organization,
        user=actor,
        role=OrganizationMembershipRole.OWNER,
    )
    grant_role(actor, Role.ORGANIZER)
    return organization


@transaction.atomic
def add_organization_member(*, organization, actor, user, role):
    """Add a user to an organization with an explicitly authorized role."""
    if not can_assign_role(actor, organization, role):
        raise PermissionDenied(
            "شما مجوز اختصاص این نقش را در سازمان ندارید."
        )
    if OrganizationMembership.objects.filter(
        organization=organization, user=user
    ).exists():
        raise ValidationError("این کاربر قبلاً عضو سازمان است.")
    if not user.is_active:
        raise ValidationError("کاربران غیرفعال را نمی‌توان به سازمان افزود.")

    return OrganizationMembership.objects.create(
        organization=organization,
        user=user,
        role=role,
    )


@transaction.atomic
def set_membership_active(*, organization, actor, membership, is_active):
    """Activate or deactivate a membership with role-escalation checks."""
    if not can_assign_role(actor, organization, membership.role):
        raise PermissionDenied("شما مجوز تغییر این عضویت را ندارید.")
    membership.is_active = is_active
    membership.save(update_fields=["is_active"])
    return membership
