"""نمایه‌های مکان‌ها."""
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticatedOrReadOnly
from rest_framework.response import Response

from .models import Hall, Seat, SeatingPlan, Venue
from .selectors.venues import (
    halls_for_venue,
    seating_plans_for_hall,
    seats_for_seating_plan,
    venues_visible_to,
)
from .serializers import (
    HallSerializer,
    SeatBulkCreateSerializer,
    SeatSerializer,
    SeatingPlanCreateSerializer,
    SeatingPlanSerializer,
    VenueSerializer,
)


class VenueListCreateView(generics.ListCreateAPIView):
    serializer_class = VenueSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]
    queryset = Venue.objects.none()
    filterset_fields = ["status", "city", "country", "owner_organization"]
    search_fields = ["name", "city", "country", "description"]
    ordering_fields = ["name", "created_at", "capacity"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Venue.objects.none()
        return venues_visible_to(self.request.user)

    def perform_create(self, serializer):
        serializer.save()


class VenueDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = VenueSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]
    queryset = Venue.objects.none()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Venue.objects.none()
        return venues_visible_to(self.request.user)


class VenueHallListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticatedOrReadOnly]
    serializer_class = HallSerializer
    queryset = Hall.objects.none()

    def get_venue(self):
        if not hasattr(self, "_venue"):
            self._venue = get_object_or_404(
                venues_visible_to(self.request.user), pk=self.kwargs["venue_id"]
            )
        return self._venue

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Hall.objects.none()
        return halls_for_venue(self.get_venue())

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if "venue_id" in self.kwargs and not getattr(self, "swagger_fake_view", False):
            ctx["venue"] = self.get_venue()
        return ctx


class HallDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = HallSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]
    queryset = Hall.objects.none()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Hall.objects.none()
        return Hall.objects.filter(
            venue__in=venues_visible_to(self.request.user)
        ).select_related("venue")


class HallSeatingPlanListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticatedOrReadOnly]
    queryset = SeatingPlan.objects.none()

    def get_hall(self):
        if not hasattr(self, "_hall"):
            self._hall = get_object_or_404(
                Hall.objects.filter(
                    venue__in=venues_visible_to(self.request.user)
                ).select_related("venue"),
                pk=self.kwargs["hall_id"],
            )
        return self._hall

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return SeatingPlan.objects.none()
        return seating_plans_for_hall(self.get_hall())

    def get_serializer_class(self):
        if self.request.method == "POST":
            return SeatingPlanCreateSerializer
        return SeatingPlanSerializer

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if "hall_id" in self.kwargs and not getattr(self, "swagger_fake_view", False):
            ctx["hall"] = self.get_hall()
        return ctx

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        plan = serializer.save()
        return Response(SeatingPlanSerializer(plan).data, status=status.HTTP_201_CREATED)


class SeatingPlanSeatListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticatedOrReadOnly]
    queryset = Seat.objects.none()

    def get_plan(self):
        if not hasattr(self, "_plan"):
            self._plan = get_object_or_404(
                SeatingPlan.objects.filter(
                    hall__venue__in=venues_visible_to(self.request.user)
                ).select_related("hall__venue"),
                pk=self.kwargs["plan_id"],
            )
        return self._plan

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Seat.objects.none()
        return seats_for_seating_plan(self.get_plan())

    def get_serializer_class(self):
        if self.request.method == "POST":
            return SeatBulkCreateSerializer
        return SeatSerializer

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if "plan_id" in self.kwargs and not getattr(self, "swagger_fake_view", False):
            ctx["seating_plan"] = self.get_plan()
        return ctx

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        seats = serializer.save()
        return Response(SeatSerializer(seats, many=True).data, status=status.HTTP_201_CREATED)
