"""Event lifecycle and session services."""
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.permissions import is_platform_admin
from apps.audit.services.audit import log_action
from apps.notifications.models import NotificationType
from apps.notifications.services.notifications import (
    notify_event_attendees,
    notify_session_attendees,
)
from apps.organizations.permissions import is_organization_member, get_membership
from apps.organizations.models import OrganizationMembershipRole

from ..models import Event, EventSession, EventStatus, SessionStatus


EVENT_TRANSITIONS = {
    EventStatus.DRAFT: {EventStatus.PENDING_REVIEW, EventStatus.CANCELLED},
    EventStatus.PENDING_REVIEW: {EventStatus.APPROVED, EventStatus.REJECTED, EventStatus.DRAFT},
    EventStatus.APPROVED: {EventStatus.PUBLISHED, EventStatus.DRAFT, EventStatus.CANCELLED},
    EventStatus.REJECTED: {EventStatus.DRAFT},
    EventStatus.PUBLISHED: {EventStatus.CANCELLED, EventStatus.COMPLETED},
    EventStatus.CANCELLED: set(),
    EventStatus.COMPLETED: set(),
}

SESSION_TRANSITIONS = {
    SessionStatus.SCHEDULED: {SessionStatus.ON_SALE, SessionStatus.CANCELLED, SessionStatus.POSTPONED},
    SessionStatus.ON_SALE: {SessionStatus.SOLD_OUT, SessionStatus.CANCELLED, SessionStatus.POSTPONED, SessionStatus.COMPLETED, SessionStatus.SCHEDULED},
    SessionStatus.SOLD_OUT: {SessionStatus.ON_SALE, SessionStatus.CANCELLED, SessionStatus.POSTPONED, SessionStatus.COMPLETED},
    SessionStatus.POSTPONED: {SessionStatus.SCHEDULED, SessionStatus.ON_SALE, SessionStatus.CANCELLED},
    SessionStatus.CANCELLED: set(),
    SessionStatus.COMPLETED: set(),
}


def build_unique_event_slug(title):
    base = slugify(title)[:200] or "event"
    slug = base
    suffix = 2
    while Event.objects.filter(slug=slug).exists():
        slug = f"{base}-{suffix}"
        suffix += 1
    return slug


def assert_can_manage_event(actor, event):
    if is_platform_admin(actor):
        return
    membership = get_membership(actor, event.organization)
    if membership is None or membership.role not in (
        OrganizationMembershipRole.OWNER,
        OrganizationMembershipRole.MANAGER,
        OrganizationMembershipRole.EVENT_EDITOR,
    ):
        raise PermissionDenied("شما مجوز مدیریت این رویداد را ندارید.")


def assert_can_view_event(actor, event):
    if is_platform_admin(actor):
        return
    if not is_organization_member(actor, event.organization):
        raise PermissionDenied("شما به این رویداد دسترسی ندارید.")


@transaction.atomic
def create_event(*, actor, organization, category, **data):
    if not is_platform_admin(actor):
        membership = get_membership(actor, organization)
        if membership is None or membership.role not in (
            OrganizationMembershipRole.OWNER,
            OrganizationMembershipRole.MANAGER,
            OrganizationMembershipRole.EVENT_EDITOR,
        ):
            raise PermissionDenied("شما مجوز ایجاد رویداد برای این سازمان را ندارید.")
    event = Event.objects.create(
        organization=organization,
        category=category,
        created_by=actor,
        slug=build_unique_event_slug(data["title"]),
        status=EventStatus.DRAFT,
        **data,
    )
    log_action(actor=actor, action="event.created", obj=event, changes={"status": event.status})
    return event


@transaction.atomic
def update_event(*, actor, event, **data):
    assert_can_manage_event(actor, event)
    if event.status not in {EventStatus.DRAFT, EventStatus.REJECTED, EventStatus.APPROVED}:
        raise ValidationError("فقط رویدادهای پیش‌نویس، ردشده یا تأییدشده قابل ویرایش‌اند.")
    disallowed = {"status", "organization", "created_by", "published_at", "slug"}
    for field in disallowed.intersection(data):
        data.pop(field)
    if "title" in data and data["title"] != event.title:
        event.slug = build_unique_event_slug(data["title"])
    for field, value in data.items():
        setattr(event, field, value)
    event.save()
    log_action(actor=actor, action="event.updated", obj=event, changes={"fields": list(data.keys())})
    return event


def _set_event_status(*, actor, event, target_status, action):
    allowed = EVENT_TRANSITIONS.get(event.status, set())
    if target_status not in allowed:
        raise ValidationError(f"نمی‌توان وضعیت رویداد را از {event.status} به {target_status} تغییر داد.")
    old_status = event.status
    event.status = target_status
    update_fields = ["status", "updated_at"]
    if target_status == EventStatus.PUBLISHED:
        event.published_at = timezone.now()
        update_fields.append("published_at")
    event.save(update_fields=update_fields)
    log_action(actor=actor, action=action, obj=event, changes={"from": old_status, "to": target_status})
    return event


