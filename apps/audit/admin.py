"""Append-only audit log admin."""
from django.contrib import admin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ["action", "actor", "content_type", "object_id", "created_at"]
    list_filter = ["action", "content_type", "created_at"]
    search_fields = ["action", "object_id", "actor__email"]
    readonly_fields = [
        "id",
        "actor",
        "action",
        "content_type",
        "object_id",
        "ip_address",
        "changes",
        "created_at",
    ]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
