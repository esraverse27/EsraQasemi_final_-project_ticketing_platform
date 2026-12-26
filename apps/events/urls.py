from django.urls import path

from .views import (
    EventActionView,
    EventCategoryListView,
    EventDetailView,
    EventListCreateView,
    EventSessionListCreateView,
    EventUpdateView,
    SessionActionView,
    SessionAvailabilityView,
    SessionDetailView,
)

app_name = "events"

urlpatterns = [
    path("event-categories/", EventCategoryListView.as_view(), name="event-category-list"),
    path("events/", EventListCreateView.as_view(), name="event-list-create"),
    path("events/<uuid:pk>/", EventUpdateView.as_view(), name="event-update"),
    path("events/<slug:slug>/", EventDetailView.as_view(), name="event-detail"),
    path("events/<uuid:pk>/submit/", EventActionView.as_view(action_name="submit"), name="event-submit"),
    path("events/<uuid:pk>/approve/", EventActionView.as_view(action_name="approve"), name="event-approve"),
    path("events/<uuid:pk>/reject/", EventActionView.as_view(action_name="reject"), name="event-reject"),
    path("events/<uuid:pk>/publish/", EventActionView.as_view(action_name="publish"), name="event-publish"),
    path("events/<uuid:pk>/cancel/", EventActionView.as_view(action_name="cancel"), name="event-cancel"),
    path("events/<uuid:pk>/complete/", EventActionView.as_view(action_name="complete"), name="event-complete"),
    path("events/<uuid:event_id>/sessions/", EventSessionListCreateView.as_view(), name="event-sessions"),
    path("sessions/<uuid:pk>/", SessionDetailView.as_view(), name="session-detail"),
    path("sessions/<uuid:pk>/on-sale/", SessionActionView.as_view(action_name="on-sale"), name="session-on-sale"),
    path("sessions/<uuid:pk>/cancel/", SessionActionView.as_view(action_name="cancel"), name="session-cancel"),
    path("sessions/<uuid:pk>/postpone/", SessionActionView.as_view(action_name="postpone"), name="session-postpone"),
    path("sessions/<uuid:pk>/availability/", SessionAvailabilityView.as_view(), name="session-availability"),
]
