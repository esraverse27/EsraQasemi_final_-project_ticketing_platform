"""Venues domain services."""
from django.db import transaction
from django.utils.text import slugify
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.permissions import is_platform_admin
from apps.organizations.permissions import is_organization_manager

from ..models import Hall, Seat, SeatingPlan, Venue


def build_unique_venue_slug(name):
    base = slugify(name)[:200] or "venue"
    slug = base
    suffix = 2
    while Venue.objects.filter(slug=slug).exists():
        slug = f"{base}-{suffix}"
        suffix += 1
    return slug


def assert_can_manage_venue(actor, venue):
    if is_platform_admin(actor):
        return
    org = venue.owner_organization
    if org is None or not is_organization_manager(actor, org):
        raise PermissionDenied("شما مجوز مدیریت این مکان را ندارید.")


@transaction.atomic
def create_venue(*, actor, owner_organization=None, **data):
    if not is_platform_admin(actor):
        if owner_organization is None or not is_organization_manager(actor, owner_organization):
            raise PermissionDenied("برای ایجاد مکان باید مدیر سازمان باشید.")
    venue = Venue.objects.create(
        slug=build_unique_venue_slug(data["name"]),
        owner_organization=owner_organization,
        **data,
    )
    return venue


@transaction.atomic
def update_venue(*, actor, venue, **data):
    assert_can_manage_venue(actor, venue)
    for field, value in data.items():
        setattr(venue, field, value)
    venue.save(update_fields=[*data.keys(), "updated_at"])
    return venue


@transaction.atomic
def create_hall(*, actor, venue, **data):
    assert_can_manage_venue(actor, venue)
    hall = Hall.objects.create(venue=venue, **data)
    return hall


@transaction.atomic
def update_hall(*, actor, hall, **data):
    assert_can_manage_venue(actor, hall.venue)
    for field, value in data.items():
        setattr(hall, field, value)
    hall.save(update_fields=[*data.keys(), "updated_at"])
    return hall


@transaction.atomic
def create_seating_plan(*, actor, hall, name, layout_data=None, is_active=True, copy_seats_from=None):
    assert_can_manage_venue(actor, hall.venue)
    last = SeatingPlan.objects.filter(hall=hall).order_by("-version").first()
    version = (last.version + 1) if last else 1
    plan = SeatingPlan.objects.create(
        hall=hall,
        name=name,
        version=version,
        layout_data=layout_data or {},
        is_active=is_active,
    )
    if copy_seats_from is not None:
        source_seats = Seat.objects.filter(seating_plan=copy_seats_from)
        Seat.objects.bulk_create(
            [
                Seat(
                    seating_plan=plan,
                    section=s.section,
                    row=s.row,
                    seat_number=s.seat_number,
                    seat_type=s.seat_type,
                    is_active=s.is_active,
                )
                for s in source_seats
            ]
        )
    return plan


@transaction.atomic
def add_seats(*, actor, seating_plan, seats_data):
    """Create seats in a seating plan. seats_data is a list of dicts."""
    assert_can_manage_venue(actor, seating_plan.hall.venue)
    seats = [Seat(seating_plan=seating_plan, **item) for item in seats_data]
    try:
        return Seat.objects.bulk_create(seats)
    except Exception as exc:
        raise ValidationError(f"ایجاد صندلی‌ها ممکن نشد: {exc}") from exc
