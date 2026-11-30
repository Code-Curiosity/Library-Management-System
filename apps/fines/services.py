"""Business rules for fines: calculation formula, accruing preview, waiver."""

from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.audit import services as audit_services

from .models import Fine


class FineError(Exception):
    """Raised when a fine rule fails."""


def calculate_overdue_fine(
    *,
    due_date,
    return_date,
    grace_days,
    fine_per_day,
    fine_cap,
):
    """
    Compute (days_late, fine_amount) from loan snapshot values.

    Formula: max(0, days_late - grace_days) * fine_per_day, capped at fine_cap.
    """
    days_late = max(0, (return_date - due_date).days)
    billable_days = max(0, days_late - grace_days)
    amount = Decimal(billable_days) * Decimal(fine_per_day)
    if fine_cap is not None and amount > fine_cap:
        amount = Decimal(fine_cap)
    return days_late, amount.quantize(Decimal("0.01"))


def get_accruing_fine_for_loan(loan, as_of_date=None):
    """Return the live accruing fine for an OPEN overdue loan (computed, never stored)."""
    if loan.status != loan.Status.OPEN:
        return Decimal("0.00")
    as_of = as_of_date or timezone.localdate()
    _, amount = calculate_overdue_fine(
        due_date=loan.due_date,
        return_date=as_of,
        grace_days=loan.rule_grace_days,
        fine_per_day=loan.rule_fine_per_day,
        fine_cap=loan.rule_fine_cap,
    )
    return amount


def get_member_unpaid_total(member):
    """Return total Pending fines owed by a member."""
    result = Fine.objects.filter(member=member, status=Fine.Status.PENDING).aggregate(
        total=Sum("amount")
    )
    return result["total"] or Decimal("0.00")


@transaction.atomic
def waive_fine(fine, *, actor, reason, ip_address=""):
    """Waive a pending fine with a mandatory reason and audit log entry."""
    if fine.status != Fine.Status.PENDING:
        raise FineError("Only pending fines can be waived.")
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise FineError("A waiver reason is mandatory.")

    fine.status = Fine.Status.WAIVED
    fine.waived_by = actor
    fine.waived_at = timezone.now()
    fine.waive_reason = clean_reason
    fine.save(update_fields=["status", "waived_by", "waived_at", "waive_reason"])

    audit_services.record(
        actor=actor,
        action="FINE_WAIVED",
        entity_type="Fine",
        entity_id=fine.pk,
        summary=f"Waived fine #{fine.pk} (₹{fine.amount}) for {fine.member.member_no}",
        details={"amount": str(fine.amount), "reason": clean_reason},
        ip_address=ip_address,
    )
    return fine
