"""Business rules for payments: desk receipts, Razorpay verification, webhooks, manual UPI."""

from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.audit import services as audit_services
from apps.fines.models import Fine
from apps.notifications import services as notification_services

from .gateways import RazorpayGateway
from .models import GatewayEvent, Payment


class PaymentError(Exception):
    """Raised when a payment rule fails."""


def generate_receipt_no(today=None):
    """Generate a unique receipt number like RCP-20261129-0001."""
    date_part = (today or timezone.localdate()).strftime("%Y%m%d")
    prefix = f"RCP-{date_part}-"
    count = Payment.objects.filter(receipt_no__startswith=prefix).count() + 1
    candidate = f"{prefix}{count:04d}"
    while Payment.objects.filter(receipt_no=candidate).exists():
        count += 1
        candidate = f"{prefix}{count:04d}"
    return candidate


def _settle_fine_if_paid(fine, paid_at):
    """Mark a Fine as PAID when total SUCCESS payments cover its amount."""
    if fine is None or fine.status != Fine.Status.PENDING:
        return
    paid_sum = (
        Payment.objects.filter(fine=fine, status=Payment.Status.SUCCESS).aggregate(
            total=Sum("amount")
        )["total"]
        or Decimal("0.00")
    )
    if paid_sum >= fine.amount:
        fine.status = Fine.Status.PAID
        fine.paid_at = paid_at
        fine.save(update_fields=["status", "paid_at"])


def _send_payment_receipt_email(payment):
    if not payment.member or not payment.member.email:
        return
    notification_services.send_notification(
        member=payment.member,
        template_code="PAYMENT_RECEIPT",
        to_address=payment.member.email,
        context={
            "member_name": payment.member.full_name,
            "amount": str(payment.amount),
            "purpose": payment.get_purpose_display(),
            "mode": payment.get_mode_display(),
            "receipt_no": payment.receipt_no,
        },
        dedupe_key=f"RECEIPT-{payment.receipt_no}",
    )


@transaction.atomic
def collect_desk_fine_payment(
    *,
    fine,
    mode,
    actor,
    notes="",
    ip_address="",
):
    """Collect a fine at the desk (Cash, Counter UPI, or Card machine) and issue a receipt."""
    fine = Fine.objects.select_for_update().select_related("member").get(pk=fine.pk)
    if fine.status != Fine.Status.PENDING:
        raise PaymentError("This fine is already settled.")
    if mode not in (Payment.Mode.CASH, Payment.Mode.UPI_COUNTER, Payment.Mode.CARD_MACHINE):
        raise PaymentError("Invalid desk payment mode.")

    now = timezone.now()
    payment = Payment.objects.create(
        member=fine.member,
        fine=fine,
        purpose=Payment.Purpose.FINE,
        amount=fine.amount,
        mode=mode,
        status=Payment.Status.SUCCESS,
        receipt_no=generate_receipt_no(now.date()),
        received_by=actor,
        paid_at=now,
        notes=notes.strip(),
    )
    _settle_fine_if_paid(fine, now)

    audit_services.record(
        actor=actor,
        action="PAYMENT_RECEIVED",
        entity_type="Payment",
        entity_id=payment.pk,
        summary=f"Desk payment {payment.receipt_no}: ₹{payment.amount} ({mode}) for Fine #{fine.pk}",
        ip_address=ip_address,
    )
    _send_payment_receipt_email(payment)
    return payment


