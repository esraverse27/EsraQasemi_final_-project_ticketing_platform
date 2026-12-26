"""Payment provider interface and signature utilities."""
import hashlib
import hmac
from abc import ABC, abstractmethod

from rest_framework.exceptions import PermissionDenied


class PaymentProvider(ABC):
    """Minimal provider contract used by this project."""

    code = ""

    @abstractmethod
    def create_payment(self, *, order, payment):
        """Create/prepare a payment and return gateway metadata."""

    @abstractmethod
    def refund(self, *, payment, amount, reason="", idempotency_key=None):
        """Create a refund and return gateway metadata.

        ``idempotency_key`` must be used by real providers so a retried call
        cannot issue a second refund.
        """

    def verify_signature(self, *, raw_body, signature, secret):
        """Verify HMAC-SHA256 signature over the raw webhook body."""
        if not signature or not secret:
            raise PermissionDenied("امضای پرداخت وجود ندارد.")
        expected = hmac.new(
            secret.encode("utf-8"), raw_body, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise PermissionDenied("امضای پرداخت نامعتبر است.")
        return True
