"""Venue, hall, seating plan, and seat API tests."""
import pytest

from apps.organizations.services.organizations import create_organization
from apps.venues.models import Seat, Venue, VenueStatus
from apps.venues.services.venues import (
    add_seats,
    create_hall,
    create_seating_plan,
    create_venue,
)

pytestmark = pytest.mark.django_db

VENUES_URL = "/api/v1/venues/"


@pytest.fixture
def owner(make_user):
    return make_user("venue-owner@example.com")


@pytest.fixture
def organization(owner):
    return create_organization(
        actor=owner,
        name="Venue Org",
        email="venue-org@example.com",
        phone_number="0711111111",
    )


@pytest.fixture
def venue(owner, organization):
    return create_venue(
        actor=owner,
        owner_organization=organization,
        name="Grand Hall Venue",
        address="1 Main Street",
        city="Lagos",
        country="Nigeria",
        capacity=500,
    )


@pytest.fixture
def hall(owner, venue):
    return create_hall(actor=owner, venue=venue, name="Main Hall", capacity=400)


def test_owner_creates_venue(auth_client, owner, organization):
    response = auth_client(owner).post(
        VENUES_URL,
        {
            "name": "Open Air Arena",
            "address": "2 Broad Street",
            "city": "Abuja",
            "country": "Nigeria",
            "capacity": 1000,
            "owner_organization": str(organization.id),
        },
        format="json",
    )

    assert response.status_code == 201
    assert response.data["slug"] == "open-air-arena"
    assert response.data["owner_organization_name"] == "Venue Org"
    assert Venue.objects.filter(owner_organization=organization).count() == 1


def test_non_member_cannot_create_venue(auth_client, organization, make_user):
    outsider = make_user("venue-outsider@example.com")

    response = auth_client(outsider).post(
        VENUES_URL,
        {
            "name": "Unauthorized Venue",
            "address": "3 Elsewhere",
            "city": "Lagos",
            "country": "Nigeria",
            "capacity": 100,
            "owner_organization": str(organization.id),
        },
        format="json",
    )

    assert response.status_code == 403


def test_anonymous_can_list_active_venues(api_client, owner, organization):
    active = create_venue(
        actor=owner,
        owner_organization=organization,
        name="Public Venue",
        address="4 Street",
        city="Lagos",
        country="Nigeria",
        capacity=200,
    )
    hidden = create_venue(
        actor=owner,
        owner_organization=organization,
        name="Hidden Venue",
        address="5 Street",
        city="Lagos",
        country="Nigeria",
        capacity=200,
    )
    hidden.status = VenueStatus.INACTIVE
    hidden.save(update_fields=["status"])

    response = api_client.get(VENUES_URL)

    assert response.status_code == 200
    slugs = [item["slug"] for item in response.data["results"]]
    assert active.slug in slugs
    assert hidden.slug not in slugs


def test_non_member_cannot_update_venue(auth_client, venue, make_user):
    outsider = make_user("venue-outsider@example.com")

    response = auth_client(outsider).patch(
        f"/api/v1/venues/{venue.id}/", {"description": "Hijacked"}, format="json"
    )

    assert response.status_code == 403


def test_inactive_venue_hidden_from_public_detail(api_client, venue):
    venue.status = VenueStatus.INACTIVE
    venue.save(update_fields=["status"])

    response = api_client.get(f"/api/v1/venues/{venue.id}/")

    assert response.status_code == 404


def test_owner_creates_hall_and_seating_plan(auth_client, owner, venue):
    client = auth_client(owner)
    hall_response = client.post(
        f"/api/v1/venues/{venue.id}/halls/",
        {"name": "Balcony", "capacity": 100},
        format="json",
    )
    assert hall_response.status_code == 201

    plan_url = f"/api/v1/halls/{hall_response.data['id']}/seating-plans/"
    first = client.post(plan_url, {"name": "Layout"}, format="json")
    second = client.post(plan_url, {"name": "Layout 2"}, format="json")

    assert first.status_code == 201
    assert first.data["version"] == 1
    assert second.status_code == 201
    assert second.data["version"] == 2


def test_outsider_cannot_create_hall(auth_client, venue, make_user):
    outsider = make_user("hall-outsider@example.com")

    response = auth_client(outsider).post(
        f"/api/v1/venues/{venue.id}/halls/",
        {"name": "Unauthorized Hall", "capacity": 50},
        format="json",
    )

    assert response.status_code == 403


def test_bulk_seat_creation_and_duplicate_rejection(auth_client, owner, hall):
    plan = create_seating_plan(actor=owner, hall=hall, name="Standard")
    client = auth_client(owner)
    url = f"/api/v1/seating-plans/{plan.id}/seats/"
    seats = [
        {"section": "A", "row": "1", "seat_number": "1", "seat_type": "STANDARD"},
        {"section": "A", "row": "1", "seat_number": "2", "seat_type": "VIP"},
    ]

    response = client.post(url, {"seats": seats}, format="json")
    assert response.status_code == 201
    assert len(response.data) == 2
    assert Seat.objects.filter(seating_plan=plan).count() == 2

    duplicate = client.post(url, {"seats": [seats[0]]}, format="json")
    assert duplicate.status_code == 400


def test_copy_seats_between_plan_versions(owner, hall, venue):
    plan_v1 = create_seating_plan(actor=owner, hall=hall, name="Layout")
    add_seats(
        actor=owner,
        seating_plan=plan_v1,
        seats_data=[
            {"section": "A", "row": "1", "seat_number": "1"},
            {"section": "A", "row": "1", "seat_number": "2"},
        ],
    )

    plan_v2 = create_seating_plan(
        actor=owner, hall=hall, name="Layout", copy_seats_from=plan_v1
    )

    assert plan_v2.version == 2
    assert Seat.objects.filter(seating_plan=plan_v2).count() == 2
