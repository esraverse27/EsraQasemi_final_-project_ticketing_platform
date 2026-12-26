"""نمایه‌های بلیت‌فروشی."""
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.throttles import TicketValidationRateThrottle
from apps.events.selectors.events import events_visible_to, session_detail_queryset

from .models import Ticket, TicketReservation, TicketType
from .permissions import CanValidateTickets
from .selectors.tickets import tickets_visible_to
from .selectors.ticketing import reservations_for_user, ticket_types_for_session
from .serializers import (
    ReservationCancelSerializer,
    ReservationCreateSerializer,
    ReservationSerializer,
    TicketQRTokenSerializer,
    TicketSerializer,
    TicketTypeSeatAssignSerializer,
    TicketTypeSerializer,
)
from .services.ticketing import get_availability
from .services.tickets import check_in_ticket, validate_ticket


class SessionTicketTypeListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticatedOrReadOnly]
    serializer_class = TicketTypeSerializer
    queryset = TicketType.objects.none()

    def get_session(self):
        if not hasattr(self, "_session"):
            # Must be able to see session's event.
            session = get_object_or_404(
                session_detail_queryset(), pk=self.kwargs["session_id"]
            )
            get_object_or_404(events_visible_to(self.request.user), pk=session.event_id)
            self._session = session
        return self._session

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TicketType.objects.none()
        return ticket_types_for_session(self.get_session())

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if "session_id" in self.kwargs and not getattr(self, "swagger_fake_view", False):
            ctx["session"] = self.get_session()
        return ctx


class TicketTypeDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticatedOrReadOnly]
    serializer_class = TicketTypeSerializer
    queryset = TicketType.objects.none()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TicketType.objects.none()
        return TicketType.objects.filter(
            session__event__in=events_visible_to(self.request.user)
        ).select_related("session", "session__event", "session__event__organization")


class TicketTypeSeatAssignView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = TicketTypeSeatAssignSerializer

    @extend_schema(
        request=TicketTypeSeatAssignSerializer,
        responses=inline_serializer(
            name="TicketTypeSeatAssignResponse",
            fields={
                "ticket_type": serializers.UUIDField(),
                "assigned_seat_ids": serializers.ListField(child=serializers.UUIDField()),
                "count": serializers.IntegerField(),
            },
        ),
    )
    def post(self, request, pk):
        ticket_type = get_object_or_404(
            TicketType.objects.select_related("session", "session__event", "session__event__organization"),
            pk=pk,
        )
        # visibility check
        get_object_or_404(events_visible_to(request.user), pk=ticket_type.session.event_id)
        serializer = TicketTypeSeatAssignSerializer(
            data=request.data,
            context={"request": request, "ticket_type": ticket_type},
        )
        serializer.is_valid(raise_exception=True)
        assignments = serializer.save()
        return Response(
            {
                "ticket_type": str(ticket_type.id),
                "assigned_seat_ids": [str(a.seat_id) for a in assignments],
                "count": assignments.count(),
            },
            status=status.HTTP_200_OK,
        )


class SessionAvailabilityView(APIView):
    permission_classes = [IsAuthenticatedOrReadOnly]

    @extend_schema(
        responses=inline_serializer(
            name="SessionTicketAvailabilityResponse",
            fields={
                "session_id": serializers.UUIDField(),
                "session_status": serializers.CharField(),
                "sales_start_at": serializers.DateTimeField(),
                "sales_end_at": serializers.DateTimeField(),
                "ticket_types": inline_serializer(
                    name="TicketTypeAvailability",
                    fields={
                        "ticket_type_id": serializers.UUIDField(),
                        "name": serializers.CharField(),
                        "price": serializers.DecimalField(max_digits=10, decimal_places=2),
                        "currency": serializers.CharField(),
                        "capacity": serializers.IntegerField(),
                        "available": serializers.IntegerField(),
                        "is_active": serializers.BooleanField(),
                        "has_seat_map": serializers.BooleanField(),
                        "sales_started": serializers.BooleanField(),
                        "sales_ended": serializers.BooleanField(),
                    },
                    many=True,
                ),
            },
        )
    )
    def get(self, request, session_id):
        session = get_object_or_404(session_detail_queryset(), pk=session_id)
        if not events_visible_to(request.user).filter(pk=session.event_id).exists():
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "session_id": str(session.id),
                "session_status": session.status,
                "sales_start_at": session.sales_start_at,
                "sales_end_at": session.sales_end_at,
                "ticket_types": [
                    {**item, "ticket_type_id": str(item["ticket_type_id"]), "price": str(item["price"])}
                    for item in get_availability(session=session)
                ],
            }
        )


