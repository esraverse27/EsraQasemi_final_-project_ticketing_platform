"""Ticket read queries."""
from django.db.models import Q

from apps.accounts.permissions import is_platform_admin
from apps.organizations.models import OrganizationMembership

from ..models import Ticket
from ..permissions import VALIDATING_ORG_ROLES


def tickets_visible_to(user):
    """Tickets owned by the caller, or belonging to organizations they gate for."""
    qs = Ticket.objects.select_related(
        "session",
        "session__event",
        "session__event__organization",
        "seat",
        "order_item",
        "order_item__order",
    )
    if is_platform_admin(user):
        return qs
    if not user or not user.is_authenticated:
        return qs.none()
    org_ids = OrganizationMembership.objects.filter(
        user=user, is_active=True, role__in=VALIDATING_ORG_ROLES
    ).values("organization_id")
    return qs.filter(
        Q(order_item__order__user=user)
        | Q(session__event__organization_id__in=org_ids)
    ).distinct()
