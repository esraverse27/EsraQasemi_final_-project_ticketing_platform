"""Organization-scoped authorization helpers and permission classes."""
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.permissions import is_authenticated, is_platform_admin

from .models import OrganizationMembership, OrganizationMembershipRole

MANAGER_ROLES = (
    OrganizationMembershipRole.OWNER,
    OrganizationMembershipRole.MANAGER,
)


def get_membership(user, organization):
    """Return the active membership of ``user`` in ``organization``, if any."""
    if not is_authenticated(user):
        return None
    return OrganizationMembership.objects.filter(
        organization=organization,
        user=user,
        is_active=True,
    ).first()


def is_organization_member(user, organization) -> bool:
    return is_platform_admin(user) or get_membership(user, organization) is not None


def is_organization_manager(user, organization) -> bool:
    if is_platform_admin(user):
        return True
    membership = get_membership(user, organization)
    return membership is not None and membership.role in MANAGER_ROLES


def can_assign_role(actor, organization, role) -> bool:
    """Owners may assign any role; managers only editorial roles."""
    if is_platform_admin(actor):
        return True
    membership = get_membership(actor, organization)
    if membership is None:
        return False
    if membership.role == OrganizationMembershipRole.OWNER:
        return True
    if membership.role == OrganizationMembershipRole.MANAGER:
        return role in (
            OrganizationMembershipRole.EVENT_EDITOR,
            OrganizationMembershipRole.BOX_OFFICE,
        )
    return False


class CanViewOrManageOrganization(BasePermission):
    """Members may read; owners/managers may modify."""

    message = "شما به این سازمان دسترسی ندارید."

    def has_object_permission(self, request, view, obj):
        organization = getattr(obj, "organization", obj)
        if request.method in SAFE_METHODS:
            return is_organization_member(request.user, organization)
        return is_organization_manager(request.user, organization)
