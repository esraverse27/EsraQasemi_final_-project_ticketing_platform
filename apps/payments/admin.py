"""Payment admin."""
from django.contrib import admin

from .models import Payment, PaymentEvent, Refund


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "order",
        "provider",
        "amount",
        "currency",
        "status",
        "created_at",
    ]
    list_filter = ["provider", "status", "currency"]
    search_fields = ["order__order_number", "provider_transaction_id", "idempotency_key"]
    readonly_fields = ["idempotency_key", "gateway_response", "paid_at"]


@admin.register(Refund)
class RefundAdmin(admin.ModelAdmin):
    list_display = ["id", "payment", "amount", "status", "requested_by", "created_at"]
    list_filter = ["status"]
    search_fields = ["payment__order__order_number", "provider_refund_id"]
    readonly_fields = ["provider_refund_id"]


@admin.register(PaymentEvent)
class PaymentEventAdmin(admin.ModelAdmin):
    list_display = ["provider_event_id", "payment", "event_type", "status", "created_at"]
    list_filter = ["event_type", "status"]
    search_fields = ["provider_event_id", "payment__order__order_number"]
    readonly_fields = ["provider_event_id", "payload"]
