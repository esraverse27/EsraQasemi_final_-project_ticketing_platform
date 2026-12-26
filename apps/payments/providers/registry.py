"""Payment provider registry."""
from django.conf import settings
from rest_framework.exceptions import ValidationError

from .mock import MockPaymentProvider


PROVIDERS = {provider.code: provider for provider in [MockPaymentProvider()]}


def get_provider(code=None):
    code = (code or settings.PAYMENT_PROVIDER).upper()
    try:
        return PROVIDERS[code]
    except KeyError as exc:
        raise ValidationError(f"ارائه‌دهنده پرداخت پشتیبانی‌نشده: {code}.") from exc


def available_providers():
    return sorted(PROVIDERS)