@transaction.atomic
def submit_event(*, actor, event):
    assert_can_manage_event(actor, event)
    return _set_event_status(actor=actor, event=event, target_status=EventStatus.PENDING_REVIEW, action="event.submitted")


@transaction.atomic
def approve_event(*, actor, event):
    if not is_platform_admin(actor):
        raise PermissionDenied("فقط مدیران پلتفرم می‌توانند رویدادها را تأیید کنند.")
    return _set_event_status(actor=actor, event=event, target_status=EventStatus.APPROVED, action="event.approved")


@transaction.atomic
def reject_event(*, actor, event, reason=""):
    if not is_platform_admin(actor):
        raise PermissionDenied("فقط مدیران پلتفرم می‌توانند رویدادها را رد کنند.")
    result = _set_event_status(actor=actor, event=event, target_status=EventStatus.REJECTED, action="event.rejected")
    if reason:
        log_action(actor=actor, action="event.rejected_reason", obj=event, changes={"reason": reason})
    return result


@transaction.atomic
def publish_event(*, actor, event):
    # allow admin publish, or org owner/manager publish of approved events
    if not is_platform_admin(actor):
        membership = get_membership(actor, event.organization)
        if membership is None or membership.role not in (
            OrganizationMembershipRole.OWNER,
            OrganizationMembershipRole.MANAGER,
        ):
            raise PermissionDenied("شما مجوز انتشار این رویداد را ندارید.")
    return _set_event_status(actor=actor, event=event, target_status=EventStatus.PUBLISHED, action="event.published")


@transaction.atomic
def cancel_event(*, actor, event, reason=""):
    assert_can_manage_event(actor, event)
    result = _set_event_status(actor=actor, event=event, target_status=EventStatus.CANCELLED, action="event.cancelled")
    if reason:
        log_action(actor=actor, action="event.cancelled_reason", obj=event, changes={"reason": reason})
    # Cancel non-finished sessions too.
    EventSession.objects.filter(event=event).exclude(
        status__in=[SessionStatus.COMPLETED, SessionStatus.CANCELLED]
    ).update(status=SessionStatus.CANCELLED, updated_at=timezone.now())
    notify_event_attendees(
        event=event,
        notification_type=NotificationType.EVENT_CANCELLED,
        title="رویداد لغو شد",
        message=f"{event.title} لغو شده است.",
    )
    return result


@transaction.atomic
def complete_event(*, actor, event):
    if not is_platform_admin(actor):
        raise PermissionDenied("فقط مدیران پلتفرم می‌توانند رویدادها را تکمیل کنند.")
    return _set_event_status(actor=actor, event=event, target_status=EventStatus.COMPLETED, action="event.completed")


# --------------------------- sessions ---------------------------------

def validate_session_times(*, starts_at, ends_at, sales_start_at, sales_end_at, doors_open_at=None):
    if ends_at <= starts_at:
        raise ValidationError("زمان پایان باید بعد از زمان شروع باشد.")
    if sales_end_at <= sales_start_at:
        raise ValidationError("پایان فروش باید بعد از شروع فروش باشد.")
    if sales_start_at > starts_at:
        raise ValidationError("شروع فروش نباید بعد از شروع جلسه باشد.")
    if doors_open_at and doors_open_at > starts_at:
        raise ValidationError("زمان باز شدن درها نباید بعد از شروع جلسه باشد.")


def assert_no_hall_overlap(*, hall, starts_at, ends_at, exclude_session_id=None):
    overlapping = EventSession.objects.filter(hall=hall).exclude(
        status__in=[SessionStatus.CANCELLED]
    )
    overlapping = overlapping.filter(starts_at__lt=ends_at, ends_at__gt=starts_at)
    if exclude_session_id:
        overlapping = overlapping.exclude(pk=exclude_session_id)
    if overlapping.exists():
        raise ValidationError("این سالن در بازه زمانی درخواستی جلسه دیگری دارد.")


def assert_hall_belongs_to_event(*, hall, event):
    """Prevent binding an event to another organization's venue."""
    if hall.venue.owner_organization_id != event.organization_id:
        raise ValidationError("سالن باید متعلق به سازمان برگزارکننده رویداد باشد.")


