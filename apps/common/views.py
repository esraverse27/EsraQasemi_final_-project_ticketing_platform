import hashlib
import hmac
import json
import uuid

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.views.generic import TemplateView
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken

from apps.payments.models import Payment, PaymentStatus
from apps.payments.services.payments import handle_payment_webhook


class UIView(TemplateView):
    template_name = "ui/index.html"


@require_POST
def demo_confirm_payment(request):
    """Simulate a signed MOCK gateway callback for the browser demo only.

    Available only when DEBUG=True and the MOCK provider is active. The secret
    never leaves the server; the real webhook verification service is used.
    """
    if not settings.DEBUG or settings.PAYMENT_PROVIDER != "MOCK":
        return JsonResponse(
            {"detail": "شبیه‌سازی پرداخت فقط در محیط توسعه با ارائه‌دهنده MOCK مجاز است."},
            status=404,
        )
    try:
        user = JWTAuthentication().authenticate(request)[0]
    except (AuthenticationFailed, InvalidToken, TypeError):
        return JsonResponse({"detail": "احراز هویت الزامی است."}, status=401)

    try:
        body = json.loads(request.body.decode("utf-8"))
        payment = Payment.objects.select_related("order").get(pk=str(body.get("payment_id") or ""))
    except (ValueError, TypeError, Payment.DoesNotExist):
        return JsonResponse({"detail": "پرداخت یافت نشد."}, status=404)

    if payment.order.user_id != user.id:
        return JsonResponse({"detail": "شما مجوز پرداخت این سفارش را ندارید."}, status=403)

    if payment.status == PaymentStatus.SUCCESS:
        return JsonResponse(
            {"status": str(payment.status), "payment_id": str(payment.id), "duplicate": True}
        )

    payload = {
        "event_id": f"demo-ui-{uuid.uuid4()}",
        "type": "payment.succeeded",
        "status": "SUCCESS",
        "payment_id": str(payment.id),
        "amount": str(payment.amount),
        "currency": payment.currency,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    signature = hmac.new(
        settings.PAYMENT_WEBHOOK_SECRET.encode("utf-8"), raw, hashlib.sha256
    ).hexdigest()
    # Local browser demo works without a Redis worker by running notification
    # tasks eagerly; webhook signature verification is still enforced.
    from config.celery import app as celery_app

    previous_eager = celery_app.conf.task_always_eager
    celery_app.conf.task_always_eager = True
    try:
        result = handle_payment_webhook(
            provider_code=payment.provider,
            raw_body=raw,
            signature=signature,
            secret=settings.PAYMENT_WEBHOOK_SECRET,
        )
    finally:
        celery_app.conf.task_always_eager = previous_eager
    return JsonResponse({"status": str(result["status"]), "payment_id": str(payment.id)})
