"""Payment and refund read queries."""
from django.db.models import Q

from apps.accounts.permissions import is_platform_admin

from ..models import Payment, Refund


def _scope(qs, user, path):
    """Limit results to the caller's own records or their organization's."""
    if is_platform_admin(user):
        return qs
    if not user or not user.is_authenticated:
        return qs.none()
    return qs.filter(
        Q(**{f"{path}user": user})
        | Q(
            **{
                f"{path}reservation__session__event__organization__memberships__user": user,
                f"{path}reservation__session__event__organization__memberships__is_active": True,
            }
        )
    ).distinct()


def payments_visible_to(user):
    qs = Payment.objects.select_related(
        "order",
        "order__reservation",
        "order__reservation__session",
        "order__reservation__session__event",
    ).prefetch_related("refunds")
    return _scope(qs, user, "order__")


def refunds_visible_to(user):
    qs = Refund.objects.select_related(
        "payment",
        "payment__order",
        "payment__order__reservation",
        "payment__order__reservation__session",
        "payment__order__reservation__session__event",
        "requested_by",
    )
    return _scope(qs, user, "payment__order__")
