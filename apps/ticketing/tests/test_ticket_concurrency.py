"""Concurrency test for atomic, single-use ticket check-in."""
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import close_old_connections, connection

from apps.organizations.models import OrganizationMembership, OrganizationMembershipRole
from apps.ticketing.models import Ticket, TicketStatus
from apps.ticketing.services.tickets import check_in_ticket

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(
        connection.vendor != "postgresql",
        reason="Requires PostgreSQL for select_for_update concurrency guarantees.",
    ),
]


def test_concurrent_check_in_consumes_ticket_exactly_once(
    phase5_order,
    phase5_payment,
    payment_webhook_payload,
    post_webhook,
    make_user,
):
    response = post_webhook(payment_webhook_payload(phase5_payment))
    assert response.status_code == 200
    ticket = Ticket.objects.filter(order_item__order=phase5_order).first()
    assert ticket is not None

    gate_staff = make_user("conc-gate@example.com")
    OrganizationMembership.objects.create(
        organization=phase5_order.reservation.session.event.organization,
        user=gate_staff,
        role=OrganizationMembershipRole.BOX_OFFICE,
    )

    def attempt():
        close_old_connections()
        try:
            locked = Ticket.objects.filter(pk=ticket.pk).first()
            check_in_ticket(qr_token=locked.qr_token, actor=gate_staff)
            return "ok"
        except Exception as exc:  # noqa: BLE001
            return f"err:{exc.__class__.__name__}"
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: attempt(), range(2)))

    assert results.count("ok") == 1
    assert len([r for r in results if r.startswith("err:")]) == 1
    ticket.refresh_from_db()
    assert ticket.status == TicketStatus.USED
    assert ticket.checked_in_by_id == gate_staff.id
