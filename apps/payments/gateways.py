"""Payment gateway interface: CashGateway and RazorpayGateway."""

import hashlib
import hmac

from django.conf import settings


class PaymentGateway:
    """Small interface so swapping gateways is a single new file."""

    name = "base"

    def create_order(self, *, amount_rupees, receipt_no):
        raise NotImplementedError


class CashGateway(PaymentGateway):
    name = "cash"


class RazorpayGateway(PaymentGateway):
    name = "razorpay"

    def __init__(self):
        self.key_id = getattr(settings, "RAZORPAY_KEY_ID", "")
        self.key_secret = getattr(settings, "RAZORPAY_KEY_SECRET", "")
        self.webhook_secret = getattr(settings, "RAZORPAY_WEBHOOK_SECRET", "")

    def is_configured(self):
        return bool(self.key_id and self.key_secret)

    def create_order(self, *, amount_rupees, receipt_no):
        """Create a Razorpay order (converts INR rupees to paise at the boundary)."""
        import razorpay

        amount_paise = int(amount_rupees * 100)
        client = razorpay.Client(auth=(self.key_id, self.key_secret))
        return client.order.create(
            {
                "amount": amount_paise,
                "currency": "INR",
                "receipt": receipt_no,
                "payment_capture": 1,
            }
        )

    def verify_payment_signature(self, *, order_id, payment_id, signature):
        """Verify HMAC-SHA256 checkout signature using key_secret."""
        if not self.key_secret:
            return False
        payload = f"{order_id}|{payment_id}".encode("utf-8")
        expected = hmac.new(
            self.key_secret.encode("utf-8"), payload, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, signature or "")

    def verify_webhook_signature(self, *, raw_body, signature):
        """Verify HMAC-SHA256 webhook signature using webhook_secret."""
        if not self.webhook_secret:
            return False
        body_bytes = raw_body.encode("utf-8") if isinstance(raw_body, str) else raw_body
        expected = hmac.new(
            self.webhook_secret.encode("utf-8"), body_bytes, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, signature or "")
