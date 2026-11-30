"""Models for the members app: MemberTypePolicy and Member."""

from django.conf import settings
from django.db import models


class MemberType(models.TextChoices):
    STUDENT = "STUDENT", "Student"
    EMPLOYEE = "EMPLOYEE", "Employee"
    OUTSIDER = "OUTSIDER", "Outsider Member"


class MemberTypePolicy(models.Model):
    """Membership terms, fees, deposit/caution money, and overall book cap per type."""

    member_type = models.CharField(
        max_length=10,
        choices=MemberType.choices,
        unique=True,
    )
    max_books_total = models.PositiveIntegerField(
        help_text="Overall cap across all item types.",
    )
    validity_days = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Default validity in days (null = no expiry).",
    )
    membership_fee = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        help_text="12-month (or standard) membership fee in INR.",
    )
    membership_fee_6m = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        help_text="6-month plan fee in INR (used for Outsider 6-month plan).",
    )
    deposit_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        help_text="Refundable caution money / security deposit in INR.",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["member_type"]
        verbose_name_plural = "Member type policies"

    def __str__(self):
        return f"{self.get_member_type_display()} Policy"


class Member(models.Model):
    """A registered borrower (Student, Employee, or Outsider Member)."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        SUSPENDED = "SUSPENDED", "Suspended"
        EXPIRED = "EXPIRED", "Expired"
        CLOSED = "CLOSED", "Closed"

    class DepositStatus(models.TextChoices):
        NONE = "NONE", "None"
        HELD = "HELD", "Held"
        REFUNDED = "REFUNDED", "Refunded"
        ADJUSTED = "ADJUSTED", "Adjusted"

    member_no = models.CharField(max_length=20, unique=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="member",
    )
    member_type = models.CharField(max_length=10, choices=MemberType.choices)
    full_name = models.CharField(max_length=200)
    email = models.EmailField(max_length=254, blank=True)
    phone = models.CharField(max_length=20)
    external_id = models.CharField(
        max_length=50,
        blank=True,
        help_text="Roll number / student ID or employee ID at the institution.",
    )
    department = models.CharField(max_length=100, blank=True)
    id_proof_type = models.CharField(max_length=30, blank=True)
    id_proof_number = models.CharField(
        max_length=50,
        blank=True,
        help_text="Stores only the last 4 digits (e.g. XXXX-1234) for privacy.",
    )
    address = models.TextField(blank=True)
    photo = models.ImageField(upload_to="members/photos/", blank=True, null=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    valid_from = models.DateField()
    valid_until = models.DateField(null=True, blank=True)
    deposit_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    deposit_status = models.CharField(
        max_length=10,
        choices=DepositStatus.choices,
        default=DepositStatus.NONE,
    )
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="registered_members",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["phone"]),
            models.Index(fields=["email"]),
            models.Index(fields=["status"]),
        ]
        permissions = [
            ("manage_members", "Can register, edit, renew, and close members"),
            ("view_members", "Can view member profiles"),
        ]

    def __str__(self):
        return f"{self.member_no} — {self.full_name} ({self.get_member_type_display()})"
