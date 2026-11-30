"""Business rules for circulation: LoanRule defaults, issue, return, renew, lost."""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit import services as audit_services
from apps.catalog.models import ItemType
from apps.core import services as core_services
from apps.fines import services as fine_services
from apps.fines.models import Fine
from apps.inventory.models import BookCopy, DamageRecord
from apps.members.models import Member, MemberType, MemberTypePolicy
from apps.members import services as member_services
from apps.reservations import services as reservation_services
from apps.reservations.models import Reservation

from . import permissions
from .models import Loan, LoanRenewal, LoanRule


class IssueBlocked(Exception):
    """Raised with a human-readable reason when a loan cannot be issued."""


class CirculationError(Exception):
    """Raised when return, renewal, or lost marking violates a rule."""


DEFAULT_LOAN_RULES = [
    # Student
    dict(member_type=MemberType.STUDENT, item_type=ItemType.GENERAL, can_borrow=True, in_library_only=False, max_books=3, loan_days=14, max_renewals=2, renewal_days=7, fine_per_day=Decimal("2.00"), grace_days=1, same_title_wait_days=2, max_holds=2, auto_lost_after_days=60),
    dict(member_type=MemberType.STUDENT, item_type=ItemType.TEXTBOOK, can_borrow=True, in_library_only=False, max_books=2, loan_days=7, max_renewals=1, renewal_days=4, fine_per_day=Decimal("5.00"), grace_days=0, same_title_wait_days=3, max_holds=2, auto_lost_after_days=30),
    dict(member_type=MemberType.STUDENT, item_type=ItemType.REFERENCE, can_borrow=False, in_library_only=True, max_books=0, loan_days=0, max_renewals=0, renewal_days=0, fine_per_day=Decimal("0.00"), grace_days=0, same_title_wait_days=0, max_holds=0, auto_lost_after_days=None),
    # Employee
    dict(member_type=MemberType.EMPLOYEE, item_type=ItemType.GENERAL, can_borrow=True, in_library_only=False, max_books=5, loan_days=21, max_renewals=2, renewal_days=10, fine_per_day=Decimal("3.00"), grace_days=1, same_title_wait_days=1, max_holds=3, auto_lost_after_days=60),
    dict(member_type=MemberType.EMPLOYEE, item_type=ItemType.TEXTBOOK, can_borrow=True, in_library_only=False, max_books=3, loan_days=10, max_renewals=1, renewal_days=5, fine_per_day=Decimal("5.00"), grace_days=0, same_title_wait_days=2, max_holds=3, auto_lost_after_days=30),
    dict(member_type=MemberType.EMPLOYEE, item_type=ItemType.REFERENCE, can_borrow=True, in_library_only=False, max_books=1, loan_days=1, max_renewals=0, renewal_days=0, fine_per_day=Decimal("10.00"), grace_days=0, same_title_wait_days=0, max_holds=0, auto_lost_after_days=7),
    # Outsider
    dict(member_type=MemberType.OUTSIDER, item_type=ItemType.GENERAL, can_borrow=True, in_library_only=False, max_books=2, loan_days=7, max_renewals=1, renewal_days=5, fine_per_day=Decimal("5.00"), grace_days=0, same_title_wait_days=7, max_holds=1, auto_lost_after_days=30),
    dict(member_type=MemberType.OUTSIDER, item_type=ItemType.TEXTBOOK, can_borrow=False, in_library_only=True, max_books=0, loan_days=0, max_renewals=0, renewal_days=0, fine_per_day=Decimal("0.00"), grace_days=0, same_title_wait_days=0, max_holds=0, auto_lost_after_days=None),
    dict(member_type=MemberType.OUTSIDER, item_type=ItemType.REFERENCE, can_borrow=False, in_library_only=True, max_books=0, loan_days=0, max_renewals=0, renewal_days=0, fine_per_day=Decimal("0.00"), grace_days=0, same_title_wait_days=0, max_holds=0, auto_lost_after_days=None),
]


def ensure_default_loan_rules():
    """Seed the 9 default LoanRule rows if missing."""
    for item in DEFAULT_LOAN_RULES:
        LoanRule.objects.get_or_create(
            member_type=item["member_type"],
            item_type=item["item_type"],
            defaults=item,
        )


def _compute_fine_cap(rule, copy):
    if rule.fine_cap_mode == LoanRule.FineCapMode.BOOK_PRICE:
        return copy.effective_price
    if rule.fine_cap_mode == LoanRule.FineCapMode.FIXED:
        return rule.fine_cap_amount
    return None


