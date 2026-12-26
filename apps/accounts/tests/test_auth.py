"""Authentication, registration, and current-user endpoint tests."""
import pytest
from django.contrib.auth import get_user_model

from conftest import DEFAULT_PASSWORD

pytestmark = pytest.mark.django_db

User = get_user_model()

REGISTER_URL = "/api/v1/auth/register/"
LOGIN_URL = "/api/v1/auth/login/"
REFRESH_URL = "/api/v1/auth/token/refresh/"
LOGOUT_URL = "/api/v1/auth/logout/"
ME_URL = "/api/v1/users/me/"


def test_register_creates_customer_with_profile(api_client):
    response = api_client.post(
        REGISTER_URL,
        {
            "email": "New.Customer@Example.COM",
            "password": DEFAULT_PASSWORD,
            "first_name": "New",
            "last_name": "Customer",
            "phone_number": "0700123456",
        },
    )

    assert response.status_code == 201
    user = User.objects.get(email="new.customer@example.com")
    assert user.check_password(DEFAULT_PASSWORD)
    assert user.groups.filter(name="CUSTOMER").exists()
    assert user.profile is not None
    assert response.data["email"] == "new.customer@example.com"
    assert "password" not in response.data


def test_register_rejects_duplicate_email_case_insensitively(api_client, make_user):
    make_user("existing@example.com")

    response = api_client.post(
        REGISTER_URL,
        {"email": "EXISTING@example.com", "password": DEFAULT_PASSWORD},
    )

    assert response.status_code == 400
    assert "email" in response.data


def test_register_rejects_weak_password(api_client):
    response = api_client.post(
        REGISTER_URL,
        {"email": "weak@example.com", "password": "password"},
    )

    assert response.status_code == 400
    assert "password" in response.data


def test_login_and_fetch_current_user(api_client, make_user):
    make_user("login@example.com")

    login = api_client.post(
        LOGIN_URL,
        {"email": "login@example.com", "password": DEFAULT_PASSWORD},
    )
    assert login.status_code == 200
    assert "access" in login.data
    assert "refresh" in login.data

    client = api_client
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
    me = client.get(ME_URL)

    assert me.status_code == 200
    assert me.data["email"] == "login@example.com"


def test_me_requires_authentication(api_client):
    response = api_client.get(ME_URL)

    assert response.status_code == 401


def test_update_current_user_and_profile(api_client, make_user):
    user = make_user("update@example.com")

    login = api_client.post(
        LOGIN_URL,
        {"email": "update@example.com", "password": DEFAULT_PASSWORD},
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")

    response = api_client.patch(
        ME_URL,
        {
            "first_name": "Updated",
            "phone_number": "0700999888",
            "profile": {"birth_date": "1990-05-01", "national_id": "N-123"},
        },
        format="json",
    )

    assert response.status_code == 200
    user.refresh_from_db()
    user.profile.refresh_from_db()
    assert user.first_name == "Updated"
    assert user.phone_number == "0700999888"
    assert user.profile.birth_date.isoformat() == "1990-05-01"
    assert user.profile.national_id == "N-123"


def test_logout_blacklists_refresh_token(api_client, make_user):
    make_user("logout@example.com")
    login = api_client.post(
        LOGIN_URL,
        {"email": "logout@example.com", "password": DEFAULT_PASSWORD},
    )
    access = login.data["access"]
    refresh = login.data["refresh"]

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    logout = api_client.post(LOGOUT_URL, {"refresh": refresh}, format="json")
    assert logout.status_code == 205

    api_client.credentials()
    refreshed = api_client.post(REFRESH_URL, {"refresh": refresh}, format="json")
    assert refreshed.status_code == 401


def test_phone_number_must_be_unique(api_client, make_user):
    make_user("first@example.com", phone_number="0700111222")

    response = api_client.post(
        REGISTER_URL,
        {
            "email": "second@example.com",
            "password": DEFAULT_PASSWORD,
            "phone_number": "0700111222",
        },
    )

    assert response.status_code == 400
    assert "phone_number" in response.data
