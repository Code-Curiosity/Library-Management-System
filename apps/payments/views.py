"""Thin views for payments: desk collection, Razorpay checkout & webhook, receipts."""

import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.accounts.permissions import require_permission_check
from apps.audit.services import get_client_ip
from apps.core import services as core_services
from apps.fines.models import Fine
from apps.reports.services import local_day_bounds

from . import permissions, services
from .forms import DeskCollectForm, ManualUPIForm
from .models import Payment


@require_permission_check(permissions.can_collect_payment)
def payment_list_view(request):
    period = request.GET.get("period", "all")
    mode_filter = request.GET.get("mode", "")
    today, day_start, day_end = local_day_bounds()

    base_qs = Payment.objects.select_related("member", "fine", "received_by")
    if mode_filter == "online":
        base_qs = base_qs.filter(mode=Payment.Mode.ONLINE)
    elif mode_filter == "desk":
        base_qs = base_qs.exclude(mode=Payment.Mode.ONLINE)

    today_filter = Q(paid_at__gte=day_start, paid_at__lt=day_end) | Q(
        paid_at__isnull=True, created_at__gte=day_start, created_at__lt=day_end
    )

    today_payments = base_qs.filter(today_filter)
    older_payments = base_qs.exclude(today_filter)
    pending_payments = base_qs.filter(status=Payment.Status.PENDING)

    return render(
        request,
        "payments/payment_list.html",
        {
            "period": period,
            "mode_filter": mode_filter,
            "today_date": today,
            "today_payments": today_payments[:100],
            "older_payments": older_payments[:100],
            "pending_payments": pending_payments[:100],
        },
    )


@require_permission_check(permissions.can_collect_payment)
def desk_collect_view(request, fine_pk):
    fine = get_object_or_404(Fine.objects.select_related("member"), pk=fine_pk)
    form = DeskCollectForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            payment = services.collect_desk_fine_payment(
                fine=fine,
                mode=form.cleaned_data["mode"],
                actor=request.user,
                notes=form.cleaned_data["notes"],
                ip_address=get_client_ip(request),
            )
            messages.success(request, f"Collected ₹{payment.amount}. Receipt: {payment.receipt_no}")
            return redirect("payments:receipt", pk=payment.pk)
        except services.PaymentError as exc:
            form.add_error(None, str(exc))
    return render(request, "payments/desk_collect.html", {"fine": fine, "form": form})


@login_required
def manual_upi_submit_view(request, fine_pk):
    """Fallback when online gateway is unavailable."""
    fine = get_object_or_404(Fine.objects.select_related("member"), pk=fine_pk)
    is_own = getattr(request.user, "member", None) == fine.member
    if not (is_own or permissions.can_collect_payment(request.user)):
        raise PermissionDenied("You cannot submit payment for this fine.")

    form = ManualUPIForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.submit_manual_upi_reference(
                fine=fine,
                reference=form.cleaned_data["reference"],
                actor=request.user,
                ip_address=get_client_ip(request),
            )
            messages.info(request, "UPI reference submitted for Accountant verification.")
            return redirect("members:portal" if is_own and not request.user.is_library_staff else "payments:payment_list")
        except services.PaymentError as exc:
            form.add_error(None, str(exc))
    return render(request, "payments/manual_upi_submit.html", {"fine": fine, "form": form})


@require_POST
@require_permission_check(permissions.can_verify_manual_upi)
def manual_upi_verify_view(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    approve = request.POST.get("decision") != "reject"
    try:
        services.verify_manual_upi_payment(
            payment,
            actor=request.user,
            approve=approve,
            ip_address=get_client_ip(request),
        )
        messages.success(request, f"Manual UPI #{payment.pk} processed.")
    except services.PaymentError as exc:
        messages.error(request, str(exc))
    return redirect("payments:payment_list")


@login_required
def online_pay_start_view(request, fine_pk):
    """Create a Razorpay order and render the Checkout screen."""
    fine = get_object_or_404(Fine.objects.select_related("member"), pk=fine_pk)
    is_own = getattr(request.user, "member", None) == fine.member
    if not (is_own or permissions.can_collect_payment(request.user)):
        raise PermissionDenied("You cannot pay another member's fine.")

    try:
        payment = services.start_online_fine_payment(fine=fine)
    except services.PaymentError as exc:
        messages.error(request, str(exc))
        return redirect("members:portal" if is_own else "fines:fine_list")

    return render(
        request,
        "payments/online_checkout.html",
        {
            "fine": fine,
            "payment": payment,
            "razorpay_key_id": getattr(settings, "RAZORPAY_KEY_ID", ""),
            "amount_paise": int(payment.amount * 100),
            "library_name": core_services.get_setting("library_name", default="Library"),
        },
    )


@require_POST
@login_required
def razorpay_callback_view(request):
    """Verify Razorpay browser callback signature; webhook confirms Paid."""
    order_id = request.POST.get("razorpay_order_id", "")
    payment_id = request.POST.get("razorpay_payment_id", "")
    signature = request.POST.get("razorpay_signature", "")
    try:
        services.record_checkout_callback(
            order_id=order_id,
            payment_id=payment_id,
            signature=signature,
        )
        messages.info(
            request,
            "Payment signature verified! Final confirmation arrives shortly via webhook.",
        )
    except services.PaymentError as exc:
        messages.error(request, str(exc))

    if getattr(request.user, "member", None) and not request.user.is_library_staff:
        return redirect("members:portal")
    return redirect("payments:payment_list")


@csrf_exempt
@require_POST
def razorpay_webhook_view(request):
    """Server-to-server Razorpay webhook endpoint (idempotent)."""
    signature = request.headers.get("X-Razorpay-Signature", "")
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return HttpResponseBadRequest("Invalid JSON")

    event_id = request.headers.get("X-Razorpay-Event-Id") or payload.get("event_id") or ""
    event_type = payload.get("event", "")
    if not event_id:
        return HttpResponseBadRequest("Missing event id")

    try:
        services.process_razorpay_webhook(
            event_id=event_id,
            event_type=event_type,
            raw_body=request.body,
            payload_dict=payload,
            signature=signature,
        )
    except services.PaymentError as exc:
        return HttpResponseBadRequest(str(exc))

    return HttpResponse("OK")


@login_required
def receipt_view(request, pk):
    """Printable receipt — accessible by staff OR the member who paid."""
    payment = get_object_or_404(Payment.objects.select_related("member", "fine", "received_by"), pk=pk)
    is_own = payment.member and getattr(request.user, "member", None) == payment.member
    if not (is_own or permissions.can_collect_payment(request.user)):
        raise PermissionDenied("You cannot view another member's receipt.")

    library_name = core_services.get_setting("library_name", default="Central Library")
    return render(
        request,
        "payments/receipt.html",
        {
            "payment": payment,
            "library_name": library_name,
            "next_reading_room": request.GET.get("next") == "reading_room",
        },
    )
