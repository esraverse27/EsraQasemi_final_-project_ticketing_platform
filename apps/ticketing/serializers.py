"""سریالایزرهای بلیت‌فروشی."""
from rest_framework import serializers

from apps.events.models import EventSession

from .models import ReservationItem, Ticket, TicketReservation, TicketType
from .services.ticketing import (
    assign_seats_to_ticket_type,
    cancel_reservation,
    create_reservation,
    create_ticket_type,
    update_ticket_type,
)


class TicketTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = TicketType
        fields = [
            "id",
            "session",
            "name",
            "description",
            "price",
            "currency",
            "capacity",
            "min_per_order",
            "max_per_order",
            "sales_start_at",
            "sales_end_at",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "session", "created_at", "updated_at"]

    def create(self, validated_data):
        return create_ticket_type(
            actor=self.context["request"].user,
            session=self.context["session"],
            **validated_data,
        )

    def update(self, instance, validated_data):
        return update_ticket_type(
            actor=self.context["request"].user,
            ticket_type=instance,
            **validated_data,
        )


class TicketTypeSeatAssignSerializer(serializers.Serializer):
    seat_ids = serializers.ListField(
        child=serializers.UUIDField(), allow_empty=False
    )

    def save(self, **kwargs):
        return assign_seats_to_ticket_type(
            actor=self.context["request"].user,
            ticket_type=self.context["ticket_type"],
            seat_ids=self.validated_data["seat_ids"],
        )


class ReservationItemInputSerializer(serializers.Serializer):
    ticket_type_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1, required=False, default=1)
    seat_id = serializers.UUIDField(required=False, allow_null=True)


class ReservationCreateSerializer(serializers.Serializer):
    items = ReservationItemInputSerializer(many=True)

    def validate_items(self, value):
        if not value:
            raise serializers.ValidationError("حداقل یک آیتم لازم است.")
        return value

    def create(self, validated_data):
        return create_reservation(
            actor=self.context["request"].user,
            session=self.context["session"],
            items=validated_data["items"],
        )


class ReservationItemSerializer(serializers.ModelSerializer):
    ticket_type_name = serializers.CharField(source="ticket_type.name", read_only=True)

    class Meta:
        model = ReservationItem
        fields = [
            "id",
            "ticket_type",
            "ticket_type_name",
            "seat",
            "quantity",
            "unit_price",
        ]


class ReservationSerializer(serializers.ModelSerializer):
    items = ReservationItemSerializer(many=True, read_only=True)
    session_title = serializers.CharField(source="session.event.title", read_only=True)

    class Meta:
        model = TicketReservation
        fields = [
            "id",
            "user",
            "session",
            "session_title",
            "status",
            "expires_at",
            "items",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ReservationCancelSerializer(serializers.Serializer):
    def save(self, **kwargs):
        return cancel_reservation(
            actor=self.context["request"].user,
            reservation=self.context["reservation"],
        )


class TicketSerializer(serializers.ModelSerializer):
    """جزئیات بلیت صادرشده؛ کد QR حاوی هیچ اطلاعات شخصی مشتری نیست."""

    event_title = serializers.CharField(source="session.event.title", read_only=True)
    seat_label = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = [
            "id",
            "ticket_code",
            "qr_token",
            "event_title",
            "session",
            "seat",
            "seat_label",
            "holder_name",
            "status",
            "issued_at",
            "checked_in_at",
        ]
        read_only_fields = fields

    def get_seat_label(self, obj) -> str | None:
        return str(obj.seat) if obj.seat_id else None


class TicketQRTokenSerializer(serializers.Serializer):
    qr_token = serializers.CharField(max_length=128, trim_whitespace=True)

    def validate_qr_token(self, value):
        token = value.strip()
        if not token:
            raise serializers.ValidationError("این فیلد نمی‌تواند خالی باشد.")
        return token
