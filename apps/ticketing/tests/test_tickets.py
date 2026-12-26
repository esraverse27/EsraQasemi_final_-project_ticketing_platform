"""Phase 6: issued tickets, QR tokens, check-in, and permissions."""
from datetime import timedelta

import pytest
from django.contrib.auth.models import Group
from django.core import mail
from django.utils import timezone

from apps.accounts.roles import Role
from apps.notifications.models import Notification, NotificationChannel, NotificationType
from apps.organizations.models import OrganizationMembership, OrganizationMembershipRole
from apps.organizations.services.organizations import add_organization_member
from apps.payments.services.refunds import complete_refund, request_refund
from apps.ticketing.models import Ticket, TicketStatus
from apps.ticketing.services.tickets import generate_qr_token, issue_tickets_for_order

pytestmark = pytest.mark.django_db


@pytest.fixture
def paid_order_with_tickets(phase5_order, phase5_payment, payment_webhook_payload, post_webhook):
    response = post_webhook(payment_webhook_payload(phase5_payment))
    assert response.status_code == 200
    phase5_order.refresh_from_db()
    return phase5_order


@pytest.fixture
def gate_staff(make_user, phase5_organization, phase5_owner):
    user = make_user("gate-staff@example.com")
    add_organization_member(
        organization=phase5_organization,
        actor=phase5_owner,
        user=user,
        role=OrganizationMembershipRole.BOX_OFFICE,
    )
    return user


def test_tickets_are_issued_only_after_verified_payment(
    phase5_order, phase5_payment, payment_webhook_payload, post_webhook
):
    assert Ticket.objects.filter(order_item__order=phase5_order).count() == 0

    # Forged/unsigned callback must not issue tickets.
    bad = post_webhook(
        payment_webhook_payload(phase5_payment), signature="invalid-signature"
    )
    assert bad.status_code == 403
    assert Ticket.objects.count() == 0

    ok = post_webhook(payment_webhook_payload(phase5_payment))
    assert ok.status_code == 200
    assert Ticket.objects.filter(order_item__order=phase5_order).count() == 2

    # Replaying the same webhook must not duplicate tickets.
    replay = post_webhook(payment_webhook_payload(phase5_payment))
    assert replay.status_code == 200
    assert Ticket.objects.filter(order_item__order=phase5_order).count() == 2
    assert issue_tickets_for_order(order=phase5_order) == []


def test_qr_tokens_are_unique_unpredictable_and_contain_no_pii(paid_order_with_tickets):
    tickets = list(Ticket.objects.filter(order_item__order=paid_order_with_tickets))
    tokens = [t.qr_token for t in tickets]
    assert len(set(tokens)) == 2
    assert len(set(t.ticket_code for t in tickets)) == 2
    for ticket in tickets:
        assert len(ticket.qr_token) >= 40
        assert paid_order_with_tickets.user.email.lower() not in ticket.qr_token.lower()
        assert str(paid_order_with_tickets.id) not in ticket.qr_token
        assert ticket.qr_token != str(ticket.ticket_code)
    assert generate_qr_token() not in tokens


def test_ticket_list_and_detail_are_owner_scoped(
    auth_client, paid_order_with_tickets, phase5_buyer, phase5_other_buyer, gate_staff
):
    ticket = Ticket.objects.filter(order_item__order=paid_order_with_tickets).first()
    owner_client = auth_client(phase5_buyer)
    other_client = auth_client(phase5_other_buyer)

    assert owner_client.get("/api/v1/tickets/").status_code == 200
    assert owner_client.get("/api/v1/tickets/").data["count"] == 2
    assert owner_client.get(f"/api/v1/tickets/{ticket.id}/").status_code == 200

    assert other_client.get("/api/v1/tickets/").data["count"] == 0
    assert other_client.get(f"/api/v1/tickets/{ticket.id}/").status_code == 404

    # Gate staff for the organizing org can see tickets at the gate.
    assert auth_client(gate_staff).get(f"/api/v1/tickets/{ticket.id}/").status_code == 200


def test_validate_and_check_in_require_authorization(
    auth_client, paid_order_with_tickets, phase5_buyer, phase5_other_buyer, gate_staff
):
    ticket = Ticket.objects.filter(order_item__order=paid_order_with_tickets).first()
    payload = {"qr_token": ticket.qr_token}

    for user in (phase5_buyer, phase5_other_buyer):
        client = auth_client(user)
        assert client.post("/api/v1/tickets/validate/", payload).status_code == 403
        assert client.post("/api/v1/tickets/check-in/", payload).status_code == 403
    ticket.refresh_from_db()
    assert ticket.status == TicketStatus.VALID

    staff_client = auth_client(gate_staff)
    validated = staff_client.post("/api/v1/tickets/validate/", payload)
    assert validated.status_code == 200
    assert validated.data["status"] == TicketStatus.VALID
    ticket.refresh_from_db()
    assert ticket.status == TicketStatus.VALID  # validation does not consume

    checked_in = staff_client.post("/api/v1/tickets/check-in/", payload)
    assert checked_in.status_code == 200
    assert checked_in.data["status"] == TicketStatus.USED
    ticket.refresh_from_db()
    assert ticket.checked_in_by_id == gate_staff.id
    assert ticket.checked_in_at is not None

    # Duplicate check-in and validation are rejected.
    assert staff_client.post("/api/v1/tickets/check-in/", payload).status_code == 400
    assert staff_client.post("/api/v1/tickets/validate/", payload).status_code == 400


