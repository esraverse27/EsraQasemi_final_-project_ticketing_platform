"""Phase 7: client-facing messages, labels, and API docs are in Persian."""
import re

import pytest
from django.conf import settings
from django.utils.translation import gettext as _

from apps.events.models import EventStatus
from apps.notifications.models import (
    Notification,
    NotificationChannel,
    NotificationType,
)
from apps.payments.models import PaymentStatus
from apps.ticketing.models import TicketStatus

pytestmark = pytest.mark.django_db

PERSIAN_RE = re.compile(r"[\u0600-\u06FF]")


def _has_persian(text):
    return bool(PERSIAN_RE.search(str(text)))


def test_language_and_framework_messages_are_persian(api_client):
    assert settings.LANGUAGE_CODE == "fa"
    assert _has_persian(_("This field may not be blank."))
    assert _has_persian(_("Token is invalid or expired"))
    assert _has_persian(_("No active account found with the given credentials"))

    unauth = api_client.get("/api/v1/orders/")
    assert unauth.status_code == 401
    assert _has_persian(unauth.data["detail"])

    login = api_client.post(
        "/api/v1/auth/login/",
        {"email": "missing@example.com", "password": "wrong-password"},
    )
    assert login.status_code == 401
    assert _has_persian(login.data["detail"])

    register = api_client.post("/api/v1/auth/register/", {})
    assert register.status_code == 400
    assert all(_has_persian(msg) for msg in register.data["email"])


def test_custom_permission_and_validation_errors_are_persian(
    auth_client, phase5_buyer, phase5_order, phase5_payment, payment_webhook_payload, post_webhook
):
    # Custom permission / validation exceptions raised from services.
    buyer_client = auth_client(phase5_buyer)
    forbidden = buyer_client.post("/api/v1/tickets/validate/", {"qr_token": "any-token"})
    assert forbidden.status_code == 403
    assert "باکس‌آفیس" in str(forbidden.data["detail"])

    bad_sig = post_webhook(payment_webhook_payload(phase5_payment), signature="bad")
    assert bad_sig.status_code == 403
    assert _has_persian(str(bad_sig.data["detail"]))

    ok = post_webhook(payment_webhook_payload(phase5_payment))
    assert ok.status_code == 200

    mismatch = post_webhook(
        payment_webhook_payload(phase5_payment, event_id="evt_amount_mismatch", amount="1.00")
    )
    assert mismatch.status_code == 400
    assert _has_persian(str(mismatch.data))


def test_notification_titles_and_bodies_are_persian(
    phase5_buyer, phase5_payment, payment_webhook_payload, post_webhook
):
    response = post_webhook(payment_webhook_payload(phase5_payment))
    assert response.status_code == 200
    notifications = list(Notification.objects.filter(user=phase5_buyer))
    assert notifications
    for notification in notifications:
        assert _has_persian(notification.title)
        assert _has_persian(notification.message)


def test_choice_labels_are_persian_while_values_stay_english():
    for enum in (EventStatus, PaymentStatus, TicketStatus, NotificationType, NotificationChannel):
        for value, label in enum.choices:
            assert value == value.upper() and value.isascii()
            assert _has_persian(label)


def test_openapi_schema_is_persian_with_english_enum_values():
    from drf_spectacular.generators import SchemaGenerator

    schema = SchemaGenerator().get_schema(request=None, public=True)
    assert "بلیت‌فروشی" in schema["info"]["title"]
    assert _has_persian(schema["info"]["description"])

    ticket_status = schema["components"]["schemas"]["TicketStatusEnum"]
    assert "VALID" in ticket_status["enum"]
    assert all(value.isascii() for value in ticket_status["enum"])
