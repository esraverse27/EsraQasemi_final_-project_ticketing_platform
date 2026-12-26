from django.urls import path

from .views import (
    HallDetailView,
    HallSeatingPlanListCreateView,
    SeatingPlanSeatListCreateView,
    VenueDetailView,
    VenueHallListCreateView,
    VenueListCreateView,
)

app_name = "venues"

urlpatterns = [
    path("venues/", VenueListCreateView.as_view(), name="venue-list-create"),
    path("venues/<uuid:pk>/", VenueDetailView.as_view(), name="venue-detail"),
    path("venues/<uuid:venue_id>/halls/", VenueHallListCreateView.as_view(), name="venue-halls"),
    path("halls/<uuid:pk>/", HallDetailView.as_view(), name="hall-detail"),
    path("halls/<uuid:hall_id>/seating-plans/", HallSeatingPlanListCreateView.as_view(), name="hall-seating-plans"),
    path("seating-plans/<uuid:plan_id>/seats/", SeatingPlanSeatListCreateView.as_view(), name="seating-plan-seats"),
]
