"""Organization admin configuration."""
from django import forms
from django.contrib import admin

from .models import Organization, OrganizationMembership


class OrganizationAdminForm(forms.ModelForm):
    website = forms.URLField(assume_scheme="https", required=False)

    class Meta:
        model = Organization
        fields = "__all__"


class OrganizationMembershipInline(admin.TabularInline):
    model = OrganizationMembership
    extra = 0
    autocomplete_fields = ["user"]
    fields = ["user", "role", "is_active", "joined_at"]
    readonly_fields = ["joined_at"]


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    form = OrganizationAdminForm
    list_display = ["name", "status", "email", "phone_number", "created_at"]
    list_filter = ["status", "created_at"]
    search_fields = ["name", "slug", "email", "phone_number"]
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ["created_at", "updated_at"]
    inlines = [OrganizationMembershipInline]


@admin.register(OrganizationMembership)
class OrganizationMembershipAdmin(admin.ModelAdmin):
    list_display = ["organization", "user", "role", "is_active", "joined_at"]
    list_filter = ["role", "is_active"]
    search_fields = ["organization__name", "user__email"]
    autocomplete_fields = ["organization", "user"]
    readonly_fields = ["joined_at"]
