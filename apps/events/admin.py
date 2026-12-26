"""Event admin configuration."""
from django.contrib import admin

from .models import Event, EventCategory, EventSession


@admin.register(EventCategory)
class EventCategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["name", "slug"]
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ["title", "organization", "category", "status", "visibility", "created_at"]
    list_filter = ["status", "visibility", "category"]
    search_fields = ["title", "slug", "organization__name"]
    readonly_fields = ["slug", "published_at", "created_at", "updated_at"]
    autocomplete_fields = ["organization", "category", "created_by"]


@admin.register(EventSession)
class EventSessionAdmin(admin.ModelAdmin):
    list_display = ["event", "hall", "starts_at", "ends_at", "status"]
    list_filter = ["status", "hall__venue"]
    search_fields = ["event__title", "hall__name"]
    autocomplete_fields = ["event", "hall", "seating_plan"]
    readonly_fields = ["created_at", "updated_at"]
