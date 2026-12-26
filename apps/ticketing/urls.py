from django.urls import path

from .views import (
    MyReservationListView,
    ReservationCancelView,
    ReservationCreateView,
    ReservationDetailView,
    SessionAvailabilityView,
    SessionTicketTypeListCreateView,
    TicketCheckInView,
    TicketDetailView,
    TicketListView,
    TicketTypeDetailView,
    TicketTypeSeatAssignView,
    TicketValidateView,
)

app_name = "ticketing"

urlpatterns = [
    path("sessions/<uuid:session_id>/ticket-types/", SessionTicketTypeListCreateView.as_view(), name="session-ticket-types"),
    path("ticket-types/<uuid:pk>/", TicketTypeDetailView.as_view(), name="ticket-type-detail"),
    path("ticket-types/<uuid:pk>/seats/", TicketTypeSeatAssignView.as_view(), name="ticket-type-assign-seats"),
    path("sessions/<uuid:session_id>/ticket-availability/", SessionAvailabilityView.as_view(), name="session-ticket-availability"),
    path("sessions/<uuid:session_id>/reservations/", ReservationCreateView.as_view(), name="reservation-create"),
    path("reservations/me/", MyReservationListView.as_view(), name="reservation-me"),
    path("reservations/<uuid:pk>/", ReservationDetailView.as_view(), name="reservation-detail"),
    path("reservations/<uuid:pk>/cancel/", ReservationCancelView.as_view(), name="reservation-cancel"),
    path("tickets/", TicketListView.as_view(), name="ticket-list"),
    path("tickets/<uuid:pk>/", TicketDetailView.as_view(), name="ticket-detail"),
    path("tickets/validate/", TicketValidateView.as_view(), name="ticket-validate"),
    path("tickets/check-in/", TicketCheckInView.as_view(), name="ticket-check-in"),
]
