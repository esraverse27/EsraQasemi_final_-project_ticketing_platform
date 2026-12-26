from celery import shared_task

from .services.refunds import reconcile_stale_payments


@shared_task(name="payments.reconcile_stale_payments")
def reconcile_stale_payments_task():
    """Cancel unconfirmed payments after their reservation hold expires."""
    return reconcile_stale_payments()
