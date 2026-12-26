"""نمایه‌های پرداخت، فراخوان بازگشت و بازگشت وجه."""
from django.conf import settings
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.permissions import IsPlatformAdmin
from apps.orders.selectors.orders import orders_visible_to

from .selectors.payments import payments_visible_to, refunds_visible_to
from .serializers import (
    PaymentInitiateSerializer,
    PaymentSerializer,
    RefundApproveSerializer,
    RefundRequestSerializer,
    RefundSerializer,
)
from .services.payments import handle_payment_webhook


class OrderPaymentCreateView(generics.CreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = PaymentInitiateSerializer

    def get_order(self):
        if not hasattr(self, "_order"):
            self._order = get_object_or_404(
                orders_visible_to(self.request.user), pk=self.kwargs["order_pk"]
            )
        return self._order

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if not getattr(self, "swagger_fake_view", False):
            ctx["order"] = self.get_order()
        return ctx

    @extend_schema(request=PaymentInitiateSerializer, responses=PaymentSerializer)
    def post(self, request, *args, **kwargs):
        return self.create(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payment = serializer.save()
        return Response(
            PaymentSerializer(payment, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class PaymentListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = PaymentSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return PaymentSerializer.Meta.model.objects.none()
        return payments_visible_to(self.request.user)


class PaymentDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = PaymentSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return PaymentSerializer.Meta.model.objects.none()
        return payments_visible_to(self.request.user)


class PaymentWebhookView(APIView):
    """فراخوان‌های ارائه‌دهنده پرداخت؛ احراز هویت با امضای HMAC انجام می‌شود."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "payment_webhook"

    @extend_schema(
        request=inline_serializer(
            name="PaymentWebhookRequest",
            fields={
                "event_id": serializers.CharField(),
                "type": serializers.CharField(required=False),
                "status": serializers.CharField(),
                "payment_id": serializers.UUIDField(required=False),
                "idempotency_key": serializers.CharField(required=False),
                "provider_transaction_id": serializers.CharField(required=False),
                "amount": serializers.DecimalField(max_digits=12, decimal_places=2),
                "currency": serializers.CharField(max_length=3),
            },
        ),
        responses=inline_serializer(
            name="PaymentWebhookResponse",
            fields={
                "received": serializers.BooleanField(),
                "duplicate": serializers.BooleanField(),
                "payment_id": serializers.UUIDField(),
                "order_id": serializers.UUIDField(),
                "status": serializers.CharField(),
            },
        ),
    )
    def post(self, request, provider):
        result = handle_payment_webhook(
            provider_code=provider,
            raw_body=request.body,
            signature=request.META.get("HTTP_X_PAYMENT_SIGNATURE"),
            secret=settings.PAYMENT_WEBHOOK_SECRET,
        )
        payment = result["payment"]
        return Response(
            {
                "received": True,
                "duplicate": result["duplicate"],
                "payment_id": str(payment.id),
                "order_id": str(payment.order_id),
                "status": result["status"],
            },
            status=status.HTTP_200_OK,
        )


class RefundRequestCreateView(generics.CreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = RefundRequestSerializer

    def get_payment(self):
        if not hasattr(self, "_payment"):
            self._payment = get_object_or_404(
                payments_visible_to(self.request.user), pk=self.kwargs["payment_pk"]
            )
        return self._payment

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if not getattr(self, "swagger_fake_view", False):
            ctx["payment"] = self.get_payment()
        return ctx

    @extend_schema(request=RefundRequestSerializer, responses=RefundSerializer)
    def post(self, request, *args, **kwargs):
        return self.create(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        refund = serializer.save()
        return Response(
            RefundSerializer(refund, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class RefundListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = RefundSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return RefundSerializer.Meta.model.objects.none()
        return refunds_visible_to(self.request.user)


class RefundDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = RefundSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return RefundSerializer.Meta.model.objects.none()
        return refunds_visible_to(self.request.user)


class RefundApproveView(APIView):
    permission_classes = [IsPlatformAdmin]
    serializer_class = RefundApproveSerializer

    @extend_schema(request=None, responses=RefundSerializer)
    def post(self, request, pk):
        refund = get_object_or_404(refunds_visible_to(request.user), pk=pk)
        serializer = RefundApproveSerializer(
            data={}, context={"request": request, "refund": refund}
        )
        serializer.is_valid(raise_exception=True)
        refund = serializer.save()
        return Response(RefundSerializer(refund, context={"request": request}).data)
