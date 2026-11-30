"""Automated tests for payments: desk receipts, Razorpay verification, webhooks, manual UPI."""

import hashlib
import hmac
import json
from decimal import Decimal

import pytest
from django.test import override_settings
from django.urls import reverse

from apps.accounts.models import User
from apps.fines.models import Fine
from apps.members.models import MemberType
from apps.members.services import register_member
from apps.payments import services
from apps.payments.gateways import RazorpayGateway
from apps.payments.models import GatewayEvent, Payment


def _sign_webhook(raw_body, secret):
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


@pytest.mark.django_db
def test_cash_payment_creates_receipt_and_marks_fine_paid():
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    member, _ = register_member(
        member_type=MemberType.STUDENT, full_name="Pay Stu", phone="9000011111", created_by=admin
    )
    fine = Fine.objects.create(member=member, reason=Fine.Reason.OVERDUE, amount=Decimal("20.00"))

    payment = services.collect_desk_fine_payment(fine=fine, mode=Payment.Mode.CASH, actor=admin)
    fine.refresh_from_db()
    assert payment.status == Payment.Status.SUCCESS
    assert payment.receipt_no.startswith("RCP-")
    assert fine.status == Fine.Status.PAID


@pytest.mark.django_db
@override_settings(RAZORPAY_KEY_ID="rzp_test_1", RAZORPAY_KEY_SECRET="sec_123", RAZORPAY_WEBHOOK_SECRET="whsec_123")
def test_razorpay_signature_and_idempotent_webhook(client):
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    member, _ = register_member(
        member_type=MemberType.STUDENT, full_name="Online Stu", phone="9000022222", created_by=admin
    )
    fine = Fine.objects.create(member=member, reason=Fine.Reason.OVERDUE, amount=Decimal("50.00"))

    gw = RazorpayGateway()
    gw.key_id = ""  # force test order id without external HTTP call
    payment = services.start_online_fine_payment(fine=fine, gateway=gw)

    # Tampered checkout signature must fail
    with pytest.raises(services.PaymentError, match="signature verification failed"):
        services.record_checkout_callback(
            order_id=payment.gateway_order_id,
            payment_id="pay_abc",
            signature="bad_sig",
        )

    # Valid checkout callback stores signature, fine remains PENDING until webhook
    valid_sig = hmac.new(
        b"sec_123", f"{payment.gateway_order_id}|pay_abc".encode("utf-8"), hashlib.sha256
    ).hexdigest()
    services.record_checkout_callback(
        order_id=payment.gateway_order_id,
        payment_id="pay_abc",
        signature=valid_sig,
    )
    fine.refresh_from_db()
    assert fine.status == Fine.Status.PENDING

    # Valid webhook marks Paid
    payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_abc",
                    "order_id": payment.gateway_order_id,
                    "amount": 5000,
                }
            }
        },
    }
    raw_body = json.dumps(payload).encode("utf-8")
    wh_sig = _sign_webhook(raw_body, "whsec_123")

    resp1 = client.post(
        reverse("payments:razorpay_webhook"),
        data=raw_body,
        content_type="application/json",
        HTTP_X_RAZORPAY_SIGNATURE=wh_sig,
        HTTP_X_RAZORPAY_EVENT_ID="evt_001",
    )
    assert resp1.status_code == 200
    fine.refresh_from_db()
    payment.refresh_from_db()
    assert fine.status == Fine.Status.PAID
    assert payment.status == Payment.Status.SUCCESS

    # Duplicate webhook delivery (different event_id, same order/payment) must NOT double-credit
    resp2 = client.post(
        reverse("payments:razorpay_webhook"),
        data=raw_body,
        content_type="application/json",
        HTTP_X_RAZORPAY_SIGNATURE=wh_sig,
        HTTP_X_RAZORPAY_EVENT_ID="evt_002",
    )
    assert resp2.status_code == 200
    assert GatewayEvent.objects.get(event_id="evt_002").status == GatewayEvent.Status.IGNORED
    assert Payment.objects.filter(fine=fine, status=Payment.Status.SUCCESS).count() == 1


@pytest.mark.django_db
def test_manual_upi_fallback_and_accountant_verification():
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    member, _ = register_member(
        member_type=MemberType.STUDENT, full_name="UPI Stu", phone="9000033333", created_by=admin
    )
    fine = Fine.objects.create(member=member, reason=Fine.Reason.OVERDUE, amount=Decimal("30.00"))

    payment = services.submit_manual_upi_reference(fine=fine, reference="UTR123456789")
    assert payment.status == Payment.Status.PENDING
    fine.refresh_from_db()
    assert fine.status == Fine.Status.PENDING

    services.verify_manual_upi_payment(payment, actor=admin, approve=True)
    fine.refresh_from_db()
    payment.refresh_from_db()
    assert fine.status == Fine.Status.PAID
    assert payment.status == Payment.Status.SUCCESS
    assert payment.receipt_no is not None



@pytest.mark.django_db
def test_payment_list_separates_today_and_previous_days(client):
    from datetime import timedelta
    from django.utils import timezone
    from apps.reports.services import get_dashboard_metrics

    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    member, _ = register_member(
        member_type=MemberType.EMPLOYEE, full_name="Emp", phone="9000044444", created_by=admin
    )
    fine_today = Fine.objects.create(member=member, reason=Fine.Reason.OVERDUE, amount=Decimal("25.00"))
    fine_old = Fine.objects.create(member=member, reason=Fine.Reason.LOST, amount=Decimal("100.00"))

    p_today = services.collect_desk_fine_payment(fine=fine_today, mode=Payment.Mode.CASH, actor=admin)
    p_old = services.collect_desk_fine_payment(fine=fine_old, mode=Payment.Mode.CASH, actor=admin)
    Payment.objects.filter(pk=p_old.pk).update(paid_at=timezone.now() - timedelta(days=1))

    metrics = get_dashboard_metrics()
    assert metrics["cash_today"] == Decimal("25.00")

    client.force_login(admin)
    resp = client.get(reverse("payments:payment_list"))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Today —" in content
    assert "Previous Days (Older Records)" in content
    assert p_today.receipt_no in content
    assert p_old.receipt_no in content
