"""Smoke tests for custom-user admin integration."""
import pytest

pytestmark = pytest.mark.django_db


def test_admin_user_list_and_add_pages_load(admin_client):
    assert admin_client.get("/admin/accounts/user/").status_code == 200
    assert admin_client.get("/admin/accounts/user/add/").status_code == 200


def test_admin_organization_pages_load(admin_client):
    assert admin_client.get("/admin/organizations/organization/").status_code == 200
    assert admin_client.get("/admin/organizations/organization/add/").status_code == 200