def test_platform_box_office_role_can_check_in(
    auth_client, paid_order_with_tickets, make_user
):
    staff = make_user("platform-box-office@example.com")
    Group.objects.get_or_create(name=Role.BOX_OFFICE)[0]
    staff.groups.add(Group.objects.get(name=Role.BOX_OFFICE))
    ticket = Ticket.objects.filter(order_item__order=paid_order_with_tickets).first()
    response = auth_client(staff).post(
        "/api/v1/tickets/check-in/", {"qr_token": ticket.qr_token}
    )
    assert response.status_code == 200


def test_unknown_qr_token_is_rejected(auth_client, gate_staff):
    response = auth_client(gate_staff).post(
        "/api/v1/tickets/check-in/", {"qr_token": "not-a-real-token"}
    )
    assert response.status_code == 400


def test_refunded_ticket_cannot_be_validated_or_checked_in(
    auth_client,
    gate_staff,
    paid_order_with_tickets,
    phase5_payment,
    phase5_staff,
):
    ticket = Ticket.objects.filter(order_item__order=paid_order_with_tickets).first()
    refund = request_refund(
        actor=phase5_staff,
        payment=phase5_payment,
        amount=paid_order_with_tickets.total_amount,
        reason="Customer request",
    )
    complete_refund(actor=phase5_staff, refund=refund)
    ticket.refresh_from_db()
    assert ticket.status == TicketStatus.REFUNDED

    client = auth_client(gate_staff)
    assert client.post("/api/v1/tickets/validate/", {"qr_token": ticket.qr_token}).status_code == 400
    assert client.post("/api/v1/tickets/check-in/", {"qr_token": ticket.qr_token}).status_code == 400


def test_cancelled_ticket_cannot_be_checked_in(auth_client, gate_staff, paid_order_with_tickets):
    ticket = Ticket.objects.filter(order_item__order=paid_order_with_tickets).first()
    ticket.status = TicketStatus.CANCELLED
    ticket.save(update_fields=["status", "updated_at"])
    response = auth_client(gate_staff).post(
        "/api/v1/tickets/check-in/", {"qr_token": ticket.qr_token}
    )
    assert response.status_code == 400


def test_other_organization_gate_staff_cannot_check_in(
    auth_client, paid_order_with_tickets, make_user, phase5_owner
):
    from apps.organizations.services.organizations import create_organization

    other_org = create_organization(
        actor=phase5_owner,
        name="Unrelated Org",
        email="unrelated@example.com",
        phone_number="0700000000",
    )
    outsider = make_user("other-gate@example.com")
    add_organization_member(
        organization=other_org,
        actor=phase5_owner,
        user=outsider,
        role=OrganizationMembershipRole.BOX_OFFICE,
    )
    ticket = Ticket.objects.filter(order_item__order=paid_order_with_tickets).first()
    client = auth_client(outsider)
    assert client.post("/api/v1/tickets/validate/", {"qr_token": ticket.qr_token}).status_code == 403
    assert client.post("/api/v1/tickets/check-in/", {"qr_token": ticket.qr_token}).status_code == 403


def test_notifications_created_on_ticket_issuance_and_owner_scoped(
    auth_client, paid_order_with_tickets, phase5_buyer, phase5_other_buyer
):
    notifications = Notification.objects.filter(user=phase5_buyer)
    assert notifications.filter(notification_type=NotificationType.PAYMENT_SUCCESS).exists()
    assert notifications.filter(notification_type=NotificationType.TICKET_ISSUED).exists()
    assert all(n.channel == NotificationChannel.IN_APP and n.sent_at for n in notifications)

    client = auth_client(phase5_buyer)
    listed = client.get("/api/v1/notifications/")
    assert listed.status_code == 200
    assert listed.data["count"] >= 2
    notification = notifications.first()
    assert client.get(f"/api/v1/notifications/{notification.id}/").status_code == 200
    marked = client.post(f"/api/v1/notifications/{notification.id}/mark-read/")
    assert marked.status_code == 200
    assert marked.data["is_read"] is True

    other = auth_client(phase5_other_buyer)
    assert other.get("/api/v1/notifications/").data["count"] == 0
    assert other.get(f"/api/v1/notifications/{notification.id}/").status_code == 404
    assert other.post(f"/api/v1/notifications/{notification.id}/mark-read/").status_code == 404


def test_email_notification_channel_delivers(
    paid_order_with_tickets, phase5_buyer
):
    from apps.notifications.services.notifications import notify_user

    notify_user(
        user=phase5_buyer,
        notification_type=NotificationType.ORDER_CONFIRMATION,
        title="Order confirmation",
        message="Your order is confirmed.",
        channel=NotificationChannel.EMAIL,
    )
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [phase5_buyer.email]
    assert Notification.objects.filter(
        user=phase5_buyer, channel=NotificationChannel.EMAIL, sent_at__isnull=False
    ).exists()


def test_session_cancellation_notifies_ticket_holders(
    paid_order_with_tickets, phase5_owner, phase5_session, phase5_buyer
):
    from apps.events.services.events import cancel_session

    cancel_session(actor=phase5_owner, session=phase5_session, reason="Weather")
    assert Notification.objects.filter(
        user=phase5_buyer, notification_type=NotificationType.EVENT_CANCELLED
    ).exists()
