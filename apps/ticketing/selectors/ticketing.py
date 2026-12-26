"""Ticketing selectors."""
from django.utils import timezone

from ..models import ReservationStatus, TicketReservation, TicketType


def ticket_types_for_session(session):
    return (
        TicketType.objects.filter(session=session)
        .select_related("session", "session__event", "session__event__organization")
        .order_by("price", "name")
    )


def reservations_for_user(user):
    return (
        TicketReservation.objects.filter(user=user)
        .select_related("session", "session__event")
        .prefetch_related("items", "items__ticket_type", "items__seat")
        .order_by("-created_at")
    )


def active_reservations_for_user(user):
    now = timezone.now()
    return reservations_for_user(user).filter(
        status=ReservationStatus.ACTIVE,
        expires_at__gt=now,
    )
