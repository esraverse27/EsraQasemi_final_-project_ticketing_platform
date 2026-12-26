"""سریالایزرهای سفارش."""
from rest_framework import serializers

from apps.accounts.permissions import is_platform_admin
from apps.ticketing.models import TicketReservation

from .models import Order, OrderItem
from .services.orders import create_order_from_reservation


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = [
            "id",
            "ticket_type",
            "session",
            "seat",
            "ticket_title",
            "unit_price",
            "quantity",
            "total_price",
        ]
        read_only_fields = fields


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    session_title = serializers.CharField(
        source="reservation.session.event.title", read_only=True, allow_null=True
    )

    class Meta:
        model = Order
        fields = [
            "id",
            "order_number",
            "user",
            "reservation",
            "session_title",
            "subtotal",
            "discount_amount",
            "service_fee",
            "total_amount",
            "currency",
            "status",
            "customer_email",
            "customer_phone",
            "paid_at",
            "items",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        # Customer contact details are only for the buyer or platform staff,
        # not every member of the organization that owns the event.
        if not (user and (is_platform_admin(user) or user.id == instance.user_id)):
            data.pop("customer_email", None)
            data.pop("customer_phone", None)
        return data


class OrderCreateSerializer(serializers.Serializer):
    reservation_id = serializers.UUIDField()
    customer_email = serializers.EmailField(required=False)
    customer_phone = serializers.CharField(
        max_length=20, required=False, allow_blank=True
    )

    def validate_reservation_id(self, value):
        if not TicketReservation.objects.filter(pk=value).exists():
            raise serializers.ValidationError("رزرو یافت نشد.")
        return value

    def create(self, validated_data):
        reservation = TicketReservation.objects.get(pk=validated_data["reservation_id"])
        return create_order_from_reservation(
            actor=self.context["request"].user,
            reservation=reservation,
            customer_email=validated_data.get("customer_email"),
            customer_phone=validated_data.get("customer_phone"),
        )
