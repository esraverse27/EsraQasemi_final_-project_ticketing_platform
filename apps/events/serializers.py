"""سریالایزرهای رویداد."""
from rest_framework import serializers

from .models import Event, EventCategory, EventSession
from .services.events import (
    approve_event,
    cancel_event,
    cancel_session,
    create_event,
    create_session,
    postpone_session,
    publish_event,
    reject_event,
    submit_event,
    update_event,
    update_session,
)


class EventCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = EventCategory
        fields = ["id", "name", "slug", "description", "is_active"]


class EventSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True)

    class Meta:
        model = Event
        fields = [
            "id",
            "organization",
            "organization_name",
            "category",
            "category_name",
            "title",
            "slug",
            "description",
            "short_description",
            "poster",
            "cover_image",
            "duration_minutes",
            "age_limit",
            "language",
            "status",
            "visibility",
            "published_at",
            "created_by",
            "created_by_email",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "slug",
            "status",
            "published_at",
            "created_by",
            "created_by_email",
            "organization_name",
            "category_name",
            "created_at",
            "updated_at",
        ]

    def validate_organization(self, value):
        # ensure exists; object-level permission is checked in service
        return value

    def create(self, validated_data):
        return create_event(actor=self.context["request"].user, **validated_data)

    def update(self, instance, validated_data):
        # organization/category changes are not allowed through normal update
        validated_data.pop("organization", None)
        return update_event(actor=self.context["request"].user, event=instance, **validated_data)


class EventListSerializer(EventSerializer):
    """سریالایزر سبک‌تر برای نمای فهرست."""

    class Meta(EventSerializer.Meta):
        fields = [
            "id",
            "organization",
            "organization_name",
            "category",
            "category_name",
            "title",
            "slug",
            "short_description",
            "poster",
            "duration_minutes",
            "age_limit",
            "language",
            "status",
            "visibility",
            "published_at",
            "created_at",
        ]


class EventActionSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class EventSessionSerializer(serializers.ModelSerializer):
    event_title = serializers.CharField(source="event.title", read_only=True)
    hall_name = serializers.CharField(source="hall.name", read_only=True)
    venue_name = serializers.CharField(source="hall.venue.name", read_only=True)

    class Meta:
        model = EventSession
        fields = [
            "id",
            "event",
            "event_title",
            "hall",
            "hall_name",
            "venue_name",
            "seating_plan",
            "starts_at",
            "ends_at",
            "doors_open_at",
            "sales_start_at",
            "sales_end_at",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "event",
            "event_title",
            "hall_name",
            "venue_name",
            "status",
            "created_at",
            "updated_at",
        ]

    def create(self, validated_data):
        return create_session(
            actor=self.context["request"].user,
            event=self.context["event"],
            **validated_data,
        )

    def update(self, instance, validated_data):
        validated_data.pop("event", None)
        return update_session(actor=self.context["request"].user, session=instance, **validated_data)


class SessionAvailabilitySerializer(serializers.Serializer):
    session_id = serializers.UUIDField()
    status = serializers.CharField()
    hall_capacity = serializers.IntegerField()
    seat_count = serializers.IntegerField(allow_null=True)
    sales_start_at = serializers.DateTimeField()
    sales_end_at = serializers.DateTimeField()
    is_on_sale = serializers.BooleanField()
