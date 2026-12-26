"""سریالایزرهای اعلان."""
from rest_framework import serializers

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = [
            "id",
            "title",
            "message",
            "notification_type",
            "channel",
            "is_read",
            "sent_at",
            "created_at",
        ]
        read_only_fields = fields