class ReservationCreateView(generics.CreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ReservationCreateSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "reservation"

    def get_session(self):
        if not hasattr(self, "_session"):
            session = get_object_or_404(session_detail_queryset(), pk=self.kwargs["session_id"])
            get_object_or_404(events_visible_to(self.request.user), pk=session.event_id)
            self._session = session
        return self._session

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if "session_id" in self.kwargs and not getattr(self, "swagger_fake_view", False):
            ctx["session"] = self.get_session()
        return ctx

    @extend_schema(request=ReservationCreateSerializer, responses=ReservationSerializer)
    def post(self, request, *args, **kwargs):
        return self.create(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reservation = serializer.save()
        return Response(
            ReservationSerializer(reservation, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class MyReservationListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ReservationSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TicketReservation.objects.none()
        return reservations_for_user(self.request.user)


class ReservationDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ReservationSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TicketReservation.objects.none()
        return reservations_for_user(self.request.user)


class ReservationCancelView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ReservationCancelSerializer

    @extend_schema(request=ReservationCancelSerializer, responses=ReservationSerializer)
    def post(self, request, pk):
        reservation = get_object_or_404(
            TicketReservation.objects.prefetch_related("items", "items__ticket_type", "items__seat").select_related("session", "session__event"),
            pk=pk,
        )
        serializer = ReservationCancelSerializer(
            data={}, context={"request": request, "reservation": reservation}
        )
        serializer.is_valid(raise_exception=True)
        reservation = serializer.save()
        return Response(ReservationSerializer(reservation, context={"request": request}).data)


class TicketListView(generics.ListAPIView):
    """فهرست بلیت‌های قابل مشاهده برای کاربر (بلیت‌های خود یا سازمان گیت)."""

    permission_classes = [IsAuthenticated]
    serializer_class = TicketSerializer
    filterset_fields = ["status", "session"]
    ordering_fields = ["issued_at", "checked_in_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Ticket.objects.none()
        return tickets_visible_to(self.request.user)


class TicketDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = TicketSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Ticket.objects.none()
        return tickets_visible_to(self.request.user)


class TicketValidateView(APIView):
    """اعتبارسنجی فقط‌خواندنی کد QR برای کارکنان مجاز گیت/باکس‌آفیس."""

    permission_classes = [CanValidateTickets]
    throttle_classes = [TicketValidationRateThrottle]
    serializer_class = TicketQRTokenSerializer

    @extend_schema(request=TicketQRTokenSerializer, responses=TicketSerializer)
    def post(self, request):
        serializer = TicketQRTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ticket = validate_ticket(
            qr_token=serializer.validated_data["qr_token"], actor=request.user
        )
        return Response(TicketSerializer(ticket, context={"request": request}).data)


class TicketCheckInView(APIView):
    """مصرف یک‌باره و اتمیک بلیت (فقط کارکنان گیت/باکس‌آفیس)."""

    permission_classes = [CanValidateTickets]
    throttle_classes = [TicketValidationRateThrottle]
    serializer_class = TicketQRTokenSerializer

    @extend_schema(request=TicketQRTokenSerializer, responses=TicketSerializer)
    def post(self, request):
        serializer = TicketQRTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ticket = check_in_ticket(
            qr_token=serializer.validated_data["qr_token"],
            actor=request.user,
            ip_address=request.META.get("REMOTE_ADDR"),
        )
        return Response(TicketSerializer(ticket, context={"request": request}).data)
