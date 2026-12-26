"""Venue and seating selectors."""
from django.db.models import Q

from apps.accounts.permissions import is_platform_admin

from ..models import Hall, Seat, SeatingPlan, Venue, VenueStatus


def venues_visible_to(user):
    queryset = Venue.objects.select_related("owner_organization")
    if is_platform_admin(user):
        return queryset
    if not user or not user.is_authenticated:
        return queryset.filter(status=VenueStatus.ACTIVE)
    return queryset.filter(
        Q(status=VenueStatus.ACTIVE)
        | Q(owner_organization__memberships__user=user, owner_organization__memberships__is_active=True)
    ).distinct()


def halls_for_venue(venue):
    return Hall.objects.filter(venue=venue).select_related("venue")


def seating_plans_for_hall(hall):
    return SeatingPlan.objects.filter(hall=hall).select_related("hall", "hall__venue")


def seats_for_seating_plan(seating_plan):
    return Seat.objects.filter(seating_plan=seating_plan)
