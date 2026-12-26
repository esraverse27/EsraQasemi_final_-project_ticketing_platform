from django.urls import path

from .views import (
    OrderPaymentCreateView,
    PaymentDetailView,
    PaymentListView,
    PaymentWebhookView,
    RefundApproveView,
    RefundDetailView,
    RefundListView,
    RefundRequestCreateView,
)

app_name = "payments"

urlpatterns = [
    path(
        "orders/<uuid:order_pk>/payments/",
        OrderPaymentCreateView.as_view(),
        name="order-payment-create",
    ),
    path("payments/", PaymentListView.as_view(), name="payment-list"),
    path("payments/<uuid:pk>/", PaymentDetailView.as_view(), name="payment-detail"),
    path(
        "payments/webhooks/<str:provider>/",
        PaymentWebhookView.as_view(),
        name="payment-webhook",
    ),
    path(
        "payments/<uuid:payment_pk>/refunds/",
        RefundRequestCreateView.as_view(),
        name="refund-request",
    ),
    path("refunds/", RefundListView.as_view(), name="refund-list"),
    path("refunds/<uuid:pk>/", RefundDetailView.as_view(), name="refund-detail"),
    path(
        "refunds/<uuid:pk>/approve/",
        RefundApproveView.as_view(),
        name="refund-approve",
    ),
]
