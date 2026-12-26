"""Regression tests for sensitive-data exposure and auth rate limiting."""
import pytest
from django.core.cache import cache

from apps.accounts.throttles import LoginRateThrottle

pytestmark = pytest.mark.django_db


def test_payment_response_hides_provider_metadata_and_retry_key(
    auth_client, phase5_buyer, phase5_payment
):
    response = auth_client(phase5_buyer).get(f"/api/v1/payments/{phase5_payment.id}/")

    assert response.status_code == 200
    assert "gateway_response" not in response.data
    assert "idempotency_key" not in response.data
    assert response.data["provider_transaction_id"] == phase5_payment.provider_transaction_id


def test_order_contact_details_hidden_from_organization_members(
    auth_client, phase5_buyer, phase5_owner, phase5_order
):
    # The buyer sees their own contact details.
    owner_view = auth_client(phase5_buyer).get(f"/api/v1/orders/{phase5_order.id}/")
    assert owner_view.status_code == 200
    assert "customer_email" in owner_view.data

    # A separate org member with visibility into the order must not see PII.
    other_view = auth_client(phase5_owner).get(f"/api/v1/orders/{phase5_order.id}/")
    assert other_view.status_code == 200
    assert "customer_email" not in other_view.data
    assert "customer_phone" not in other_view.data


def test_login_throttle_cannot_be_bypassed_by_authenticated_caller(
    api_client, make_user, monkeypatch
):
    # SimpleRateThrottle binds THROTTLE_RATES at import time.
    monkeypatch.setattr(LoginRateThrottle, "THROTTLE_RATES", {"login": "1/min"})
    cache.clear()
    make_user("throttle-user@example.com")
    user = make_user("authenticated-caller@example.com")
    from rest_framework_simplejwt.tokens import RefreshToken

    api_client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}"
    )

    first = api_client.post(
        "/api/v1/auth/login/",
        {"email": "throttle-user@example.com", "password": "Str0ngPass!234"},
        format="json",
    )
    second = api_client.post(
        "/api/v1/auth/login/",
        {"email": "throttle-user@example.com", "password": "Str0ngPass!234"},
        format="json",
    )

    assert first.status_code == 200
    assert second.status_code == 429
    cache.clear()
