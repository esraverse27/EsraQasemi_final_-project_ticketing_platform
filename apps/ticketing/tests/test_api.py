"""Ticketing API tests (Phase 4)."""
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.events.services.events import approve_event, create_event, publish_event, submit_event
from apps.events.models import EventCategory, EventVisibility, SessionStatus
from apps.organizations.models import OrganizationMembershipRole
from apps.organizations.services.organizations import add_organization_member, create_organization
from apps.ticketing.models import ReservationStatus, SessionSeatAllocation, TicketReservation, TicketType
from apps.ticketing.services.ticketing import create_reservation, create_ticket_type, expire_due_reservations
from apps.venues.services.venues import add_seats, create_hall, create_seating_plan, create_venue

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(make_user):
    return make_user("t-owner@example.com")


@pytest.fixture
def editor(make_user):
    return make_user("t-editor@example.com")


@pytest.fixture
def buyer(make_user):
    return make_user("buyer@example.com")


@pytest.fixture
def staff(make_platform_admin):
    return make_platform_admin("t-staff@example.com")


@pytest.fixture
def organization(owner, editor):
    org = create_organization(
        actor=owner,
        name="Ticket Org",
        email="ticket-org@example.com",
        phone_number="0733333333",
    )
    add_organization_member(
        organization=org,
        actor=owner,
        user=editor,
        role=OrganizationMembershipRole.EVENT_EDITOR,
    )
    return org


@pytest.fixture
def category():
    return EventCategory.objects.create(name="Concert", slug="concert")


@pytest.fixture
def venue_hall_plan(owner, organization):
    venue = create_venue(
        actor=owner,
        owner_organization=organization,
        name="Ticket Venue",
        address="7 Main",
        city="Lagos",
        country="Nigeria",
        capacity=500,
    )
    hall = create_hall(actor=owner, venue=venue, name="Main", capacity=200)
    plan = create_seating_plan(actor=owner, hall=hall, name="Default")
    seats = add_seats(
        actor=owner,
        seating_plan=plan,
        seats_data=[
            {"section": "A", "row": "1", "seat_number": "1"},
            {"section": "A", "row": "1", "seat_number": "2"},
            {"section": "A", "row": "1", "seat_number": "3"},
        ],
    )
    return venue, hall, plan, seats


@pytest.fixture
def published_session(owner, editor, staff, organization, category, venue_hall_plan):
    _, hall, plan, _ = venue_hall_plan
    event = create_event(
        actor=editor,
        organization=organization,
        category=category,
        title="Live Show",
        description="Desc",
        visibility=EventVisibility.PUBLIC,
    )
    submit_event(actor=owner, event=event)
    approve_event(actor=staff, event=event)
    publish_event(actor=owner, event=event)
    # create session via service path through API would be fine, but use ORM-level via API in tests below; here create directly
    from apps.events.services.events import create_session, set_session_on_sale
    now = timezone.now()
    session = create_session(
        actor=owner,
        event=event,
        hall=hall,
        seating_plan=plan,
        starts_at=now + timedelta(days=5),
        ends_at=now + timedelta(days=5, hours=2),
        sales_start_at=now - timedelta(hours=1),
        sales_end_at=now + timedelta(days=4),
        status=SessionStatus.SCHEDULED,
    )
    # create_session ignores status; set on sale properly
    session = set_session_on_sale(actor=owner, session=session)
    return session


def test_manager_creates_ticket_type(auth_client, owner, published_session):
    response = auth_client(owner).post(
        f"/api/v1/sessions/{published_session.id}/ticket-types/",
        {
            "name": "Regular",
            "price": "50.00",
            "currency": "USD",
            "capacity": 100,
            "min_per_order": 1,
            "max_per_order": 5,
        },
        format="json",
    )

    assert response.status_code == 201
    assert response.data["name"] == "Regular"
    assert TicketType.objects.filter(session=published_session).count() == 1


def test_non_manager_cannot_create_ticket_type(auth_client, buyer, published_session):
    response = auth_client(buyer).post(
        f"/api/v1/sessions/{published_session.id}/ticket-types/",
        {
            "name": "Regular",
            "price": "50.00",
            "currency": "USD",
            "capacity": 100,
            "min_per_order": 1,
            "max_per_order": 5,
        },
        format="json",
    )

    assert response.status_code == 403


