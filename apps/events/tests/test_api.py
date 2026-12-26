"""Event lifecycle and session API tests."""
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.events.models import (
    Event,
    EventCategory,
    EventSession,
    EventStatus,
    EventVisibility,
    SessionStatus,
)
from apps.events.services.events import (
    approve_event,
    create_event,
    publish_event,
    submit_event,
)
from apps.organizations.models import OrganizationMembershipRole
from apps.organizations.services.organizations import (
    add_organization_member,
    create_organization,
)
from apps.venues.services.venues import create_hall, create_seating_plan, create_venue

pytestmark = pytest.mark.django_db

EVENTS_URL = "/api/v1/events/"


@pytest.fixture
def owner(make_user):
    return make_user("event-owner@example.com")


@pytest.fixture
def editor(make_user, owner):
    return make_user("event-editor@example.com")


@pytest.fixture
def staff(make_platform_admin):
    return make_platform_admin("platform-staff@example.com")


@pytest.fixture
def organization(owner, editor):
    org = create_organization(
        actor=owner,
        name="Event Org",
        email="event-org@example.com",
        phone_number="0722222222",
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
    return EventCategory.objects.create(name="Theatre", slug="theatre")


@pytest.fixture
def venue(owner, organization):
    return create_venue(
        actor=owner,
        owner_organization=organization,
        name="Event Venue",
        address="6 Main Street",
        city="Lagos",
        country="Nigeria",
        capacity=500,
    )


@pytest.fixture
def hall(owner, venue):
    return create_hall(actor=owner, venue=venue, name="Main Hall", capacity=400)


@pytest.fixture
def other_hall(owner, venue):
    return create_hall(actor=owner, venue=venue, name="Studio", capacity=80)


@pytest.fixture
def draft_event(editor, organization, category):
    return create_event(
        actor=editor,
        organization=organization,
        category=category,
        title="Hamlet",
        description="A tragedy.",
        visibility=EventVisibility.PUBLIC,
    )


@pytest.fixture
def published_event(owner, staff, draft_event):
    submit_event(actor=owner, event=draft_event)
    approve_event(actor=staff, event=draft_event)
    return publish_event(actor=owner, event=draft_event)


def session_times(*, days=10, sales_start_days_before=1, duration_hours=2):
    now = timezone.now()
    starts_at = now + timedelta(days=days)
    return {
        "starts_at": starts_at,
        "ends_at": starts_at + timedelta(hours=duration_hours),
        "sales_start_at": starts_at - timedelta(days=sales_start_days_before),
        "sales_end_at": starts_at - timedelta(hours=1),
    }


def test_editor_creates_event_as_draft(auth_client, editor, organization, category):
    response = auth_client(editor).post(
        EVENTS_URL,
        {
            "organization": str(organization.id),
            "category": str(category.id),
            "title": "Macbeth",
            "description": "A Scottish play.",
            "short_description": "Tragedy",
            "visibility": "PUBLIC",
        },
        format="json",
    )

    assert response.status_code == 201
    assert response.data["status"] == EventStatus.DRAFT
    assert response.data["slug"] == "macbeth"
    assert response.data["created_by_email"] == "event-editor@example.com"
    assert AuditLog.objects.filter(action="event.created").exists()


def test_outsider_cannot_create_event(auth_client, make_user, organization, category):
    outsider = make_user("event-outsider@example.com")

    response = auth_client(outsider).post(
        EVENTS_URL,
        {
            "organization": str(organization.id),
            "category": str(category.id),
            "title": "Unrelated",
            "description": "Nope.",
        },
        format="json",
    )

    assert response.status_code == 403


def test_event_lifecycle_and_public_visibility(
    api_client, auth_client, owner, staff, editor, draft_event
):
    submitted = auth_client(owner).post(f"/api/v1/events/{draft_event.id}/submit/", {}, format="json")
    assert submitted.status_code == 200
    assert submitted.data["status"] == EventStatus.PENDING_REVIEW

    denied = auth_client(editor).post(f"/api/v1/events/{draft_event.id}/approve/", {}, format="json")
    assert denied.status_code == 403

    approved = auth_client(staff).post(f"/api/v1/events/{draft_event.id}/approve/", {}, format="json")
    assert approved.status_code == 200
    assert approved.data["status"] == EventStatus.APPROVED

    published = auth_client(owner).post(f"/api/v1/events/{draft_event.id}/publish/", {}, format="json")
    assert published.status_code == 200
    assert published.data["status"] == EventStatus.PUBLISHED
    assert published.data["published_at"] is not None

    listing = api_client.get(EVENTS_URL)
    assert listing.status_code == 200
    assert listing.data["count"] == 1

    detail = api_client.get(f"/api/v1/events/{draft_event.slug}/")
    assert detail.status_code == 200
    assert detail.data["title"] == "Hamlet"

    assert AuditLog.objects.filter(action="event.submitted").exists()
    assert AuditLog.objects.filter(action="event.approved").exists()
    assert AuditLog.objects.filter(action="event.published").exists()


def test_invalid_status_transition_is_rejected(auth_client, owner, draft_event):
    response = auth_client(owner).post(f"/api/v1/events/{draft_event.id}/publish/", {}, format="json")

    assert response.status_code == 400
    draft_event.refresh_from_db()
    assert draft_event.status == EventStatus.DRAFT


def test_unlisted_event_is_hidden_from_listing_but_reachable(
    api_client, auth_client, owner, staff, organization, category
):
    event = create_event(
        actor=owner,
        organization=organization,
        category=category,
        title="Secret Show",
        description="Unlisted.",
        visibility=EventVisibility.UNLISTED,
    )
    submit_event(actor=owner, event=event)
    approve_event(actor=staff, event=event)
    publish_event(actor=owner, event=event)

    listing = api_client.get(EVENTS_URL)
    detail = api_client.get(f"/api/v1/events/{event.slug}/")

    assert listing.data["count"] == 0
    assert detail.status_code == 200


def test_private_event_is_only_visible_to_members(
    api_client, auth_client, owner, staff, organization, category
):
    event = create_event(
        actor=owner,
        organization=organization,
        category=category,
        title="Private Gala",
        description="Members only.",
        visibility=EventVisibility.PRIVATE,
    )
    submit_event(actor=owner, event=event)
    approve_event(actor=staff, event=event)
    publish_event(actor=owner, event=event)

    assert api_client.get(f"/api/v1/events/{event.slug}/").status_code == 404
    assert auth_client(owner).get(f"/api/v1/events/{event.slug}/").status_code == 200


def test_editor_updates_draft_event(auth_client, editor, draft_event):
    response = auth_client(editor).patch(
        f"/api/v1/events/{draft_event.id}/",
        {"description": "Updated description.", "title": "Hamlet Revised"},
        format="json",
    )

    assert response.status_code == 200
    draft_event.refresh_from_db()
    assert draft_event.description == "Updated description."
    assert draft_event.slug == "hamlet-revised"


def test_outsider_cannot_update_draft_event(auth_client, make_user, draft_event):
    outsider = make_user("event-outsider@example.com")

    response = auth_client(outsider).patch(
        f"/api/v1/events/{draft_event.id}/", {"description": "Hijack"}, format="json"
    )

    assert response.status_code == 404


def test_session_creation_and_schedule_validation(auth_client, owner, draft_event, hall, other_hall):
    client = auth_client(owner)
    times = session_times()
    url = f"/api/v1/events/{draft_event.id}/sessions/"

    created = client.post(
        url,
        {"hall": str(hall.id), **{k: v.isoformat() for k, v in times.items()}},
        format="json",
    )
    assert created.status_code == 201
    assert created.data["status"] == SessionStatus.SCHEDULED

    overlap = session_times(days=10)
    overlap["starts_at"] = times["starts_at"] + timedelta(minutes=30)
    overlap["ends_at"] = times["ends_at"] + timedelta(minutes=30)
    overlap_response = client.post(
        url,
        {"hall": str(hall.id), **{k: v.isoformat() for k, v in overlap.items()}},
        format="json",
    )
    assert overlap_response.status_code == 400

    other_hall_response = client.post(
        url,
        {"hall": str(other_hall.id), **{k: v.isoformat() for k, v in overlap.items()}},
        format="json",
    )
    assert other_hall_response.status_code == 201

    invalid_times = session_times()
    invalid_times["ends_at"] = invalid_times["starts_at"] - timedelta(hours=1)
    invalid = client.post(
        url,
        {"hall": str(hall.id), **{k: v.isoformat() for k, v in invalid_times.items()}},
        format="json",
    )
    assert invalid.status_code == 400


def test_session_rejects_seating_plan_from_another_hall(
    auth_client, owner, editor, draft_event, hall, other_hall
):
    plan = create_seating_plan(actor=owner, hall=other_hall, name="Other layout")
    times = session_times()

    response = auth_client(editor).post(
        f"/api/v1/events/{draft_event.id}/sessions/",
        {
            "hall": str(hall.id),
            "seating_plan": str(plan.id),
            **{k: v.isoformat() for k, v in times.items()},
        },
        format="json",
    )

    assert response.status_code == 400


def test_session_rejects_hall_from_another_organization(
    auth_client, owner, draft_event, make_user
):
    other_owner = make_user("other-org-owner@example.com")
    other_org = create_organization(
        actor=other_owner,
        name="Other Org",
        email="other-org@example.com",
        phone_number="0799999999",
    )
    other_venue = create_venue(
        actor=other_owner,
        owner_organization=other_org,
        name="Other Venue",
        address="10 Main",
        city="Lagos",
        country="Nigeria",
        capacity=100,
    )
    other_hall = create_hall(actor=other_owner, venue=other_venue, name="Other Hall", capacity=100)

    response = auth_client(owner).post(
        f"/api/v1/events/{draft_event.id}/sessions/",
        {"hall": str(other_hall.id), **{k: v.isoformat() for k, v in session_times().items()}},
        format="json",
    )

    assert response.status_code == 400
    assert not EventSession.objects.filter(hall=other_hall).exists()


def test_session_on_sale_requires_published_event(
    auth_client, owner, draft_event, hall, make_platform_admin
):
    times = session_times()
    created = auth_client(owner).post(
        f"/api/v1/events/{draft_event.id}/sessions/",
        {"hall": str(hall.id), **{k: v.isoformat() for k, v in times.items()}},
        format="json",
    )
    session_id = created.data["id"]

    denied = auth_client(owner).post(f"/api/v1/sessions/{session_id}/on-sale/", {}, format="json")
    assert denied.status_code == 400

    submit_event(actor=owner, event=draft_event)
    staff = make_platform_admin("approver@example.com")
    approve_event(actor=staff, event=draft_event)
    publish_event(actor=owner, event=draft_event)

    allowed = auth_client(owner).post(f"/api/v1/sessions/{session_id}/on-sale/", {}, format="json")
    assert allowed.status_code == 200
    assert allowed.data["status"] == SessionStatus.ON_SALE


def test_session_availability_is_public_when_on_sale(
    api_client, auth_client, owner, staff, published_event, hall
):
    times = session_times()
    # Open the sales window now so the session is currently purchasable.
    times["sales_start_at"] = timezone.now() - timedelta(hours=1)
    times["sales_end_at"] = timezone.now() + timedelta(hours=1)
    created = auth_client(owner).post(
        f"/api/v1/events/{published_event.id}/sessions/",
        {"hall": str(hall.id), **{k: v.isoformat() for k, v in times.items()}},
        format="json",
    )
    session_id = created.data["id"]
    auth_client(owner).post(f"/api/v1/sessions/{session_id}/on-sale/", {}, format="json")

    response = api_client.get(f"/api/v1/sessions/{session_id}/availability/")

    assert response.status_code == 200
    assert response.data["is_on_sale"] is True
    assert response.data["status"] == SessionStatus.ON_SALE
    assert response.data["hall_capacity"] == 400


def test_cancelling_event_cancels_sessions(auth_client, owner, published_event, hall):
    times = session_times()
    created = auth_client(owner).post(
        f"/api/v1/events/{published_event.id}/sessions/",
        {"hall": str(hall.id), **{k: v.isoformat() for k, v in times.items()}},
        format="json",
    )
    session = EventSession.objects.get(pk=created.data["id"])

    response = auth_client(owner).post(
        f"/api/v1/events/{published_event.id}/cancel/",
        {"reason": "Venue issue"},
        format="json",
    )

    assert response.status_code == 200
    assert response.data["status"] == EventStatus.CANCELLED
    session.refresh_from_db()
    assert session.status == SessionStatus.CANCELLED
    assert AuditLog.objects.filter(action="event.cancelled_reason").exists()
