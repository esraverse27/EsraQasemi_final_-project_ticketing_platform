"""سریالایزرهای مکان‌ها."""
from rest_framework import serializers

from .models import Hall, Seat, SeatingPlan, Venue
from .services.venues import add_seats, create_hall, create_seating_plan, create_venue, update_hall, update_venue


class VenueSerializer(serializers.ModelSerializer):
    owner_organization_name = serializers.CharField(
        source="owner_organization.name", read_only=True, allow_null=True, default=None
    )

    class Meta:
        model = Venue
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "address",
            "city",
            "country",
            "latitude",
            "longitude",
            "owner_organization",
            "owner_organization_name",
            "capacity",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "slug", "owner_organization_name", "created_at", "updated_at"]

    def create(self, validated_data):
        return create_venue(actor=self.context["request"].user, **validated_data)

    def update(self, instance, validated_data):
        return update_venue(actor=self.context["request"].user, venue=instance, **validated_data)


class HallSerializer(serializers.ModelSerializer):
    venue_name = serializers.CharField(source="venue.name", read_only=True)

    class Meta:
        model = Hall
        fields = [
            "id",
            "venue",
            "venue_name",
            "name",
            "capacity",
            "description",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "venue", "venue_name", "created_at", "updated_at"]

    def create(self, validated_data):
        return create_hall(
            actor=self.context["request"].user,
            venue=self.context["venue"],
            **validated_data,
        )

    def update(self, instance, validated_data):
        return update_hall(actor=self.context["request"].user, hall=instance, **validated_data)


class SeatSerializer(serializers.ModelSerializer):
    class Meta:
        model = Seat
        fields = ["id", "section", "row", "seat_number", "seat_type", "is_active"]
        read_only_fields = ["id"]


class SeatingPlanSerializer(serializers.ModelSerializer):
    seat_count = serializers.IntegerField(source="seats.count", read_only=True)

    class Meta:
        model = SeatingPlan
        fields = [
            "id",
            "hall",
            "name",
            "version",
            "layout_data",
            "is_active",
            "seat_count",
            "created_at",
        ]
        read_only_fields = ["id", "hall", "version", "created_at"]


class SeatingPlanCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    layout_data = serializers.JSONField(required=False, default=dict)
    is_active = serializers.BooleanField(required=False, default=True)
    copy_seats_from = serializers.UUIDField(required=False, allow_null=True)

    def validate_copy_seats_from(self, value):
        if value is None:
            return None
        try:
            plan = SeatingPlan.objects.select_related("hall").get(pk=value)
        except SeatingPlan.DoesNotExist:
            raise serializers.ValidationError("نقشه صندلی مبدأ یافت نشد.")
        target_hall = self.context.get("hall")
        if target_hall is not None and plan.hall_id != target_hall.id:
            raise serializers.ValidationError(
                "نقشه صندلی مبدأ باید متعلق به همین سالن باشد."
            )
        return plan

    def create(self, validated_data):
        return create_seating_plan(
            actor=self.context["request"].user,
            hall=self.context["hall"],
            **validated_data,
        )


class SeatBulkCreateSerializer(serializers.Serializer):
    seats = SeatSerializer(many=True)

    def create(self, validated_data):
        return add_seats(
            actor=self.context["request"].user,
            seating_plan=self.context["seating_plan"],
            seats_data=validated_data["seats"],
        )