@transaction.atomic
def create_session(*, actor, event, hall, **data):
    assert_can_manage_event(actor, event)
    assert_hall_belongs_to_event(hall=hall, event=event)
    if event.status not in {EventStatus.DRAFT, EventStatus.APPROVED, EventStatus.PUBLISHED, EventStatus.PENDING_REVIEW}:
        raise ValidationError("نمی‌توان برای رویدادهای لغوشده/تکمیل‌شده جلسه ساخت.")
    seating_plan = data.get("seating_plan")
    if seating_plan and seating_plan.hall_id != hall.id:
        raise ValidationError("نقشه صندلی باید متعلق به سالن انتخاب‌شده باشد.")
    validate_session_times(
        starts_at=data["starts_at"],
        ends_at=data["ends_at"],
        sales_start_at=data["sales_start_at"],
        sales_end_at=data["sales_end_at"],
        doors_open_at=data.get("doors_open_at"),
    )
    assert_no_hall_overlap(hall=hall, starts_at=data["starts_at"], ends_at=data["ends_at"])
    session = EventSession.objects.create(event=event, hall=hall, **data)
    log_action(actor=actor, action="session.created", obj=session, changes={"event": str(event.id)})
    return session


@transaction.atomic
def update_session(*, actor, session, **data):
    assert_can_manage_event(actor, session.event)
    if session.status in {SessionStatus.COMPLETED, SessionStatus.CANCELLED}:
        raise ValidationError("جلسات تکمیل‌شده یا لغوشده قابل ویرایش نیستند.")

    starts_at = data.get("starts_at", session.starts_at)
    ends_at = data.get("ends_at", session.ends_at)
    sales_start_at = data.get("sales_start_at", session.sales_start_at)
    sales_end_at = data.get("sales_end_at", session.sales_end_at)
    doors_open_at = data.get("doors_open_at", session.doors_open_at)
    hall = data.get("hall", session.hall)
    seating_plan = data.get("seating_plan", session.seating_plan)
    assert_hall_belongs_to_event(hall=hall, event=session.event)
    if seating_plan and seating_plan.hall_id != hall.id:
        raise ValidationError("نقشه صندلی باید متعلق به سالن انتخاب‌شده باشد.")

    validate_session_times(
        starts_at=starts_at,
        ends_at=ends_at,
        sales_start_at=sales_start_at,
        sales_end_at=sales_end_at,
        doors_open_at=doors_open_at,
    )
    assert_no_hall_overlap(hall=hall, starts_at=starts_at, ends_at=ends_at, exclude_session_id=session.id)

    schedule_changed = any(
        field in data
        for field in ("starts_at", "ends_at", "doors_open_at", "hall", "hall_id")
    )
    for field, value in data.items():
        setattr(session, field, value)
    session.save()
    log_action(actor=actor, action="session.updated", obj=session, changes={"fields": list(data.keys())})
    if schedule_changed:
        notify_session_attendees(
            session=session,
            notification_type=NotificationType.SESSION_SCHEDULE_CHANGED,
            title="زمان‌بندی جلسه به‌روزرسانی شد",
            message=f"زمان‌بندی {session.event.title} تغییر کرده است؛ جزئیات را در بلیت خود بررسی کنید.",
        )
    return session


def _set_session_status(*, actor, session, target_status, action):
    allowed = SESSION_TRANSITIONS.get(session.status, set())
    if target_status not in allowed:
        raise ValidationError(f"نمی‌توان وضعیت جلسه را از {session.status} به {target_status} تغییر داد.")
    if target_status == SessionStatus.ON_SALE and session.event.status != EventStatus.PUBLISHED:
        raise ValidationError("جلسه تا زمانی که رویدادش منتشر نشده باشد نمی‌تواند به فروش برسد.")
    old = session.status
    session.status = target_status
    session.save(update_fields=["status", "updated_at"])
    log_action(actor=actor, action=action, obj=session, changes={"from": old, "to": target_status})
    return session


@transaction.atomic
def set_session_on_sale(*, actor, session):
    assert_can_manage_event(actor, session.event)
    return _set_session_status(actor=actor, session=session, target_status=SessionStatus.ON_SALE, action="session.on_sale")


@transaction.atomic
def cancel_session(*, actor, session, reason=""):
    assert_can_manage_event(actor, session.event)
    res = _set_session_status(actor=actor, session=session, target_status=SessionStatus.CANCELLED, action="session.cancelled")
    if reason:
        log_action(actor=actor, action="session.cancelled_reason", obj=session, changes={"reason": reason})
    notify_session_attendees(
        session=session,
        notification_type=NotificationType.EVENT_CANCELLED,
        title="جلسه لغو شد",
        message=f"جلسه مربوط به {session.event.title} لغو شده است.",
    )
    return res


@transaction.atomic
def postpone_session(*, actor, session, reason=""):
    assert_can_manage_event(actor, session.event)
    res = _set_session_status(actor=actor, session=session, target_status=SessionStatus.POSTPONED, action="session.postponed")
    if reason:
        log_action(actor=actor, action="session.postponed_reason", obj=session, changes={"reason": reason})
    notify_session_attendees(
        session=session,
        notification_type=NotificationType.EVENT_POSTPONED,
        title="جلسه به تعویق افتاد",
        message=f"جلسه مربوط به {session.event.title} به تعویق افتاده است.",
    )
    return res
