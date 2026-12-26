"""سریالایزرهای سازمان."""
from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Organization, OrganizationMembership, OrganizationMembershipRole
from .services.organizations import add_organization_member, create_organization

User = get_user_model()


class OrganizationSerializer(serializers.ModelSerializer):
    member_count = serializers.IntegerField(source="memberships.count", read_only=True)

    class Meta:
        model = Organization
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "logo",
            "email",
            "phone_number",
            "website",
            "address",
            "status",
            "member_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "slug",
            "status",
            "member_count",
            "created_at",
            "updated_at",
        ]

    def create(self, validated_data):
        request = self.context["request"]
        return create_organization(actor=request.user, **validated_data)


class MembershipUserSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "phone_number"]


class OrganizationMembershipSerializer(serializers.ModelSerializer):
    user = MembershipUserSerializer(read_only=True)
    role_label = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = OrganizationMembership
        fields = ["id", "user", "role", "role_label", "is_active", "joined_at"]


class OrganizationMembershipCreateSerializer(serializers.Serializer):
    user_id = serializers.UUIDField()
    role = serializers.ChoiceField(
        choices=OrganizationMembershipRole.choices,
        default=OrganizationMembershipRole.EVENT_EDITOR,
    )

    def validate_user_id(self, value):
        try:
            user = User.objects.get(pk=value, is_active=True)
        except User.DoesNotExist:
            raise serializers.ValidationError("کاربر فعال یافت نشد.")
        return user

    def validate(self, attrs):
        organization = self.context["organization"]
        user = attrs["user_id"]
        if OrganizationMembership.objects.filter(
            organization=organization, user=user
        ).exists():
            raise serializers.ValidationError(
                {"user_id": "این کاربر قبلاً عضو سازمان است."}
            )
        return attrs

    def create(self, validated_data):
        return add_organization_member(
            organization=self.context["organization"],
            actor=self.context["request"].user,
            user=validated_data["user_id"],
            role=validated_data["role"],
        )
