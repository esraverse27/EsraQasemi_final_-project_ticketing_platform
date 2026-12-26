"""Payment, webhook, and refund API tests (Phase 5)."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.orders.models import OrderStatus
from apps.ticketing.models import ReservationStatus, TicketReservation
from apps.ticketing.services.ticketing import expire_due_reservations

from ..models import Payment, PaymentEvent, PaymentStatus, Refund, RefundStatus
from ..services.refunds import reconcile_stale_payments

pytestmark = pytest.mark.django_db


def test_duplicate_webhook_is_idempotent(
    phase5_order, phase5_payment, payment_webhook_payload, post_webhook
):
    payload = payment_webhook_payload(phase5_payment, event_id="evt-duplicate")

    first = post_webhook(payload)
    second = post_webhook(payload)

    assert first.status_code == 200
    assert first.data["duplicate"] is False
    assert second.status_code == 200
    assert second.data["duplicate"] is True
    assert PaymentEvent.objects.count() == 1

    phase5_payment.refresh_from_db()
    phase5_order.refresh_from_db()
    phase5_order.reservation.refresh_from_db()
    assert phase5_payment.status == PaymentStatus.SUCCESS
    assert phase5_payment.paid_at is not None
    assert phase5_order.status == OrderStatus.PAID
    assert phase5_order.reservation.status == ReservationStatus.CONFIRMED


def test_webhook_with_invalid_signature_is_rejected(
    phase5_order, phase5_payment, payment_webhook_payload, post_webhook
):
    response = post_webhook(
        payment_webhook_payload(phase5_payment), signature="invalid-signature"
    )

    assert response.status_code == 403
    phase5_payment.refresh_from_db()
    phase5_order.refresh_from_db()
    assert phase5_payment.status == PaymentStatus.PENDING
    assert phase5_order.status == OrderStatus.AWAITING_PAYMENT
    assert PaymentEvent.objects.count() == 0


def test_webhook_amount_mismatch_is_rejected(
    phase5_order, phase5_payment, payment_webhook_payload, post_webhook
):
    response = post_webhook(
        payment_webhook_payload(phase5_payment, amount="1.00", event_id="evt-bad-amount")
    )

    assert response.status_code == 400
    phase5_order.refresh_from_db()
    assert phase5_order.status == OrderStatus.AWAITING_PAYMENT
    assert PaymentEvent.objects.count() == 0


def test_webhook_currency_mismatch_is_rejected(
    phase5_order, phase5_payment, payment_webhook_payload, post_webhook
):
    response = post_webhook(
        payment_webhook_payload(phase5_payment, currency="NGN", event_id="evt-bad-currency")
    )

    assert response.status_code == 400
    phase5_order.refresh_from_db()
    assert phase5_order.status == OrderStatus.AWAITING_PAYMENT


def test_failed_callback_allows_new_payment_attempt(
    auth_client, phase5_buyer, phase5_order, phase5_payment, payment_webhook_payload, post_webhook
):
    failed = post_webhook(
        payment_webhook_payload(
            phase5_payment,
            event_id="evt-failed",
            status="FAILED",
            type="payment.failed",
        )
    )
    assert failed.status_code == 200

    phase5_payment.refresh_from_db()
    phase5_order.refresh_from_db()
    assert phase5_payment.status == PaymentStatus.FAILED
    assert phase5_order.status == OrderStatus.FAILED

    response = auth_client(phase5_buyer).post(
        f"/api/v1/orders/{phase5_order.id}/payments/", {}, format="json"
    )
    assert response.status_code == 201
    retry = Payment.objects.get(pk=response.data["id"])

    success = post_webhook(
        payment_webhook_payload(retry, event_id="evt-retry-success")
    )
    assert success.status_code == 200
    phase5_order.refresh_from_db()
    assert phase5_order.status == OrderStatus.PAID


def test_payment_initiation_is_idempotent_by_key(
    auth_client, phase5_buyer, phase5_order
):
    client = auth_client(phase5_buyer)
    payload = {"idempotency_key": "my-unique-key-123"}

    first = client.post(
        f"/api/v1/orders/{phase5_order.id}/payments/", payload, format="json"
    )
    second = client.post(
        f"/api/v1/orders/{phase5_order.id}/payments/", payload, format="json"
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.data["id"] == second.data["id"]
    assert Payment.objects.filter(order=phase5_order).count() == 1


def test_other_user_cannot_initiate_payment(
    auth_client, phase5_other_buyer, phase5_order
):
    response = auth_client(phase5_other_buyer).post(
        f"/api/v1/orders/{phase5_order.id}/payments/", {}, format="json"
    )
    assert response.status_code == 404
    assert not Payment.objects.exists()


def test_partial_then_full_refund_workflow(
    auth_client,
    phase5_buyer,
    phase5_other_buyer,
    phase5_staff,
    phase5_order,
    phase5_payment,
    payment_webhook_payload,
    post_webhook,
):
    assert post_webhook(payment_webhook_payload(phase5_payment)).status_code == 200

    client = auth_client(phase5_buyer)
    partial = client.post(
        f"/api/v1/payments/{phase5_payment.id}/refunds/",
        {"amount": "30.00", "reason": "Partial cancellation"},
        format="json",
    )
    assert partial.status_code == 201
    assert partial.data["status"] == RefundStatus.REQUESTED

    # A customer cannot approve a refund.
    denied = client.post(f"/api/v1/refunds/{partial.data['id']}/approve/", {}, format="json")
    assert denied.status_code == 403

    approved = auth_client(phase5_staff).post(
        f"/api/v1/refunds/{partial.data['id']}/approve/", {}, format="json"
    )
    assert approved.status_code == 200
    assert approved.data["status"] == RefundStatus.COMPLETED
    assert approved.data["provider_refund_id"]

    phase5_payment.refresh_from_db()
    phase5_order.refresh_from_db()
    assert phase5_payment.status == PaymentStatus.PARTIALLY_REFUNDED
    assert phase5_order.status == OrderStatus.PARTIALLY_REFUNDED

    full = client.post(
        f"/api/v1/payments/{phase5_payment.id}/refunds/",
        {"amount": "75.00", "reason": "Remaining refund"},
        format="json",
    )
    assert full.status_code == 201
    approved_full = auth_client(phase5_staff).post(
        f"/api/v1/refunds/{full.data['id']}/approve/", {}, format="json"
    )
    assert approved_full.status_code == 200

    phase5_payment.refresh_from_db()
    phase5_order.refresh_from_db()
    phase5_order.reservation.refresh_from_db()
    assert phase5_payment.status == PaymentStatus.REFUNDED
    assert phase5_order.status == OrderStatus.REFUNDED
    assert phase5_order.reservation.status == ReservationStatus.CANCELLED
    assert Refund.objects.filter(payment=phase5_payment, status=RefundStatus.COMPLETED).count() == 2

    over_refund = client.post(
        f"/api/v1/payments/{phase5_payment.id}/refunds/",
        {"amount": "1.00"},
        format="json",
    )
    assert over_refund.status_code == 400


def test_customer_cannot_request_refund_for_another_users_payment(
    auth_client, phase5_other_buyer, phase5_payment
):
    response = auth_client(phase5_other_buyer).post(
        f"/api/v1/payments/{phase5_payment.id}/refunds/",
        {"amount": "10.00"},
        format="json",
    )
    assert response.status_code == 404
    assert not Refund.objects.exists()


def test_reconciliation_expires_stale_unconfirmed_payments(
    phase5_order, phase5_payment, phase5_reservation
):
    now = timezone.now()
    Payment.objects.filter(pk=phase5_payment.pk).update(created_at=now - timedelta(minutes=20))
    TicketReservation.objects.filter(pk=phase5_reservation.pk).update(
        expires_at=now - timedelta(minutes=1)
    )

    count = reconcile_stale_payments(now=now)

    assert count == 1
    phase5_payment.refresh_from_db()
    phase5_order.refresh_from_db()
    phase5_reservation.refresh_from_db()
    assert phase5_payment.status == PaymentStatus.CANCELLED
    assert phase5_order.status == OrderStatus.EXPIRED
    assert phase5_reservation.status == ReservationStatus.EXPIRED


def test_refund_list_scoped_to_visible_payments(
    auth_client, phase5_buyer, phase5_other_buyer, phase5_payment, payment_webhook_payload, post_webhook
):
    assert post_webhook(payment_webhook_payload(phase5_payment)).status_code == 200
    refund = Refund.objects.create(
        payment=phase5_payment,
        amount=Decimal("10.00"),
        reason="Test",
        requested_by=phase5_buyer,
    )

    mine = auth_client(phase5_buyer).get("/api/v1/refunds/")
    assert mine.status_code == 200
    assert [row["id"] for row in mine.data["results"]] == [str(refund.id)]

    others = auth_client(phase5_other_buyer).get("/api/v1/refunds/")
    assert others.status_code == 200
    assert others.data["results"] == []


def test_idempotency_key_cannot_be_reused_for_another_order(
    auth_client, phase5_buyer, phase5_session, phase5_ticket_type, phase5_order
):
    from apps.orders.services.orders import create_order_from_reservation
    from apps.ticketing.services.ticketing import create_reservation

    second_reservation = create_reservation(
        actor=phase5_buyer,
        session=phase5_session,
        items=[{"ticket_type_id": phase5_ticket_type.id, "quantity": 1}],
    )
    second_order = create_order_from_reservation(
        actor=phase5_buyer, reservation=second_reservation
    )

    response = auth_client(phase5_buyer).post(
        f"/api/v1/orders/{second_order.id}/payments/",
        {"idempotency_key": "global-unique-key"},
        format="json",
    )
    assert response.status_code == 201

    conflict = auth_client(phase5_buyer).post(
        f"/api/v1/orders/{phase5_order.id}/payments/",
        {"idempotency_key": "global-unique-key"},
        format="json",
    )
    assert conflict.status_code == 400
    assert Payment.objects.count() == 1


def test_late_success_callback_does_not_consume_released_inventory(
    phase5_order, phase5_payment, phase5_reservation, payment_webhook_payload, post_webhook
):
    now = timezone.now()
    TicketReservation.objects.filter(pk=phase5_reservation.pk).update(
        expires_at=now - timedelta(minutes=1)
    )
    assert expire_due_reservations(now=now) == 1

    response = post_webhook(
        payment_webhook_payload(phase5_payment, event_id="evt-late-success")
    )
    assert response.status_code == 200

    phase5_payment.refresh_from_db()
    phase5_order.refresh_from_db()
    phase5_reservation.refresh_from_db()
    assert phase5_payment.status == PaymentStatus.SUCCESS
    assert phase5_payment.gateway_response["late_confirmation"] is True
    assert phase5_order.status == OrderStatus.FAILED
    assert phase5_reservation.status == ReservationStatus.EXPIRED
