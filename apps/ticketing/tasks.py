from celery import shared_task

from .services.ticketing import expire_due_reservations


@shared_task(name="ticketing.expire_due_reservations")
def expire_due_reservations_task():
    """Release expired reservation holds."""
    return expire_due_reservations()
