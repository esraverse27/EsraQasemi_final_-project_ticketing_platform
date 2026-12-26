"""Simple Persian RTL browser UI and its local MOCK payment confirmation."""
import pytest
from django.contrib.staticfiles import finders
from django.test import override_settings

from apps.payments.models import PaymentStatus
from apps.ticketing.models import Ticket

pytestmark = pytest.mark.django_db


def test_ui_renders_persian_rtl_page_with_static_assets(api_client):
    response = api_client.get("/")
    assert response.status_code == 200
    html = response.content.decode("utf-8")
    assert 'lang="fa" dir="rtl"' in html
    assert "سامانه بلیت‌فروشی" in html
    assert "static/ui/app.js" in html
    assert "static/ui/style.css" in html
    assert finders.find("ui/app.js")
    assert finders.find("ui/style.css")


@override_settings(DEBUG=True, PAYMENT_PROVIDER="MOCK")
def test_demo_confirm_payment_uses_signed_webhook_and_issues_tickets(
    api_client, phase5_buyer, phase5_payment
):
    login = api_client.post(
        "/api/v1/auth/login/",
        {"email": phase5_buyer.email, "password": "Str0ngPass!234"},
    )
    assert login.status_code == 200
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")

    response = api_client.post(
        "/demo/confirm-payment/", {"payment_id": str(phase5_payment.id)}, format="json"
    )
    assert response.status_code == 200
    assert response.json()["status"] == PaymentStatus.SUCCESS

    phase5_payment.refresh_from_db()
    assert phase5_payment.status == PaymentStatus.SUCCESS
    assert Ticket.objects.filter(order_item__order=phase5_payment.order).exists()

    # Idempotent: replaying the confirmation does not duplicate tickets.
    again = api_client.post(
        "/demo/confirm-payment/", {"payment_id": str(phase5_payment.id)}, format="json"
    )
    assert again.status_code == 200
    assert again.json()["duplicate"] is True
    assert Ticket.objects.filter(order_item__order=phase5_payment.order).count() == 2


@override_settings(DEBUG=True, PAYMENT_PROVIDER="MOCK")
def test_demo_confirm_payment_forbids_other_users_payment(
    api_client, phase5_other_buyer, phase5_payment
):
    login = api_client.post(
        "/api/v1/auth/login/",
        {"email": phase5_other_buyer.email, "password": "Str0ngPass!234"},
    )
    assert login.status_code == 200
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")

    response = api_client.post(
        "/demo/confirm-payment/", {"payment_id": str(phase5_payment.id)}, format="json"
    )
    assert response.status_code == 403


@override_settings(DEBUG=False, PAYMENT_PROVIDER="MOCK")
def test_demo_confirm_payment_disabled_outside_debug(
    api_client, phase5_buyer, phase5_payment
):
    api_client.force_authenticate(user=phase5_buyer)
    response = api_client.post(
        "/demo/confirm-payment/", {"payment_id": str(phase5_payment.id)}, format="json"
    )
    assert response.status_code == 404
