"""Order API tests (Phase 5)."""
from decimal import Decimal

import pytest

from apps.orders.models import Order
from apps.ticketing.models import ReservationStatus

pytestmark = pytest.mark.django_db


def test_create_order_uses_reservation_price_snapshot(
    auth_client, phase5_buyer, phase5_reservation, phase5_ticket_type
):
    response = auth_client(phase5_buyer).post(
        "/api/v1/orders/",
        {
            "reservation_id": str(phase5_reservation.id),
            "customer_email": "buyer@example.com",
        },
        format="json",
    )

    assert response.status_code == 201
    assert response.data["subtotal"] == "100.00"
    assert response.data["service_fee"] == "5.00"
    assert response.data["discount_amount"] == "0.00"
    assert response.data["total_amount"] == "105.00"
    assert response.data["currency"] == "USD"
    assert response.data["status"] == "AWAITING_PAYMENT"
    assert len(response.data["items"]) == 1
    assert response.data["items"][0]["unit_price"] == "50.00"
    assert response.data["items"][0]["total_price"] == "100.00"

    order = Order.objects.get(pk=response.data["id"])
    assert order.reservation_id == phase5_reservation.id

    # Later price changes must not alter existing orders.
    phase5_ticket_type.price = Decimal("999.00")
    phase5_ticket_type.save(update_fields=["price"])
    order.refresh_from_db()
    assert order.total_amount == Decimal("105.00")


def test_other_user_cannot_create_order_from_reservation(
    auth_client, phase5_other_buyer, phase5_reservation
):
    response = auth_client(phase5_other_buyer).post(
        "/api/v1/orders/",
        {"reservation_id": str(phase5_reservation.id)},
        format="json",
    )

    assert response.status_code == 403
    assert not Order.objects.exists()


def test_reservation_can_only_be_ordered_once(auth_client, phase5_buyer, phase5_reservation):
    client = auth_client(phase5_buyer)
    payload = {"reservation_id": str(phase5_reservation.id)}
    assert client.post("/api/v1/orders/", payload, format="json").status_code == 201
    second = client.post("/api/v1/orders/", payload, format="json")
    assert second.status_code == 400
    assert Order.objects.count() == 1


def test_paid_order_items_are_not_editable_via_customer_api(
    auth_client,
    phase5_buyer,
    phase5_order,
    phase5_payment,
    payment_webhook_payload,
    post_webhook,
):
    response = post_webhook(payment_webhook_payload(phase5_payment))
    assert response.status_code == 200

    phase5_order.refresh_from_db()
    phase5_order.reservation.refresh_from_db()
    assert phase5_order.status == "PAID"
    assert phase5_order.reservation.status == ReservationStatus.CONFIRMED

    client = auth_client(phase5_buyer)
    url = f"/api/v1/orders/{phase5_order.id}/"
    assert client.patch(url, {"total_amount": "1.00"}, format="json").status_code == 405
    assert client.put(url, {}, format="json").status_code == 405

    phase5_order.refresh_from_db()
    assert phase5_order.total_amount == Decimal("105.00")


def test_order_list_only_returns_visible_orders(
    auth_client, phase5_buyer, phase5_other_buyer, phase5_order
):
    mine = auth_client(phase5_buyer).get("/api/v1/orders/")
    assert mine.status_code == 200
    assert [row["id"] for row in mine.data["results"]] == [str(phase5_order.id)]

    others = auth_client(phase5_other_buyer).get("/api/v1/orders/")
    assert others.status_code == 200
    assert others.data["results"] == []