def _check_member_borrowing_eligibility(member, today):
    """Validate member status, overdue books, and unpaid fines."""
    if member.status != Member.Status.ACTIVE:
        raise IssueBlocked(f"Member {member.member_no} is {member.get_status_display()}, not Active.")
    if member.valid_until and member.valid_until < today:
        raise IssueBlocked(f"Membership expired on {member.valid_until}.")

    overdue_count = Loan.objects.filter(
        member=member, status=Loan.Status.OPEN, due_date__lt=today
    ).count()
    if overdue_count > 0:
        raise IssueBlocked(
            f"Member has {overdue_count} overdue book(s). Return overdue items first."
        )

    block_amount = core_services.get_setting("fine_block_amount", default=Decimal("100"))
    unpaid = fine_services.get_member_unpaid_total(member)
    if unpaid >= block_amount:
        raise IssueBlocked(
            f"Unpaid fines (₹{unpaid}) meet or exceed the blocking limit (₹{block_amount})."
        )


@transaction.atomic
def issue_book(
    *,
    member,
    copy,
    issued_by,
    issue_date=None,
    is_back_entry=False,
    ip_address="",
):
    """Issue one physical copy to a member with row lock and full rule snapshot."""
    ensure_default_loan_rules()
    member_services.ensure_default_policies()

    today = issue_date or timezone.localdate()
    issued_at = (
        timezone.make_aware(datetime.combine(today, time(12, 0)))
        if issue_date
        else timezone.now()
    )

    # Lock the physical copy row so two concurrent clerks cannot both issue it.
    copy = BookCopy.objects.select_for_update().select_related("book").get(pk=copy.pk)
    _check_member_borrowing_eligibility(member, today)

    # Check overall member cap
    policy = MemberTypePolicy.objects.get(member_type=member.member_type)
    open_loans = Loan.objects.filter(member=member, status=Loan.Status.OPEN)
    if open_loans.count() >= policy.max_books_total:
        raise IssueBlocked(f"Overall limit of {policy.max_books_total} books reached.")

    # Check LoanRule for member_type x item_type
    rule = LoanRule.objects.filter(
        member_type=member.member_type,
        item_type=copy.book.item_type,
        is_active=True,
    ).first()
    if not rule or not rule.can_borrow or rule.in_library_only:
        raise IssueBlocked(
            f"{member.get_member_type_display()}s cannot borrow {copy.book.get_item_type_display()} books."
        )

    if copy.book.item_type == ItemType.REFERENCE and not permissions.can_issue_reference_overnight(issued_by):
        raise IssueBlocked("Only a Librarian can issue Reference books overnight.")

    # Per-item-type cap
    same_type_count = open_loans.filter(book__item_type=copy.book.item_type).count()
    if same_type_count >= rule.max_books:
        raise IssueBlocked(
            f"Limit of {rule.max_books} {copy.book.get_item_type_display()} book(s) reached."
        )

    # One copy per title per member
    if open_loans.filter(book=copy.book).exists():
        raise IssueBlocked("Member already holds a copy of this title.")

    # Same-title cooling-off wait period
    if rule.same_title_wait_days > 0:
        last_returned = (
            Loan.objects.filter(member=member, book=copy.book, status=Loan.Status.RETURNED)
            .order_by("-returned_at")
            .first()
        )
        if last_returned and last_returned.returned_at:
            eligible_on = timezone.localdate(last_returned.returned_at) + timedelta(
                days=rule.same_title_wait_days
            )
            if today < eligible_on:
                raise IssueBlocked(
                    f"Same-title wait period active; eligible to re-borrow on {eligible_on}."
                )

    # Copy condition & availability
    if copy.condition in (BookCopy.Condition.DAMAGED, BookCopy.Condition.UNUSABLE):
        raise IssueBlocked(f"Copy {copy.barcode} is marked {copy.get_condition_display()} and cannot be issued.")

    from apps.reading_room.models import ReadingSessionCopy

    if ReadingSessionCopy.objects.filter(copy=copy, returned_at__isnull=True).exists():
        raise IssueBlocked(f"Copy {copy.barcode} is currently being used in the Reading Room.")

    fulfilled_reservation = None
    if copy.status == BookCopy.Status.RESERVED:
        fulfilled_reservation = Reservation.objects.filter(
            copy=copy,
            member=member,
            status=Reservation.Status.READY,
        ).first()
        if fulfilled_reservation is None:
            raise IssueBlocked(f"Copy {copy.barcode} is reserved for another member.")
    elif copy.status != BookCopy.Status.AVAILABLE:
        raise IssueBlocked(f"Copy {copy.barcode} is currently {copy.get_status_display()}.")

    due_date = today + timedelta(days=rule.loan_days)
    fine_cap = _compute_fine_cap(rule, copy)

    try:
        loan = Loan.objects.create(
            member=member,
            copy=copy,
            book=copy.book,
            issued_by=issued_by,
            issued_at=issued_at,
            due_date=due_date,
            status=Loan.Status.OPEN,
            rule_loan_days=rule.loan_days,
            rule_max_renewals=rule.max_renewals,
            rule_renewal_days=rule.renewal_days,
            rule_fine_per_day=rule.fine_per_day,
            rule_grace_days=rule.grace_days,
            rule_fine_cap=fine_cap,
            rule_auto_lost_after_days=rule.auto_lost_after_days,
            condition_at_issue=copy.condition,
            is_back_entry=is_back_entry,
            reservation=fulfilled_reservation,
        )
    except IntegrityError as exc:
        raise IssueBlocked("This copy or title already has an open loan.") from exc

    copy.status = BookCopy.Status.ISSUED
    copy.save(update_fields=["status", "updated_at"])

    if fulfilled_reservation is not None:
        fulfilled_reservation.status = Reservation.Status.FULFILLED
        fulfilled_reservation.save(update_fields=["status"])

    audit_services.record(
        actor=issued_by,
        action="LOAN_ISSUED",
        entity_type="Loan",
        entity_id=loan.pk,
        summary=f"Issued {copy.barcode} to {member.member_no}, due {due_date}",
        details={"member": member.member_no, "barcode": copy.barcode, "due_date": str(due_date)},
        ip_address=ip_address,
    )
    return loan


