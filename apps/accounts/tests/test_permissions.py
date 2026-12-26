"""Role and permission helper tests."""
import pytest
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command

from apps.accounts.permissions import has_role, is_platform_admin
from apps.accounts.roles import Role

pytestmark = pytest.mark.django_db


def test_seed_roles_creates_all_groups():
    call_command("seed_roles", verbosity=0)

    assert set(Role.values) == set(Group.objects.values_list("name", flat=True))
    super_admin = Group.objects.get(name=Role.SUPER_ADMIN)
    assert super_admin.permissions.count() == Permission.objects.count()


def test_seed_roles_is_idempotent():
    call_command("seed_roles", verbosity=0)
    call_command("seed_roles", verbosity=0)

    assert Group.objects.filter(name=Role.CUSTOMER).count() == 1
    assert not Group.objects.get(name=Role.CUSTOMER).permissions.exists()


def test_has_role_and_platform_admin(make_user):
    organizer = make_user("organizer@example.com")
    organizer.groups.add(Group.objects.create(name=Role.ORGANIZER))

    assert has_role(organizer, Role.ORGANIZER)
    assert not has_role(organizer, Role.ADMIN)
    assert not is_platform_admin(organizer)

    staff = make_user("staff@example.com", is_staff=True)
    assert not is_platform_admin(staff)

    admin = make_user("admin@example.com")
    admin.groups.add(Group.objects.create(name=Role.ADMIN))
    assert is_platform_admin(admin)

    superuser = make_user("root@example.com", is_superuser=True)
    assert is_platform_admin(superuser)
    assert has_role(superuser, Role.ADMIN)
