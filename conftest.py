"""Shared pytest fixtures."""
import hashlib
import hmac
import json
from datetime import timedelta

import pytest
from django.conf import settings
from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.roles import Role
from apps.events.models import EventCategory, EventVisibility, SessionStatus
from apps.events.services.events import (
    approve_event,
    create_event,
    create_session,
    publish_event,
    set_session_on_sale,
    submit_event,
)
from apps.orders.services.orders import create_order_from_reservation
from apps.organizations.services.organizations import create_organization
from apps.payments.services.payments import initiate_payment
from apps.ticketing.services.ticketing import create_reservation, create_ticket_type
from apps.venues.services.venues import (
    add_seats,
    create_hall,
    create_seating_plan,
    create_venue,
)

DEFAULT_PASSWORD = "Str0ngPass!234"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def make_user(db, django_user_model):
    def _make_user(email, password=DEFAULT_PASSWORD, **extra_fields):
        return django_user_model.objects.create_user(
            email=email, password=password, **extra_fields
        )

    return _make_user


@pytest.fixture
def make_platform_admin(make_user):
    """Create a user with the explicit ADMIN business role."""

    def _make_admin(email, **extra_fields):
        user = make_user(email, **extra_fields)
        group, _ = Group.objects.get_or_create(name=Role.ADMIN)
        user.groups.add(group)
        return user

    return _make_admin


@pytest.fixture
def auth_client():
    """Return a factory that authenticates an APIClient as a given user."""

    def _auth_client(user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    return _auth_client


# ---------------------------------------------------------------------------
# Phase 5 (orders/payments) fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def phase5_owner(make_user):
    return make_user("orders-owner@example.com")


@pytest.fixture
def phase5_staff(make_platform_admin):
    return make_platform_admin("orders-admin@example.com")


@pytest.fixture
def phase5_buyer(make_user):
    return make_user("orders-buyer@example.com")


@pytest.fixture
def phase5_other_buyer(make_user):
    return make_user("orders-other@example.com")


@pytest.fixture
def phase5_organization(phase5_owner):
    return create_organization(
        actor=phase5_owner,
        name="Orders Org",
        email="orders-org@example.com",
        phone_number="0744444444",
    )


@pytest.fixture
def phase5_session(phase5_owner, phase5_staff, phase5_organization):
    category = EventCategory.objects.create(name="Orders Show", slug="orders-show")
    venue = create_venue(
        actor=phase5_owner,
        owner_organization=phase5_organization,
        name="Orders Venue",
        address="9 Main",
        city="Lagos",
        country="Nigeria",
        capacity=500,
    )
    hall = create_hall(actor=phase5_owner, venue=venue, name="Main", capacity=200)
    plan = create_seating_plan(actor=phase5_owner, hall=hall, name="Default")
    add_seats(
        actor=phase5_owner,
        seating_plan=plan,
        seats_data=[
            {"section": "A", "row": "1", "seat_number": "1"},
            {"section": "A", "row": "1", "seat_number": "2"},
        ],
    )
    event = create_event(
        actor=phase5_owner,
        organization=phase5_organization,
        category=category,
        title="Orderable Show",
        description="A show used by order/payment tests.",
        visibility=EventVisibility.PUBLIC,
    )
    submit_event(actor=phase5_owner, event=event)
    approve_event(actor=phase5_staff, event=event)
    publish_event(actor=phase5_owner, event=event)
    now = timezone.now()
    session = create_session(
        actor=phase5_owner,
        event=event,
        hall=hall,
        seating_plan=plan,
        starts_at=now + timedelta(days=5),
        ends_at=now + timedelta(days=5, hours=2),
        sales_start_at=now - timedelta(hours=1),
        sales_end_at=now + timedelta(days=4),
        status=SessionStatus.SCHEDULED,
    )
    return set_session_on_sale(actor=phase5_owner, session=session)


@pytest.fixture
def phase5_ticket_type(phase5_owner, phase5_session):
    return create_ticket_type(
        actor=phase5_owner,
        session=phase5_session,
        name="Regular",
        price="50.00",
        currency="USD",
        capacity=50,
        min_per_order=1,
        max_per_order=10,
    )


@pytest.fixture
def phase5_reservation(phase5_buyer, phase5_session, phase5_ticket_type):
    return create_reservation(
        actor=phase5_buyer,
        session=phase5_session,
        items=[{"ticket_type_id": phase5_ticket_type.id, "quantity": 2}],
    )


@pytest.fixture
def phase5_order(phase5_buyer, phase5_reservation):
    return create_order_from_reservation(actor=phase5_buyer, reservation=phase5_reservation)


@pytest.fixture
def phase5_payment(phase5_buyer, phase5_order):
    return initiate_payment(actor=phase5_buyer, order=phase5_order)


@pytest.fixture
def payment_webhook_payload():
    """Build a well-formed gateway callback payload for a payment."""

    def _build(payment, **overrides):
        payload = {
            "event_id": "evt_1",
            "type": "payment.succeeded",
            "status": "SUCCESS",
            "payment_id": str(payment.id),
            "amount": str(payment.amount),
            "currency": payment.currency,
        }
        payload.update(overrides)
        return payload

    return _build


@pytest.fixture
def post_webhook(api_client):
    """Post a signed webhook payload to the mock provider endpoint."""

    def _post(payload, *, provider="MOCK", signature=None, **extra):
        raw = json.dumps(payload).encode("utf-8")
        if signature is None:
            signature = hmac.new(
                settings.PAYMENT_WEBHOOK_SECRET.encode("utf-8"),
                raw,
                hashlib.sha256,
            ).hexdigest()
        return api_client.post(
            f"/api/v1/payments/webhooks/{provider}/",
            data=raw,
            content_type="application/json",
            HTTP_X_PAYMENT_SIGNATURE=signature,
            **extra,
        )

    return _post
