"""Celery tasks for asynchronous notification delivery."""
from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from apps.accounts.models import User

from .models import Notification, NotificationChannel


@shared_task(bind=True, ignore_result=True, max_retries=3)
def send_notification(
    self,
    *,
    user_id,
    notification_type,
    title,
    message,
    channel=NotificationChannel.IN_APP,
):
    """Persist a notification and send an email when requested."""
    try:
        user = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        return None

    notification = Notification.objects.create(
        user=user,
        notification_type=notification_type,
        title=title,
        message=message,
        channel=channel,
    )

    if channel == NotificationChannel.EMAIL:
        try:
            send_mail(
                title,
                message,
                settings.DEFAULT_FROM_EMAIL,
                [user.email],
                fail_silently=False,
            )
        except Exception as exc:  # noqa: BLE001
            # Keep the in-app record; let Celery retry email delivery.
            raise self.retry(exc=exc, countdown=60) from exc

    notification.sent_at = timezone.now()
    notification.save(update_fields=["sent_at", "updated_at"])
    return str(notification.pk)
