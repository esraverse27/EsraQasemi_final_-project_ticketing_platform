"""Order read queries."""
from django.db.models import Q

from apps.accounts.permissions import is_platform_admin

from ..models import Order


def orders_visible_to(user):
    """Orders visible to the caller: own, their org's, or all for admins."""
    qs = Order.objects.select_related(
        "user",
        "reservation",
        "reservation__session",
        "reservation__session__event",
        "reservation__session__event__organization",
    ).prefetch_related("items", "items__ticket_type", "items__seat")
    if is_platform_admin(user):
        return qs
    if not user or not user.is_authenticated:
        return qs.none()
    return qs.filter(
        Q(user=user)
        | Q(
            reservation__session__event__organization__memberships__user=user,
            reservation__session__event__organization__memberships__is_active=True,
        )
    ).distinct()
