"""Role-based DRF permission classes and helpers."""
from rest_framework.permissions import BasePermission, SAFE_METHODS

from .roles import PLATFORM_ADMIN_ROLES, Role


def is_authenticated(user):
    return bool(user and user.is_authenticated)


def has_role(user, *roles) -> bool:
    """Return True if the user is a superuser or belongs to one of the roles."""
    if not is_authenticated(user):
        return False
    if user.is_superuser:
        return True
    return user.groups.filter(name__in=roles).exists()


def is_platform_admin(user) -> bool:
    """Platform-level administrators are Django staff or admin role holders."""
    if not is_authenticated(user):
        return False
    # ``is_staff`` only grants Django admin-site access; business platform
    # authority requires an explicit role (or Django superuser status).
    return bool(user.is_superuser) or has_role(user, *PLATFORM_ADMIN_ROLES)


class HasRole(BasePermission):
    """Allow access only to users holding one of ``required_roles``.

    Views may declare ``required_roles`` as a tuple of role names; subclasses
    may also set it as a class attribute.
    """

    required_roles = ()
    message = "شما مجوز انجام این عملیات را ندارید."

    def has_permission(self, request, view):
        roles = getattr(view, "required_roles", self.required_roles)
        return has_role(request.user, *roles)


class IsSuperAdmin(HasRole):
    required_roles = (Role.SUPER_ADMIN,)


class IsPlatformAdmin(BasePermission):
    """Allow Django staff/superusers and platform-admin role holders."""

    def has_permission(self, request, view):
        return is_platform_admin(request.user)


class IsOrganizer(HasRole):
    required_roles = (Role.ORGANIZER,)


class IsBoxOffice(HasRole):
    required_roles = (Role.BOX_OFFICE,)


class IsAuthenticated(BasePermission):
    """Explicit authenticated-user permission for sensitive endpoints."""

    def has_permission(self, request, view):
        return is_authenticated(request.user)


class IsOwnerOrReadOnly(BasePermission):
    """Object-level permission for user-owned resources."""

    owner_field = "user"

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        owner = getattr(obj, self.owner_field, None)
        return owner == request.user
