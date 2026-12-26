"""Event selectors."""
from django.db.models import Q

from apps.accounts.permissions import is_platform_admin

from ..models import Event, EventCategory, EventSession, EventStatus, EventVisibility, SessionStatus


def categories_queryset():
    return EventCategory.objects.filter(is_active=True)


def public_events_queryset():
    return Event.objects.filter(
        status=EventStatus.PUBLISHED,
        visibility__in=[EventVisibility.PUBLIC, EventVisibility.UNLISTED],
    ).select_related("organization", "category", "created_by")


def events_visible_to(user, *, for_listing=False):
    qs = Event.objects.select_related("organization", "category", "created_by")
    if is_platform_admin(user):
        return qs
    public_visibility = (
        [EventVisibility.PUBLIC] if for_listing
        else [EventVisibility.PUBLIC, EventVisibility.UNLISTED]
    )
    if not user or not user.is_authenticated:
        return qs.filter(status=EventStatus.PUBLISHED, visibility__in=public_visibility)
    return qs.filter(
        Q(status=EventStatus.PUBLISHED, visibility__in=public_visibility)
        | Q(organization__memberships__user=user, organization__memberships__is_active=True)
    ).distinct()


def sessions_for_event(event, *, public_only=False):
    qs = EventSession.objects.filter(event=event).select_related(
        "event", "event__organization", "hall", "hall__venue", "seating_plan"
    )
    if public_only:
        qs = qs.exclude(status__in=[SessionStatus.CANCELLED])
    return qs


def session_detail_queryset():
    return EventSession.objects.select_related(
        "event", "event__organization", "hall", "hall__venue", "seating_plan"
    )
