"""Payment provider unit tests."""
from types import SimpleNamespace

from ..providers.mock import MockPaymentProvider


def test_mock_refund_is_idempotent_by_key():
    provider = MockPaymentProvider()
    key = "refund-123"
    payment = SimpleNamespace(currency="USD")

    first = provider.refund(payment=payment, amount="10.00", idempotency_key=key)
    second = provider.refund(payment=payment, amount="10.00", idempotency_key=key)

    assert first["provider_refund_id"] == second["provider_refund_id"]
