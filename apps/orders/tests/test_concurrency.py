"""Concurrency tests for order creation.

These are only meaningful on PostgreSQL, where the reservation row is locked
while it is converted into an order.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from django.db import close_old_connections, connection
from django.utils import timezone

from apps.events.models import EventCategory, EventVisibility, SessionStatus
from apps.events.services.events import (
    approve_event,
    create_event,
    create_session,
    publish_event,
    set_session_on_sale,
    submit_event,
)
from apps.orders.models import Order
from apps.orders.services.orders import create_order_from_reservation
from apps.organizations.services.organizations import create_organization
from apps.ticketing.models import TicketReservation
from apps.ticketing.services.ticketing import create_reservation, create_ticket_type
from apps.venues.services.venues import create_hall, create_venue

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(
        connection.vendor != "postgresql",
        reason="Requires PostgreSQL for select_for_update concurrency guarantees.",
    ),
]


def test_concurrent_order_creation_creates_only_one_order(
    make_user, make_platform_admin
):
    owner = make_user("order-conc-owner@example.com")
    staff = make_platform_admin("order-conc-staff@example.com")
    buyer = make_user("order-conc-buyer@example.com")

    org = create_organization(
        actor=owner,
        name="Order Conc Org",
        email="order-conc-org@example.com",
        phone_number="0755555555",
    )
    venue = create_venue(
        actor=owner,
        owner_organization=org,
        name="Order Conc Venue",
        address="1 St",
        city="Lagos",
        country="Nigeria",
        capacity=100,
    )
    hall = create_hall(actor=owner, venue=venue, name="Hall", capacity=100)
    category = EventCategory.objects.create(name="Order Conc", slug="order-conc")
    event = create_event(
        actor=owner,
        organization=org,
        category=category,
        title="Order Conc Event",
        description="d",
        visibility=EventVisibility.PUBLIC,
    )
    submit_event(actor=owner, event=event)
    approve_event(actor=staff, event=event)
    publish_event(actor=owner, event=event)
    now = timezone.now()
    session = create_session(
        actor=owner,
        event=event,
        hall=hall,
        starts_at=now + timedelta(days=2),
        ends_at=now + timedelta(days=2, hours=2),
        sales_start_at=now - timedelta(hours=1),
        sales_end_at=now + timedelta(days=1),
        status=SessionStatus.SCHEDULED,
    )
    session = set_session_on_sale(actor=owner, session=session)
    ticket_type = create_ticket_type(
        actor=owner,
        session=session,
        name="GA",
        price="10.00",
        currency="USD",
        capacity=10,
    )
    reservation = create_reservation(
        actor=buyer,
        session=session,
        items=[{"ticket_type_id": ticket_type.id, "quantity": 1}],
    )

    def attempt():
        close_old_connections()
        try:
            locked = TicketReservation.objects.get(pk=reservation.pk)
            order = create_order_from_reservation(actor=buyer, reservation=locked)
            return ("ok", str(order.id))
        except Exception as exc:  # noqa: BLE001
            return ("err", exc.__class__.__name__)
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: attempt(), range(2)))

    assert len([r for r in results if r[0] == "ok"]) == 1
    assert len([r for r in results if r[0] == "err"]) == 1
    assert Order.objects.filter(reservation=reservation).count() == 1
