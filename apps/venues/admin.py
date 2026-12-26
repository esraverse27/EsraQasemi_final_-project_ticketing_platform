"""Venue admin configuration."""
from django.contrib import admin

from .models import Hall, Seat, SeatingPlan, Venue


class HallInline(admin.TabularInline):
    model = Hall
    extra = 0
    fields = ["name", "capacity", "description"]


@admin.register(Venue)
class VenueAdmin(admin.ModelAdmin):
    list_display = ["name", "city", "country", "capacity", "status", "owner_organization"]
    list_filter = ["status", "city", "country"]
    search_fields = ["name", "slug", "city", "address"]
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ["created_at", "updated_at"]
    autocomplete_fields = ["owner_organization"]
    inlines = [HallInline]


@admin.register(Hall)
class HallAdmin(admin.ModelAdmin):
    list_display = ["name", "venue", "capacity"]
    list_filter = ["venue"]
    search_fields = ["name", "venue__name"]
    autocomplete_fields = ["venue"]
    readonly_fields = ["created_at", "updated_at"]


@admin.register(SeatingPlan)
class SeatingPlanAdmin(admin.ModelAdmin):
    list_display = ["name", "hall", "version", "is_active", "created_at"]
    list_filter = ["is_active", "hall"]
    search_fields = ["name", "hall__name"]
    readonly_fields = ["created_at"]


@admin.register(Seat)
class SeatAdmin(admin.ModelAdmin):
    list_display = ["section", "row", "seat_number", "seat_type", "seating_plan", "is_active"]
    list_filter = ["seat_type", "is_active"]
    search_fields = ["section", "row", "seat_number", "seating_plan__name"]