@transaction.atomic
def submit_manual_upi_reference(*, fine, reference, actor=None, ip_address=""):
    """Fallback when gateway is down: record a pending manual UPI reference for verification."""
    fine = Fine.objects.select_for_update().select_related("member").get(pk=fine.pk)
    if fine.status != Fine.Status.PENDING:
        raise PaymentError("This fine is already settled.")
    clean_ref = (reference or "").strip()
    if not clean_ref:
        raise PaymentError("UPI reference number is required.")

    payment = Payment.objects.create(
        member=fine.member,
        fine=fine,
        purpose=Payment.Purpose.FINE,
        amount=fine.amount,
        mode=Payment.Mode.MANUAL_UPI_REF,
        status=Payment.Status.PENDING,
        reference=clean_ref,
        notes="Awaiting Accountant verification",
    )
    audit_services.record(
        actor=actor,
        action="MANUAL_UPI_SUBMITTED",
        entity_type="Payment",
        entity_id=payment.pk,
        summary=f"Manual UPI ref '{clean_ref}' submitted for Fine #{fine.pk}",
        ip_address=ip_address,
    )
    return payment


@transaction.atomic
def verify_manual_upi_payment(payment, *, actor, approve=True, ip_address=""):
    """Accountant verifies (or rejects) a manual UPI reference payment."""
    payment = Payment.objects.select_for_update(of=("self",)).select_related("fine", "member").get(pk=payment.pk)
    if payment.mode != Payment.Mode.MANUAL_UPI_REF or payment.status != Payment.Status.PENDING:
        raise PaymentError("Only pending manual UPI payments can be verified.")

    now = timezone.now()
    payment.verified_by = actor
    payment.verified_at = now
    if approve:
        payment.status = Payment.Status.SUCCESS
        payment.receipt_no = generate_receipt_no(now.date())
        payment.paid_at = now
        payment.save(update_fields=["status", "receipt_no", "paid_at", "verified_by", "verified_at"])
        _settle_fine_if_paid(payment.fine, now)
        _send_payment_receipt_email(payment)
    else:
        payment.status = Payment.Status.FAILED
        payment.save(update_fields=["status", "verified_by", "verified_at"])

    audit_services.record(
        actor=actor,
        action="MANUAL_UPI_VERIFIED" if approve else "MANUAL_UPI_REJECTED",
        entity_type="Payment",
        entity_id=payment.pk,
        summary=f"Manual UPI #{payment.pk} {'approved' if approve else 'rejected'}",
        ip_address=ip_address,
    )
    return payment


@transaction.atomic
def start_online_fine_payment(*, fine, gateway=None):
    """Create a PENDING online Payment and Razorpay order for a fine."""
    fine = Fine.objects.select_for_update().select_related("member").get(pk=fine.pk)
    if fine.status != Fine.Status.PENDING:
        raise PaymentError("This fine is already settled.")

    gw = gateway or RazorpayGateway()
    order_ref = f"FINE-{fine.pk}-{int(timezone.now().timestamp())}"
    if gw.is_configured():
        order = gw.create_order(amount_rupees=fine.amount, receipt_no=order_ref)
        order_id = order["id"]
    else:
        # Allows test-mode / offline unit flows when keys aren't configured
        order_id = f"order_test_{fine.pk}_{int(timezone.now().timestamp())}"

    payment = Payment.objects.create(
        member=fine.member,
        fine=fine,
        purpose=Payment.Purpose.FINE,
        amount=fine.amount,
        mode=Payment.Mode.ONLINE,
        status=Payment.Status.PENDING,
        gateway="razorpay",
        gateway_order_id=order_id,
    )
    return payment


@transaction.atomic
def record_checkout_callback(
    *,
    order_id,
    payment_id,
    signature,
    gateway=None,
):
    """Verify Razorpay browser callback signature; wait for webhook before marking Paid."""
    gw = gateway or RazorpayGateway()
    payment = Payment.objects.select_for_update().filter(gateway_order_id=order_id).first()
    if payment is None:
        raise PaymentError("Unknown payment order.")

    if not gw.verify_payment_signature(
        order_id=order_id, payment_id=payment_id, signature=signature
    ):
        payment.status = Payment.Status.FAILED
        payment.notes = "Invalid payment signature on checkout callback"
        payment.save(update_fields=["status", "notes"])
        raise PaymentError("Payment signature verification failed.")

    # Store verified signature; final SUCCESS happens in webhook confirmation.
    if not payment.gateway_payment_id:
        payment.gateway_payment_id = payment_id
    payment.gateway_signature = signature
    payment.notes = "Checkout signature verified; awaiting webhook confirmation"
    payment.save(update_fields=["gateway_payment_id", "gateway_signature", "notes"])
    return payment


