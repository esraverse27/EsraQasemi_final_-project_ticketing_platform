"""User registration and role assignment services."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction

from ..roles import Role

User = get_user_model()


@transaction.atomic
def register_user(*, email, password, **extra_fields):
    """Create a user and grant the CUSTOMER business role."""
    user = User.objects.create_user(email=email, password=password, **extra_fields)
    customer_group, _ = Group.objects.get_or_create(name=Role.CUSTOMER)
    user.groups.add(customer_group)
    return user


def ensure_role_groups(roles=None):
    """Create the configured role groups if they do not exist yet."""
    roles = roles or Role.values
    groups = []
    for role in roles:
        group, _ = Group.objects.get_or_create(name=role)
        groups.append(group)
    return groups


def grant_role(user, role):
    """Grant a business role to a user without touching platform privileges."""
    group, _ = Group.objects.get_or_create(name=role)
    user.groups.add(group)
    return group