@transaction.atomic
def return_book(
    *,
    copy,
    received_by,
    is_worse=False,
    new_condition=None,
    damage_severity=DamageRecord.Severity.MINOR,
    damage_description="",
    damage_charge=Decimal("0.00"),
    return_notes="",
    return_date=None,
    ip_address="",
):
    """Return an open loan, compute late fine, log damage if worse, and handle holds."""
    copy = BookCopy.objects.select_for_update().select_related("book").get(pk=copy.pk)
    loan = Loan.objects.select_for_update().filter(
        copy=copy, status=Loan.Status.OPEN
    ).select_related("member").first()

    if loan is None:
        raise CirculationError(f"Copy {copy.barcode} does not have an open loan.")

    actual_return_date = return_date or timezone.localdate()
    returned_at = (
        timezone.make_aware(datetime.combine(actual_return_date, time(12, 0)))
        if return_date
        else timezone.now()
    )

    condition_after = new_condition if is_worse and new_condition else copy.condition

    loan.status = Loan.Status.RETURNED
    loan.returned_at = returned_at
    loan.received_by = received_by
    loan.condition_at_return = condition_after
    loan.return_notes = return_notes.strip()
    loan.save(
        update_fields=[
            "status",
            "returned_at",
            "received_by",
            "condition_at_return",
            "return_notes",
        ]
    )

    # Calculate overdue fine from the loan's snapshot
    days_late, overdue_amount = fine_services.calculate_overdue_fine(
        due_date=loan.due_date,
        return_date=actual_return_date,
        grace_days=loan.rule_grace_days,
        fine_per_day=loan.rule_fine_per_day,
        fine_cap=loan.rule_fine_cap,
    )
    overdue_fine = None
    if overdue_amount > 0:
        overdue_fine = Fine.objects.create(
            member=loan.member,
            loan=loan,
            reason=Fine.Reason.OVERDUE,
            days_late=days_late,
            amount=overdue_amount,
            description=f"{days_late} day(s) late for {copy.barcode}",
            created_by=received_by,
        )

    # Record damage only if the copy came back worse than it left
    damage_fine = None
    if is_worse:
        if not damage_description.strip():
            raise CirculationError("Damage description is required when condition is worse.")
        damage_record = DamageRecord.objects.create(
            copy=copy,
            loan=loan,
            reported_by=received_by,
            severity=damage_severity,
            condition_before=loan.condition_at_issue,
            condition_after=condition_after,
            description=damage_description.strip(),
            charge_amount=damage_charge,
        )
        copy.condition = condition_after
        copy.condition_notes = damage_description.strip()
        if damage_charge > 0:
            damage_fine = Fine.objects.create(
                member=loan.member,
                loan=loan,
                damage_record=damage_record,
                reason=Fine.Reason.DAMAGED,
                amount=damage_charge,
                description=f"Damage on {copy.barcode}: {damage_description.strip()[:180]}",
                created_by=received_by,
            )

    # Decide next copy status
    held_for_next = False
    if condition_after == BookCopy.Condition.UNUSABLE:
        copy.status = BookCopy.Status.WITHDRAWN
    elif condition_after == BookCopy.Condition.DAMAGED:
        copy.status = BookCopy.Status.IN_REPAIR
    else:
        held_for_next = reservation_services.assign_next_hold_on_return(copy)
        if not held_for_next:
            copy.status = BookCopy.Status.AVAILABLE

    copy.save(update_fields=["status", "condition", "condition_notes", "updated_at"])

    audit_services.record(
        actor=received_by,
        action="LOAN_RETURNED",
        entity_type="Loan",
        entity_id=loan.pk,
        summary=f"Returned {copy.barcode} from {loan.member.member_no}; fine ₹{overdue_amount}",
        details={
            "days_late": days_late,
            "overdue_fine": str(overdue_amount),
            "held_for_next": held_for_next,
            "is_worse": is_worse,
        },
        ip_address=ip_address,
    )
    return {
        "loan": loan,
        "days_late": days_late,
        "overdue_fine": overdue_fine,
        "damage_fine": damage_fine,
        "held_for_next": held_for_next,
    }


