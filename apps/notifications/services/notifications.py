"""Notification dispatch helpers used by domain services."""
from ..models import NotificationChannel
from ..tasks import send_notification


def notify_user(
    *,
    user,
    notification_type,
    title,
    message,
    channel=NotificationChannel.IN_APP,
):
    """Queue an asynchronous notification for ``user``.

    The task never trusts client-supplied data and Celery runs eagerly during
    tests.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return send_notification.delay(
        user_id=str(user.pk),
        notification_type=notification_type,
        title=title,
        message=message,
        channel=channel,
    )


def notify_ticket_holders(
    *,
    ticket_qs,
    notification_type,
    title,
    message,
    channel=NotificationChannel.IN_APP,
):
    """Notify every distinct ticket holder matched by ``ticket_qs``."""
    from apps.accounts.models import User
    from apps.ticketing.models import TicketStatus

    user_ids = (
        ticket_qs.filter(status__in=[TicketStatus.VALID, TicketStatus.USED])
        .values_list("order_item__order__user_id", flat=True)
        .distinct()
    )
    users = User.objects.filter(pk__in=list(user_ids))
    return [
        notify_user(
            user=user,
            notification_type=notification_type,
            title=title,
            message=message,
            channel=channel,
        )
        for user in users
    ]


def notify_event_attendees(*, event, notification_type, title, message):
    from apps.ticketing.models import Ticket

    return notify_ticket_holders(
        ticket_qs=Ticket.objects.filter(session__event=event),
        notification_type=notification_type,
        title=title,
        message=message,
    )


def notify_session_attendees(*, session, notification_type, title, message):
    from apps.ticketing.models import Ticket

    return notify_ticket_holders(
        ticket_qs=Ticket.objects.filter(session=session),
        notification_type=notification_type,
        title=title,
        message=message,
    )
