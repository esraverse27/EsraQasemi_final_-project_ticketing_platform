"""Ticketing admin."""
from django.contrib import admin

from .models import (
    ReservationItem,
    SessionSeatAllocation,
    Ticket,
    TicketReservation,
    TicketType,
    TicketTypeSeat,
)


@admin.register(TicketType)
class TicketTypeAdmin(admin.ModelAdmin):
    list_display = ["name", "session", "price", "currency", "capacity", "is_active"]
    list_filter = ["is_active", "currency"]
    search_fields = ["name", "session__event__title"]
    autocomplete_fields = ["session"]


@admin.register(TicketTypeSeat)
class TicketTypeSeatAdmin(admin.ModelAdmin):
    list_display = ["ticket_type", "session", "seat"]
    search_fields = ["ticket_type__name", "seat__seat_number"]
    autocomplete_fields = ["ticket_type", "session", "seat"]


class ReservationItemInline(admin.TabularInline):
    model = ReservationItem
    extra = 0
    readonly_fields = ["ticket_type", "seat", "quantity", "unit_price"]


@admin.register(TicketReservation)
class TicketReservationAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "session", "status", "expires_at", "created_at"]
    list_filter = ["status"]
    search_fields = ["user__email", "session__event__title"]
    inlines = [ReservationItemInline]


@admin.register(SessionSeatAllocation)
class SessionSeatAllocationAdmin(admin.ModelAdmin):
    list_display = ["session", "seat", "status", "reservation", "created_at"]
    list_filter = ["status"]
    search_fields = ["session__event__title", "seat__seat_number"]


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = [
        "ticket_code",
        "session",
        "seat",
        "status",
        "issued_at",
        "checked_in_at",
    ]
    list_filter = ["status"]
    search_fields = ["ticket_code", "qr_token", "session__event__title"]
    readonly_fields = ["id", "ticket_code", "qr_token", "issued_at", "created_at", "updated_at"]

    def has_delete_permission(self, request, obj=None):
        return False