@transaction.atomic
def renew_loan(loan, *, acting_user, ip_address=""):
    """Extend an open loan's due date if within renewal rules and no hold exists."""
    loan = Loan.objects.select_for_update().select_related("member", "book", "copy").get(pk=loan.pk)
    today = timezone.localdate()

    if loan.status != Loan.Status.OPEN:
        raise CirculationError("Only open loans can be renewed.")
    if loan.renew_count >= loan.rule_max_renewals or loan.rule_renewal_days <= 0:
        raise CirculationError("Maximum renewals reached for this loan.")
    if loan.due_date < today:
        raise CirculationError("Overdue books cannot be renewed — please return and settle the fine.")

    # Check member blocks (status, other overdue books, unpaid fines)
    try:
        _check_member_borrowing_eligibility(loan.member, today)
    except IssueBlocked as exc:
        raise CirculationError(str(exc)) from exc

    # Block renewal if another member has a hold on this title
    if Reservation.objects.filter(
        book=loan.book,
        status__in=[Reservation.Status.WAITING, Reservation.Status.READY],
    ).exists():
        raise CirculationError("Cannot renew: another member has reserved this title.")

    old_due = loan.due_date
    new_due = old_due + timedelta(days=loan.rule_renewal_days)
    loan.due_date = new_due
    loan.renew_count += 1
    loan.save(update_fields=["due_date", "renew_count"])

    LoanRenewal.objects.create(
        loan=loan,
        renewed_by=acting_user,
        old_due_date=old_due,
        new_due_date=new_due,
    )

    audit_services.record(
        actor=acting_user,
        action="LOAN_RENEWED",
        entity_type="Loan",
        entity_id=loan.pk,
        summary=f"Renewed {loan.copy.barcode}: {old_due} → {new_due}",
        details={"old_due": str(old_due), "new_due": str(new_due)},
        ip_address=ip_address,
    )
    return loan


@transaction.atomic
def mark_loan_lost(loan, *, actor=None, ip_address=""):
    """Mark an open loan and its copy as LOST and charge book price + processing fee."""
    loan = Loan.objects.select_for_update().select_related("copy", "member").get(pk=loan.pk)
    if loan.status != Loan.Status.OPEN:
        raise CirculationError("Only open loans can be marked lost.")

    processing_fee = core_services.get_setting("lost_processing_fee", default=Decimal("50"))
    charge = loan.copy.effective_price + processing_fee

    loan.status = Loan.Status.LOST
    loan.returned_at = timezone.now()
    loan.save(update_fields=["status", "returned_at"])

    loan.copy.status = BookCopy.Status.LOST
    loan.copy.save(update_fields=["status", "updated_at"])

    fine = Fine.objects.create(
        member=loan.member,
        loan=loan,
        reason=Fine.Reason.LOST,
        amount=charge,
        description=f"Lost copy {loan.copy.barcode} (price ₹{loan.copy.effective_price} + fee ₹{processing_fee})",
        created_by=actor,
    )

    audit_services.record(
        actor=actor,
        action="LOAN_MARKED_LOST",
        entity_type="Loan",
        entity_id=loan.pk,
        summary=f"Marked {loan.copy.barcode} LOST; charged ₹{charge}",
        details={"charge": str(charge)},
        ip_address=ip_address,
    )
    return fine
