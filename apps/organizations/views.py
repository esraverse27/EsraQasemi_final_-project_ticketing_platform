"""نمایه‌های سازمان."""
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Organization, OrganizationMembership
from .permissions import CanViewOrManageOrganization
from .selectors.organizations import (
    memberships_for_organization,
    organizations_visible_to,
)
from .serializers import (
    OrganizationMembershipCreateSerializer,
    OrganizationMembershipSerializer,
    OrganizationSerializer,
)


class OrganizationListCreateView(generics.ListCreateAPIView):
    """فهرست سازمان‌های قابل مشاهده یا ایجاد سازمان جدید."""

    permission_classes = [IsAuthenticated]
    serializer_class = OrganizationSerializer
    queryset = Organization.objects.none()
    filterset_fields = ["status"]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Organization.objects.none()
        return organizations_visible_to(self.request.user)


class OrganizationDetailView(generics.RetrieveUpdateAPIView):
    """دریافت سازمان یا به‌روزرسانی آن توسط مالک/مدیر."""

    permission_classes = [IsAuthenticated, CanViewOrManageOrganization]
    serializer_class = OrganizationSerializer
    queryset = Organization.objects.none()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Organization.objects.none()
        return organizations_visible_to(self.request.user)


class OrganizationMembersView(generics.ListCreateAPIView):
    """فهرست اعضای سازمان یا افزودن عضو جدید."""

    permission_classes = [IsAuthenticated, CanViewOrManageOrganization]
    queryset = OrganizationMembership.objects.none()

    def get_organization(self):
        if not hasattr(self, "_organization"):
            organization = get_object_or_404(
                Organization, pk=self.kwargs["pk"]
            )
            self.check_object_permissions(self.request, organization)
            self._organization = organization
        return self._organization

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return OrganizationMembership.objects.none()
        return memberships_for_organization(self.get_organization())

    def get_serializer_class(self):
        if self.request.method == "POST":
            return OrganizationMembershipCreateSerializer
        return OrganizationMembershipSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.kwargs.get("pk") and not getattr(self, "swagger_fake_view", False):
            context["organization"] = self.get_organization()
        return context

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = serializer.save()
        output = OrganizationMembershipSerializer(
            membership, context=self.get_serializer_context()
        )
        return Response(output.data, status=status.HTTP_201_CREATED)
