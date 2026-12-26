"""Admin registration for notifications."""
from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "notification_type", "channel", "is_read", "sent_at", "created_at")
    list_filter = ("notification_type", "channel", "is_read")
    search_fields = ("title", "user__email")
    readonly_fields = ("id", "created_at", "updated_at", "sent_at")
