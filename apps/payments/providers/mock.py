"""In-process mock payment provider for local development and tests."""
import uuid

from .base import PaymentProvider


class MockPaymentProvider(PaymentProvider):
    code = "MOCK"

    def create_payment(self, *, order, payment):
        transaction_id = f"mock_txn_{uuid.uuid4().hex}"
        return {
            "provider_transaction_id": transaction_id,
            "status": "PENDING",
            "checkout_url": f"/mock-checkout/{payment.id}/?token={payment.idempotency_key}",
            "amount": str(payment.amount),
            "currency": payment.currency,
        }

    def refund(self, *, payment, amount, reason="", idempotency_key=None):
        token = idempotency_key or uuid.uuid4().hex
        return {
            "provider_refund_id": f"mock_refund_{token}",
            "status": "COMPLETED",
            "amount": str(amount),
            "currency": payment.currency,
            "reason": reason,
        }
