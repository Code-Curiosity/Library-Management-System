"""Models for the circulation app: LoanRule, Loan, LoanRenewal."""

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.catalog.models import ItemType
from apps.inventory.models import BookCopy
from apps.members.models import MemberType


class LoanRule(models.Model):
    """Lending policy for one member_type x item_type combination."""

    class FineCapMode(models.TextChoices):
        BOOK_PRICE = "BOOK_PRICE", "Book replacement price"
        FIXED = "FIXED", "Fixed amount"
        NONE = "NONE", "No cap"

    member_type = models.CharField(max_length=10, choices=MemberType.choices)
    item_type = models.CharField(max_length=10, choices=ItemType.choices)
    can_borrow = models.BooleanField(default=True)
    in_library_only = models.BooleanField(default=False)
    max_books = models.PositiveIntegerField(default=0)
    loan_days = models.PositiveIntegerField(default=0)
    max_renewals = models.PositiveIntegerField(default=0)
    renewal_days = models.PositiveIntegerField(default=0)
    fine_per_day = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    grace_days = models.PositiveIntegerField(default=0)
    fine_cap_mode = models.CharField(
        max_length=10,
        choices=FineCapMode.choices,
        default=FineCapMode.BOOK_PRICE,
    )
    fine_cap_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    same_title_wait_days = models.PositiveIntegerField(default=0)
    max_holds = models.PositiveIntegerField(default=0)
    auto_lost_after_days = models.PositiveIntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["member_type", "item_type"]
        constraints = [
            models.UniqueConstraint(
                fields=["member_type", "item_type"],
                name="unique_loan_rule_per_combo",
            ),
        ]
        permissions = [
            ("manage_loan_rules", "Can edit loan rules"),
        ]

    def __str__(self):
        return f"{self.get_member_type_display()} × {self.get_item_type_display()}"


class Loan(models.Model):
    """One member holding one physical copy, with a rule snapshot taken at issue."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        RETURNED = "RETURNED", "Returned"
        LOST = "LOST", "Lost"

    member = models.ForeignKey(
        "members.Member",
        on_delete=models.PROTECT,
        related_name="loans",
    )
    copy = models.ForeignKey(
        "inventory.BookCopy",
        on_delete=models.PROTECT,
        related_name="loans",
    )
    book = models.ForeignKey(
        "catalog.Book",
        on_delete=models.PROTECT,
        related_name="loans",
    )
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="issued_loans",
    )
    issued_at = models.DateTimeField()
    due_date = models.DateField()
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.OPEN,
    )
    returned_at = models.DateTimeField(null=True, blank=True)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="received_loans",
    )
    renew_count = models.PositiveIntegerField(default=0)

    # Snapshot of LoanRule values at issue time so later edits never alter open loans
    rule_loan_days = models.PositiveIntegerField()
    rule_max_renewals = models.PositiveIntegerField()
    rule_renewal_days = models.PositiveIntegerField()
    rule_fine_per_day = models.DecimalField(max_digits=10, decimal_places=2)
    rule_grace_days = models.PositiveIntegerField()
    rule_fine_cap = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    rule_auto_lost_after_days = models.PositiveIntegerField(null=True, blank=True)

    condition_at_issue = models.CharField(max_length=10, choices=BookCopy.Condition.choices)
    condition_at_return = models.CharField(
        max_length=10,
        choices=BookCopy.Condition.choices,
        blank=True,
    )
    return_notes = models.TextField(blank=True)
    is_back_entry = models.BooleanField(default=False)
    reservation = models.ForeignKey(
        "reservations.Reservation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="fulfilled_loans",
    )

    class Meta:
        ordering = ["-issued_at"]
        constraints = [
            # Guarantee one OPEN loan per physical copy even under concurrent scans
            models.UniqueConstraint(
                fields=["copy"],
                condition=Q(status="OPEN"),
                name="unique_open_loan_per_copy",
            ),
            # Guarantee one copy per title per member
            models.UniqueConstraint(
                fields=["member", "book"],
                condition=Q(status="OPEN"),
                name="unique_open_loan_per_member_book",
            ),
        ]
        indexes = [
            models.Index(fields=["member", "status"]),
            models.Index(fields=["due_date"]),
            models.Index(fields=["member", "book", "returned_at"]),
        ]
        permissions = [
            ("issue_book", "Can issue circulating books"),
            ("return_book", "Can accept returned books"),
            ("renew_book", "Can renew open loans"),
            ("issue_reference_overnight", "Can issue Reference books overnight to Employees"),
        ]

    def __str__(self):
        return f"Loan #{self.pk}: {self.copy.barcode} → {self.member.member_no}"


class LoanRenewal(models.Model):
    """History of each renewal on a Loan."""

    loan = models.ForeignKey(
        Loan,
        on_delete=models.PROTECT,
        related_name="renewals",
    )
    renewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="renewals_processed",
    )
    renewed_at = models.DateTimeField(auto_now_add=True)
    old_due_date = models.DateField()
    new_due_date = models.DateField()

    class Meta:
        ordering = ["-renewed_at"]

    def __str__(self):
        return f"Renewal on Loan #{self.loan_id}: {self.old_due_date} → {self.new_due_date}"
