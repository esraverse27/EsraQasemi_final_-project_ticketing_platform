"""Concurrency tests for reservations.

These tests are only meaningful on PostgreSQL because SQLite does not provide
the same row-locking/concurrency behavior used by the reservation service.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from django.db import close_old_connections, connection
from django.utils import timezone

from apps.events.models import EventCategory, EventVisibility, SessionStatus
from apps.events.services.events import approve_event, create_event, create_session, publish_event, set_session_on_sale, submit_event
from apps.organizations.services.organizations import create_organization
from apps.ticketing.models import ReservationItem, TicketReservation
from apps.ticketing.services.ticketing import create_reservation, create_ticket_type
from apps.venues.services.venues import create_hall, create_venue

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(connection.vendor != "postgresql", reason="Requires PostgreSQL for select_for_update concurrency guarantees."),
]


def _make_sellable_session(owner, staff):
    org = create_organization(
        actor=owner,
        name="Conc Org",
        email="conc-org@example.com",
        phone_number="0744444444",
    )
    venue = create_venue(
        actor=owner,
        owner_organization=org,
        name="Conc Venue",
        address="1 St",
        city="Lagos",
        country="Nigeria",
        capacity=100,
    )
    hall = create_hall(actor=owner, venue=venue, name="Hall", capacity=100)
    category = EventCategory.objects.create(name="Conc", slug="conc")
    event = create_event(
        actor=owner,
        organization=org,
        category=category,
        title="Conc Event",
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
    )
    return set_session_on_sale(actor=owner, session=session)


def test_concurrent_general_admission_reservations_do_not_oversell(
    make_user, make_platform_admin
):
    owner = make_user("conc-owner@example.com")
    staff = make_platform_admin("conc-staff@example.com")
    buyer1 = make_user("conc-buyer1@example.com")
    buyer2 = make_user("conc-buyer2@example.com")
    session = _make_sellable_session(owner, staff)
    tt = create_ticket_type(
        actor=owner,
        session=session,
        name="GA",
        price="10.00",
        currency="USD",
        capacity=1,
        min_per_order=1,
        max_per_order=1,
    )

    results = []

    def attempt(user):
        close_old_connections()
        try:
            r = create_reservation(actor=user, session=session, items=[{"ticket_type_id": tt.id, "quantity": 1}])
            return ("ok", r.id)
        except Exception as exc:  # noqa: BLE001
            return ("err", exc.__class__.__name__)
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as ex:
        futures = [ex.submit(attempt, buyer1), ex.submit(attempt, buyer2)]
        for f in futures:
            results.append(f.result())

    oks = [r for r in results if r[0] == "ok"]
    errs = [r for r in results if r[0] == "err"]
    assert len(oks) == 1
    assert len(errs) == 1
    assert TicketReservation.objects.count() == 1
    assert ReservationItem.objects.count() == 1
