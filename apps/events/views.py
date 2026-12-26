"""نمایه‌های رویدادها و جلسات."""
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import is_platform_admin

from .models import Event, EventCategory, EventSession, EventStatus, SessionStatus
from .selectors.events import (
    events_visible_to,
    session_detail_queryset,
    sessions_for_event,
)
from .serializers import (
    EventActionSerializer,
    EventCategorySerializer,
    EventListSerializer,
    EventSerializer,
    EventSessionSerializer,
    SessionAvailabilitySerializer,
)
from .services.events import (
    approve_event,
    cancel_event,
    cancel_session,
    complete_event,
    postpone_session,
    publish_event,
    reject_event,
    set_session_on_sale,
    submit_event,
)
from apps.ticketing.services.ticketing import get_availability


class EventCategoryListView(generics.ListAPIView):
    permission_classes = [IsAuthenticatedOrReadOnly]
    serializer_class = EventCategorySerializer
    queryset = EventCategory.objects.filter(is_active=True)
    pagination_class = None


class EventListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticatedOrReadOnly]
    queryset = Event.objects.none()
    filterset_fields = ["status", "visibility", "organization", "category"]
    search_fields = ["title", "description", "short_description"]
    ordering_fields = ["created_at", "published_at", "title"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Event.objects.none()
        return events_visible_to(self.request.user, for_listing=True)

    def get_serializer_class(self):
        if self.request.method == "POST":
            return EventSerializer
        return EventListSerializer


class EventDetailView(generics.RetrieveAPIView):
    """نمای جزئیات عمومی بر اساس slug."""

    permission_classes = [IsAuthenticatedOrReadOnly]
    serializer_class = EventSerializer
    lookup_field = "slug"
    queryset = Event.objects.none()

    @extend_schema(operation_id="events_retrieve_by_slug")
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Event.objects.none()
        return events_visible_to(self.request.user)


class EventUpdateView(generics.RetrieveUpdateAPIView):
    """نمای مدیریتی برگزارکننده/مدیر بر اساس شناسه."""

    permission_classes = [IsAuthenticated]
    serializer_class = EventSerializer
    queryset = Event.objects.none()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Event.objects.none()
        return events_visible_to(self.request.user)


class EventActionView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = EventActionSerializer
    action_name = ""

    def post(self, request, pk):
        event = get_object_or_404(events_visible_to(request.user), pk=pk)
        serializer = EventActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data.get("reason", "")

        actions = {
            "submit": lambda: submit_event(actor=request.user, event=event),
            "approve": lambda: approve_event(actor=request.user, event=event),
            "reject": lambda: reject_event(actor=request.user, event=event, reason=reason),
            "publish": lambda: publish_event(actor=request.user, event=event),
            "cancel": lambda: cancel_event(actor=request.user, event=event, reason=reason),
            "complete": lambda: complete_event(actor=request.user, event=event),
        }
        handler = actions[self.action_name]
        event = handler()
        return Response(EventSerializer(event, context={"request": request}).data)


class EventSessionListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticatedOrReadOnly]
    serializer_class = EventSessionSerializer
    queryset = EventSession.objects.none()

    def get_event(self):
        if not hasattr(self, "_event"):
            self._event = get_object_or_404(events_visible_to(self.request.user), pk=self.kwargs["event_id"])
        return self._event

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return EventSession.objects.none()
        event = self.get_event()
        public_only = not (
            self.request.user.is_authenticated
            and (
                is_platform_admin(self.request.user)
                or event.organization.memberships.filter(user=self.request.user, is_active=True).exists()
            )
        )
        return sessions_for_event(event, public_only=public_only)

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if "event_id" in self.kwargs and not getattr(self, "swagger_fake_view", False):
            ctx["event"] = self.get_event()
        return ctx


class SessionDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticatedOrReadOnly]
    serializer_class = EventSessionSerializer
    queryset = EventSession.objects.none()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return EventSession.objects.none()
        return session_detail_queryset().filter(
            pk__in=EventSession.objects.filter(
                event__in=events_visible_to(self.request.user)
            ).values("pk")
        )


class SessionActionView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = EventActionSerializer
    action_name = ""

    def post(self, request, pk):
        session = get_object_or_404(session_detail_queryset(), pk=pk)
        # ensure caller can see it (and service checks manage permission)
        get_object_or_404(events_visible_to(request.user), pk=session.event_id)
        serializer = EventActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data.get("reason", "")
        actions = {
            "on-sale": lambda: set_session_on_sale(actor=request.user, session=session),
            "cancel": lambda: cancel_session(actor=request.user, session=session, reason=reason),
            "postpone": lambda: postpone_session(actor=request.user, session=session, reason=reason),
        }
        session = actions[self.action_name]()
        return Response(EventSessionSerializer(session, context={"request": request}).data)


class SessionAvailabilityView(APIView):
    permission_classes = [IsAuthenticatedOrReadOnly]
    serializer_class = SessionAvailabilitySerializer

    def get(self, request, pk):
        session = get_object_or_404(
            session_detail_queryset(), pk=pk, event__status=EventStatus.PUBLISHED
        )
        # public can only see public/unlisted published events
        visible = events_visible_to(request.user).filter(pk=session.event_id).exists()
        if not visible:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        seat_count = None
        if session.seating_plan_id:
            seat_count = session.seating_plan.seats.filter(is_active=True).count()
        now = timezone.now()
        is_on_sale = (
            session.status == SessionStatus.ON_SALE
            and session.event.status == EventStatus.PUBLISHED
            and session.sales_start_at <= now <= session.sales_end_at
        )
        payload = {
            "session_id": session.id,
            "status": session.status,
            "hall_capacity": session.hall.capacity,
            "seat_count": seat_count,
            "sales_start_at": session.sales_start_at,
            "sales_end_at": session.sales_end_at,
            "is_on_sale": is_on_sale,
        }
        return Response(SessionAvailabilitySerializer(payload).data)
