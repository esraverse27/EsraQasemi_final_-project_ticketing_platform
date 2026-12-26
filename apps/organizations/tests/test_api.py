"""Organization API and membership authorization tests."""
import pytest

from apps.organizations.models import (
    Organization,
    OrganizationMembership,
    OrganizationMembershipRole,
    OrganizationStatus,
)
from apps.organizations.services.organizations import (
    add_organization_member,
    create_organization,
)

pytestmark = pytest.mark.django_db

LIST_URL = "/api/v1/organizations/"


def detail_url(organization):
    return f"/api/v1/organizations/{organization.id}/"


def members_url(organization):
    return f"/api/v1/organizations/{organization.id}/members/"


@pytest.fixture
def owner(make_user):
    return make_user("owner@example.com")


@pytest.fixture
def organization(owner):
    return create_organization(
        actor=owner,
        name="Grand Theatre",
        email="contact@grand-theatre.example",
        phone_number="0700000000",
        description="A historic theatre.",
    )


def test_create_organization_makes_creator_owner(auth_client, owner):
    response = auth_client(owner).post(
        LIST_URL,
        {
            "name": "City Concert Hall",
            "email": "hello@city-hall.example",
            "phone_number": "0700111222",
        },
        format="json",
    )

    assert response.status_code == 201
    organization = Organization.objects.get(pk=response.data["id"])
    assert organization.slug == "city-concert-hall"
    assert organization.status == OrganizationStatus.PENDING
    membership = organization.memberships.get(user=owner)
    assert membership.role == OrganizationMembershipRole.OWNER
    assert owner.groups.filter(name="ORGANIZER").exists()


def test_create_organization_requires_authentication(api_client):
    response = api_client.post(
        LIST_URL,
        {
            "name": "Anonymous Org",
            "email": "anon@example.com",
            "phone_number": "0700000001",
        },
    )

    assert response.status_code == 401


def test_create_organization_validates_required_fields(auth_client, owner):
    response = auth_client(owner).post(
        LIST_URL, {"name": "Incomplete Org"}, format="json"
    )

    assert response.status_code == 400
    assert "email" in response.data
    assert "phone_number" in response.data


def test_unique_slug_generation(owner):
    first = create_organization(
        actor=owner,
        name="Same Name",
        email="one@example.com",
        phone_number="0700000001",
    )
    second = create_organization(
        actor=owner,
        name="Same Name",
        email="two@example.com",
        phone_number="0700000002",
    )

    assert first.slug == "same-name"
    assert second.slug == "same-name-2"


def test_list_only_shows_memberships_to_regular_users(
    auth_client, owner, organization, make_user
):
    outsider = make_user("outsider@example.com")

    own_list = auth_client(owner).get(LIST_URL)
    outsider_list = auth_client(outsider).get(LIST_URL)

    assert own_list.status_code == 200
    assert own_list.data["count"] == 1
    assert outsider_list.data["count"] == 0


def test_platform_admin_sees_all_organizations(
    auth_client, owner, organization, make_platform_admin
):
    staff = make_platform_admin("staff@example.com")

    response = auth_client(staff).get(LIST_URL)

    assert response.status_code == 200
    assert response.data["count"] == 1


def test_non_member_gets_not_found(auth_client, organization, make_user):
    outsider = make_user("outsider@example.com")

    response = auth_client(outsider).get(detail_url(organization))

    assert response.status_code == 404


def test_member_can_view_but_not_update(auth_client, organization, owner, make_user):
    member = make_user("member@example.com")
    add_organization_member(
        organization=organization,
        actor=owner,
        user=member,
        role=OrganizationMembershipRole.EVENT_EDITOR,
    )
    client = auth_client(member)

    assert client.get(detail_url(organization)).status_code == 200
    update = client.patch(
        detail_url(organization), {"description": "Changed"}, format="json"
    )
    assert update.status_code == 403


def test_owner_can_update_organization(auth_client, organization, owner):
    response = auth_client(owner).patch(
        detail_url(organization),
        {"description": "Updated description."},
        format="json",
    )

    assert response.status_code == 200
    organization.refresh_from_db()
    assert organization.description == "Updated description."


def test_owner_can_add_member(auth_client, organization, owner, make_user):
    new_member = make_user("new-member@example.com")

    response = auth_client(owner).post(
        members_url(organization),
        {"user_id": str(new_member.id), "role": "EVENT_EDITOR"},
        format="json",
    )

    assert response.status_code == 201
    assert response.data["user"]["email"] == "new-member@example.com"
    assert response.data["role"] == "EVENT_EDITOR"
    assert OrganizationMembership.objects.filter(
        organization=organization, user=new_member
    ).exists()


def test_duplicate_membership_is_rejected(
    auth_client, organization, owner, make_user
):
    member = make_user("member@example.com")
    add_organization_member(
        organization=organization,
        actor=owner,
        user=member,
        role=OrganizationMembershipRole.BOX_OFFICE,
    )

    response = auth_client(owner).post(
        members_url(organization),
        {"user_id": str(member.id), "role": "EVENT_EDITOR"},
        format="json",
    )

    assert response.status_code == 400
    assert "user_id" in response.data


def test_manager_cannot_assign_owner_role(
    auth_client, organization, owner, make_user
):
    manager = make_user("manager@example.com")
    candidate = make_user("candidate@example.com")
    add_organization_member(
        organization=organization,
        actor=owner,
        user=manager,
        role=OrganizationMembershipRole.MANAGER,
    )

    response = auth_client(manager).post(
        members_url(organization),
        {"user_id": str(candidate.id), "role": "OWNER"},
        format="json",
    )

    assert response.status_code == 403


def test_event_editor_cannot_add_members(
    auth_client, organization, owner, make_user
):
    editor = make_user("editor@example.com")
    candidate = make_user("candidate@example.com")
    add_organization_member(
        organization=organization,
        actor=owner,
        user=editor,
        role=OrganizationMembershipRole.EVENT_EDITOR,
    )

    response = auth_client(editor).post(
        members_url(organization),
        {"user_id": str(candidate.id), "role": "EVENT_EDITOR"},
        format="json",
    )

    assert response.status_code == 403


def test_member_can_list_members(auth_client, organization, owner, make_user):
    member = make_user("member@example.com")
    add_organization_member(
        organization=organization,
        actor=owner,
        user=member,
        role=OrganizationMembershipRole.EVENT_EDITOR,
    )

    response = auth_client(member).get(members_url(organization))

    assert response.status_code == 200
    assert response.data["count"] == 2
