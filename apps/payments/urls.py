"""URL routing for the payments app."""

from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    path("", views.payment_list_view, name="payment_list"),
    path("fine/<int:fine_pk>/desk/", views.desk_collect_view, name="desk_collect"),
    path("fine/<int:fine_pk>/manual-upi/", views.manual_upi_submit_view, name="manual_upi_submit"),
    path("fine/<int:fine_pk>/online/", views.online_pay_start_view, name="online_start"),
    path("<int:pk>/verify-upi/", views.manual_upi_verify_view, name="manual_upi_verify"),
    path("<int:pk>/receipt/", views.receipt_view, name="receipt"),
    path("razorpay/webhook/", views.razorpay_webhook_view, name="razorpay_webhook"),
    path("razorpay/callback/", views.razorpay_callback_view, name="razorpay_callback"),
]
