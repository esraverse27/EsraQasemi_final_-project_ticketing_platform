"""Order admin."""
from django.contrib import admin

from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = [
        "ticket_type",
        "session",
        "seat",
        "ticket_title",
        "unit_price",
        "quantity",
        "total_price",
    ]


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = [
        "order_number",
        "user",
        "status",
        "total_amount",
        "currency",
        "created_at",
    ]
    list_filter = ["status", "currency"]
    search_fields = ["order_number", "user__email", "customer_email"]
    readonly_fields = ["order_number", "subtotal", "service_fee", "total_amount", "paid_at"]
    inlines = [OrderItemInline]


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ["order", "ticket_title", "unit_price", "quantity", "total_price"]
    search_fields = ["ticket_title", "order__order_number"]
