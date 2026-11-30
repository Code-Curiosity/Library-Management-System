"""Models for the payments app: Payment and GatewayEvent."""

from django.conf import settings
from django.db import models


class Payment(models.Model):
    """Every money movement (in or out), cash at desk or online via Razorpay."""

    class Purpose(models.TextChoices):
        FINE = "FINE", "Fine"
        DEPOSIT = "DEPOSIT", "Caution / Security Deposit"
        MEMBERSHIP_FEE = "MEMBERSHIP_FEE", "Membership Fee"
        DEPOSIT_REFUND = "DEPOSIT_REFUND", "Deposit Refund"
        READING_FEE = "READING_FEE", "Reading Room Fee"

    class Mode(models.TextChoices):
        CASH = "CASH", "Cash"
        UPI_COUNTER = "UPI_COUNTER", "UPI at Counter"
        CARD_MACHINE = "CARD_MACHINE", "Card Machine"
        ONLINE = "ONLINE", "Online (Razorpay)"
        MANUAL_UPI_REF = "MANUAL_UPI_REF", "Manual UPI Reference"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SUCCESS = "SUCCESS", "Success"
        FAILED = "FAILED", "Failed"
        REFUNDED = "REFUNDED", "Refunded"

    member = models.ForeignKey(
        "members.Member",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payments",
        help_text="Nullable only for walk-in Reading Room fees.",
    )
    fine = models.ForeignKey(
        "fines.Fine",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payments",
    )
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    mode = models.CharField(max_length=20, choices=Mode.choices)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    receipt_no = models.CharField(max_length=30, unique=True, null=True, blank=True)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="received_payments",
    )
    gateway = models.CharField(max_length=20, blank=True)
    gateway_order_id = models.CharField(max_length=60, blank=True)
    gateway_payment_id = models.CharField(max_length=60, unique=True, null=True, blank=True)
    gateway_signature = models.CharField(max_length=200, blank=True)
    reference = models.CharField(max_length=60, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="verified_payments",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        permissions = [
            ("collect_payment", "Can collect desk payments and issue receipts"),
            ("verify_manual_upi", "Can verify manual UPI reference payments"),
            ("refund_deposit", "Can refund member caution/security deposits"),
        ]

    def __str__(self):
        return f"Payment #{self.pk}: ₹{self.amount} {self.purpose} ({self.status})"


class GatewayEvent(models.Model):
    """Idempotent log of every Razorpay webhook received."""

    class Status(models.TextChoices):
        RECEIVED = "RECEIVED", "Received"
        PROCESSED = "PROCESSED", "Processed"
        IGNORED = "IGNORED", "Ignored"
        FAILED = "FAILED", "Failed"

    event_id = models.CharField(max_length=80, unique=True)
    event_type = models.CharField(max_length=60)
    payload = models.JSONField(default=dict)
    signature_valid = models.BooleanField(default=False)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.RECEIVED,
    )
    error_message = models.TextField(blank=True)

    class Meta:
        ordering = ["-received_at"]

    def __str__(self):
        return f"{self.event_id} ({self.event_type} — {self.status})"
