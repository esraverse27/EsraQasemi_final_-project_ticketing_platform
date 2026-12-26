"""Create the initial business role groups and assign their permissions."""
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.roles import Role

SUPER_ADMIN_PERMISSIONS = "__all__"

# app_label -> codenames. Codenames for modules that do not exist yet are
# ignored, so the command can be re-run after each phase.
ROLE_PERMISSIONS = {
    Role.ADMIN: {
        "accounts": ["view_user", "change_user"],
        "organizations": ["view_organization", "change_organization"],
        "venues": [
            "add_venue",
            "change_venue",
            "delete_venue",
            "view_venue",
            "add_hall",
            "change_hall",
            "delete_hall",
            "view_hall",
            "add_seatingplan",
            "change_seatingplan",
            "delete_seatingplan",
            "view_seatingplan",
            "add_seat",
            "change_seat",
            "delete_seat",
            "view_seat",
        ],
        "events": [
            "view_eventcategory",
            "add_eventcategory",
            "change_eventcategory",
            "view_event",
            "change_event",
            "delete_event",
            "view_eventsession",
            "change_eventsession",
            "delete_eventsession",
        ],
        "orders": ["view_order"],
        "payments": ["view_payment", "view_refund"],
        "audit": ["view_auditlog"],
    },
    Role.ORGANIZER: {
        "organizations": ["view_organization"],
        "venues": [
            "view_venue",
            "view_hall",
            "view_seatingplan",
            "view_seat",
        ],
        "events": [
            "view_eventcategory",
            "add_event",
            "change_event",
            "delete_event",
            "view_event",
            "add_eventsession",
            "change_eventsession",
            "delete_eventsession",
            "view_eventsession",
        ],
        "ticketing": [
            "add_tickettype",
            "change_tickettype",
            "delete_tickettype",
            "view_tickettype",
            "add_tickettypeseat",
            "delete_tickettypeseat",
            "view_tickettypeseat",
            "view_ticketreservation",
            "view_reservationitem",
        ],
        "orders": ["view_order", "view_orderitem"],
        "payments": ["view_payment", "view_refund"],
    },
    Role.EVENT_MANAGER: {
        "venues": ["view_venue", "view_hall", "view_seatingplan", "view_seat"],
        "events": [
            "view_eventcategory",
            "change_event",
            "view_event",
            "add_eventsession",
            "change_eventsession",
            "view_eventsession",
        ],
        "ticketing": [
            "add_tickettype",
            "change_tickettype",
            "view_tickettype",
            "add_tickettypeseat",
            "delete_tickettypeseat",
            "view_tickettypeseat",
            "view_ticketreservation",
        ],
        "orders": ["view_order", "view_orderitem"],
    },
    Role.BOX_OFFICE: {
        "events": ["view_event", "view_eventsession"],
        "ticketing": [
            "view_tickettype",
            "view_ticketreservation",
            "view_ticket",
            "change_ticket",
        ],
        "orders": ["view_order", "view_orderitem"],
    },
    Role.CUSTOMER: {},
}


def permissions_for(role):
    if role == Role.SUPER_ADMIN:
        return Permission.objects.all()

    spec = ROLE_PERMISSIONS.get(role, {})
    query = Permission.objects.none()
    for app_label, codenames in spec.items():
        query |= Permission.objects.filter(
            content_type__app_label=app_label,
            codename__in=codenames,
        )
    return query


class Command(BaseCommand):
    help = "Create the initial role groups and assign permissions."

    @transaction.atomic
    def handle(self, *args, **options):
        for role in Role.values:
            group, created = Group.objects.get_or_create(name=role)
            permissions = permissions_for(role)
            group.permissions.set(permissions)
            verb = "Created" if created else "Updated"
            self.stdout.write(
                f"{verb} group {role} with {permissions.count()} permission(s)."
            )
        self.stdout.write(self.style.SUCCESS("گروه‌های نقش آماده هستند."))
