from apps.accounts.permissions import is_platform_admin

from ..models import Organization, OrganizationMembership


def organizations_visible_to(user):
    """Platform admins see every organization; everyone else sees memberships."""
    queryset = Organization.objects.all()
    if is_platform_admin(user):
        return queryset
    return queryset.filter(
        memberships__user=user,
        memberships__is_active=True,
    ).distinct()


def memberships_for_organization(organization):
    return OrganizationMembership.objects.filter(
        organization=organization
    ).select_related("user")