@transaction.atomic
def process_razorpay_webhook(*, event_id, event_type, raw_body, payload_dict, signature, gateway=None):
    """
    Verify webhook signature and idempotently settle a payment.

    Guarantees:
    - Duplicate event_id -> ignored, no double credit
    - Duplicate gateway_payment_id -> ignored, no double credit
    - Amount mismatch -> failed and rejected
    """
    gw = gateway or RazorpayGateway()
    existing_event = GatewayEvent.objects.filter(event_id=event_id).first()
    if existing_event is not None:
        return existing_event

    sig_valid = gw.verify_webhook_signature(raw_body=raw_body, signature=signature)
    event = GatewayEvent.objects.create(
        event_id=event_id,
        event_type=event_type,
        payload=payload_dict,
        signature_valid=sig_valid,
        status=GatewayEvent.Status.RECEIVED,
    )
    if not sig_valid:
        event.status = GatewayEvent.Status.FAILED
        event.error_message = "Invalid webhook signature"
        event.processed_at = timezone.now()
        event.save(update_fields=["status", "error_message", "processed_at"])
        raise PaymentError("Invalid webhook signature.")

    if event_type != "payment.captured":
        event.status = GatewayEvent.Status.IGNORED
        event.processed_at = timezone.now()
        event.save(update_fields=["status", "processed_at"])
        return event

    entity = payload_dict.get("payload", {}).get("payment", {}).get("entity", {})
    order_id = entity.get("order_id", "")
    rzp_payment_id = entity.get("id", "")
    amount_paise = entity.get("amount", 0)

    payment = Payment.objects.select_for_update(of=("self",)).select_related("fine", "member").filter(
        gateway_order_id=order_id
    ).first()
    if payment is None:
        event.status = GatewayEvent.Status.FAILED
        event.error_message = f"No payment found for order {order_id}"
        event.processed_at = timezone.now()
        event.save(update_fields=["status", "error_message", "processed_at"])
        raise PaymentError(event.error_message)

    # Prevent double credit if already settled
    if payment.status == Payment.Status.SUCCESS:
        event.status = GatewayEvent.Status.IGNORED
        event.processed_at = timezone.now()
        event.save(update_fields=["status", "processed_at"])
        return event

    expected_paise = int(payment.amount * 100)
    if int(amount_paise) != expected_paise:
        payment.status = Payment.Status.FAILED
        payment.notes = f"Amount mismatch: expected {expected_paise}p, got {amount_paise}p"
        payment.save(update_fields=["status", "notes"])
        event.status = GatewayEvent.Status.FAILED
        event.error_message = payment.notes
        event.processed_at = timezone.now()
        event.save(update_fields=["status", "error_message", "processed_at"])
        raise PaymentError(payment.notes)

    now = timezone.now()
    payment.gateway_payment_id = rzp_payment_id
    payment.status = Payment.Status.SUCCESS
    payment.receipt_no = generate_receipt_no(now.date())
    payment.paid_at = now
    payment.save(
        update_fields=["gateway_payment_id", "status", "receipt_no", "paid_at"]
    )
    _settle_fine_if_paid(payment.fine, now)

    event.status = GatewayEvent.Status.PROCESSED
    event.processed_at = now
    event.save(update_fields=["status", "processed_at"])

    audit_services.record(
        actor=None,
        action="ONLINE_PAYMENT_CAPTURED",
        entity_type="Payment",
        entity_id=payment.pk,
        summary=f"Razorpay captured ₹{payment.amount} ({payment.receipt_no})",
        details={"order_id": order_id, "payment_id": rzp_payment_id},
    )
    _send_payment_receipt_email(payment)
    return event