def test_general_admission_reservation_holds_inventory(auth_client, owner, buyer, published_session):
    tt = create_ticket_type(
        actor=owner,
        session=published_session,
        name="GA",
        price="25.00",
        currency="USD",
        capacity=3,
        min_per_order=1,
        max_per_order=3,
    )

    res = auth_client(buyer).post(
        f"/api/v1/sessions/{published_session.id}/reservations/",
        {"items": [{"ticket_type_id": str(tt.id), "quantity": 2}]},
        format="json",
    )

    assert res.status_code == 201
    assert res.data["status"] == ReservationStatus.ACTIVE
    assert len(res.data["items"]) == 1

    # Remaining should be 1
    avail = auth_client(buyer).get(f"/api/v1/sessions/{published_session.id}/ticket-availability/")
    assert avail.status_code == 200
    assert avail.data["ticket_types"][0]["available"] == 1

    too_many = auth_client(buyer).post(
        f"/api/v1/sessions/{published_session.id}/reservations/",
        {"items": [{"ticket_type_id": str(tt.id), "quantity": 2}]},
        format="json",
    )
    assert too_many.status_code == 400


def test_assigned_seat_reservation_blocks_duplicate_seat(auth_client, owner, buyer, published_session, venue_hall_plan):
    _, _, _, seats = venue_hall_plan
    tt = create_ticket_type(
        actor=owner,
        session=published_session,
        name="VIP",
        price="100.00",
        currency="USD",
        capacity=3,
        min_per_order=1,
        max_per_order=1,
    )
    # assign seats
    resp = auth_client(owner).post(
        f"/api/v1/ticket-types/{tt.id}/seats/",
        {"seat_ids": [str(seats[0].id), str(seats[1].id)]},
        format="json",
    )
    assert resp.status_code == 200

    first = auth_client(buyer).post(
        f"/api/v1/sessions/{published_session.id}/reservations/",
        {"items": [{"ticket_type_id": str(tt.id), "seat_id": str(seats[0].id), "quantity": 1}]},
        format="json",
    )
    assert first.status_code == 201

    second = auth_client(buyer).post(
        f"/api/v1/sessions/{published_session.id}/reservations/",
        {"items": [{"ticket_type_id": str(tt.id), "seat_id": str(seats[0].id), "quantity": 1}]},
        format="json",
    )
    assert second.status_code == 400
    assert SessionSeatAllocation.objects.filter(session=published_session, seat=seats[0]).count() == 1


def test_cancel_reservation_releases_seat(auth_client, owner, buyer, published_session, venue_hall_plan):
    _, _, _, seats = venue_hall_plan
    tt = create_ticket_type(
        actor=owner, session=published_session, name="VIP", price="100.00", currency="USD",
        capacity=2, min_per_order=1, max_per_order=1,
    )
    auth_client(owner).post(f"/api/v1/ticket-types/{tt.id}/seats/", {"seat_ids": [str(seats[0].id)]}, format="json")
    created = auth_client(buyer).post(
        f"/api/v1/sessions/{published_session.id}/reservations/",
        {"items": [{"ticket_type_id": str(tt.id), "seat_id": str(seats[0].id), "quantity": 1}]},
        format="json",
    )
    rid = created.data["id"]

    cancelled = auth_client(buyer).post(f"/api/v1/reservations/{rid}/cancel/", {}, format="json")
    assert cancelled.status_code == 200
    assert cancelled.data["status"] == ReservationStatus.CANCELLED
    assert SessionSeatAllocation.objects.filter(session=published_session, seat=seats[0]).count() == 0


def test_expire_due_reservations_releases_inventory(owner, buyer, published_session):
    tt = create_ticket_type(
        actor=owner, session=published_session, name="GA", price="10.00", currency="USD",
        capacity=1, min_per_order=1, max_per_order=1,
    )
    reservation = create_reservation(actor=buyer, session=published_session, items=[{"ticket_type_id": tt.id, "quantity": 1}])
    TicketReservation.objects.filter(pk=reservation.id).update(expires_at=timezone.now() - timedelta(minutes=1))

    expired = expire_due_reservations()
    reservation.refresh_from_db()

    assert expired == 1
    assert reservation.status == ReservationStatus.EXPIRED

    # can reserve again after expiry
    reservation2 = create_reservation(actor=buyer, session=published_session, items=[{"ticket_type_id": tt.id, "quantity": 1}])
    assert reservation2.status == ReservationStatus.ACTIVE
