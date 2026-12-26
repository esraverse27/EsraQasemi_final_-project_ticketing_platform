"""Notification read queries."""
from ..models import Notification


def notifications_for_user(user):
    if not user or not user.is_authenticated:
        return Notification.objects.none()
    return Notification.objects.filter(user=user).order_by("-created_at")
