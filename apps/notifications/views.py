"""نمایه‌های اعلان (محدود به مالک)."""
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Notification
from .selectors.notifications import notifications_for_user
from .serializers import NotificationSerializer


class NotificationListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer
    filterset_fields = ["notification_type", "channel", "is_read"]
    ordering_fields = ["created_at", "sent_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Notification.objects.none()
        return notifications_for_user(self.request.user)


class NotificationDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Notification.objects.none()
        return notifications_for_user(self.request.user)


class NotificationMarkReadView(generics.GenericAPIView):
    """یکی از اعلان‌های خود کاربر را خوانده علامت‌گذاری می‌کند."""

    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer

    def post(self, request, pk):
        if getattr(self, "swagger_fake_view", False):
            return Response(status=status.HTTP_200_OK)
        notification = get_object_or_404(
            notifications_for_user(request.user), pk=pk
        )
        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=["is_read", "updated_at"])
        return Response(NotificationSerializer(notification).data, status=status.HTTP_200_OK)
