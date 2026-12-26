"""Authorization for ticket validation and check-in."""
from rest_framework.permissions import BasePermission

from apps.accounts.permissions import has_role, is_platform_admin
from apps.accounts.roles import Role
from apps.organizations.models import OrganizationMembership, OrganizationMembershipRole

VALIDATING_ORG_ROLES = (
    OrganizationMembershipRole.OWNER,
    OrganizationMembershipRole.MANAGER,
    OrganizationMembershipRole.BOX_OFFICE,
)


def can_validate_tickets(user, *, organization=None) -> bool:
    """Return True for platform admins, platform box-office, or org gate staff."""
    if not user or not user.is_authenticated:
        return False
    if is_platform_admin(user) or has_role(user, Role.BOX_OFFICE):
        return True
    qs = OrganizationMembership.objects.filter(
        user=user, is_active=True, role__in=VALIDATING_ORG_ROLES
    )
    if organization is not None:
        qs = qs.filter(organization=organization)
    return qs.exists()


class CanValidateTickets(BasePermission):
    message = "فقط کارکنان مجاز گیت یا باکس‌آفیس می‌توانند بلیت‌ها را اعتبارسنجی کنند."

    def has_permission(self, request, view):
        return can_validate_tickets(request.user)
