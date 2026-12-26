"""سریالایزرهای پرداخت و بازگشت وجه."""
from decimal import Decimal

from rest_framework import serializers

from .models import Payment, Refund
from .services.payments import initiate_payment
from .services.refunds import complete_refund, request_refund


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        # Deliberately exclude ``gateway_response`` and ``idempotency_key``:
        # raw provider payloads can contain checkout tokens/signatures and the
        # key is a retry secret, neither of which belongs in a general API read.
        fields = [
            "id",
            "order",
            "provider",
            "provider_transaction_id",
            "amount",
            "currency",
            "status",
            "paid_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class PaymentInitiateSerializer(serializers.Serializer):
    idempotency_key = serializers.CharField(
        max_length=64, required=False, allow_blank=False
    )

    def create(self, validated_data):
        return initiate_payment(
            actor=self.context["request"].user,
            order=self.context["order"],
            idempotency_key=validated_data.get("idempotency_key"),
        )


class RefundSerializer(serializers.ModelSerializer):
    class Meta:
        model = Refund
        fields = [
            "id",
            "payment",
            "amount",
            "reason",
            "status",
            "provider_refund_id",
            "requested_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class RefundRequestSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01")
    )
    reason = serializers.CharField(
        max_length=500, required=False, allow_blank=True, default=""
    )

    def create(self, validated_data):
        return request_refund(
            actor=self.context["request"].user,
            payment=self.context["payment"],
            amount=validated_data["amount"],
            reason=validated_data.get("reason", ""),
        )


class RefundApproveSerializer(serializers.Serializer):
    def save(self, **kwargs):
        return complete_refund(
            actor=self.context["request"].user, refund=self.context["refund"]
        )
