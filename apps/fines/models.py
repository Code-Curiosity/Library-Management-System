"""Models for the fines app: Fine."""

from django.conf import settings
from django.db import models
from django.db.models import Q


class Fine(models.Model):
    """Money owed by a member (overdue return, lost book, damage, or other)."""

    class Reason(models.TextChoices):
        OVERDUE = "OVERDUE", "Overdue"
        LOST = "LOST", "Lost"
        DAMAGED = "DAMAGED", "Damaged"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PAID = "PAID", "Paid"
        WAIVED = "WAIVED", "Waived"

    member = models.ForeignKey(
        "members.Member",
        on_delete=models.PROTECT,
        related_name="fines",
    )
    loan = models.ForeignKey(
        "circulation.Loan",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="fines",
    )
    damage_record = models.OneToOneField(
        "inventory.DamageRecord",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="fine",
    )
    reason = models.CharField(max_length=10, choices=Reason.choices)
    days_late = models.PositiveIntegerField(null=True, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    description = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="created_fines",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    waived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="waived_fines",
    )
    waived_at = models.DateTimeField(null=True, blank=True)
    waive_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # A loan cannot receive two fines of the same reason (e.g. two OVERDUE fines)
            models.UniqueConstraint(
                fields=["loan", "reason"],
                condition=Q(loan__isnull=False),
                name="unique_fine_per_loan_reason",
            ),
        ]
        permissions = [
            ("view_fines", "Can view member fines"),
            ("waive_fine", "Can waive pending fines"),
        ]

    def __str__(self):
        return f"Fine #{self.pk}: {self.member.member_no} ₹{self.amount} ({self.status})"
