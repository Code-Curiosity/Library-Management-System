"""Business rules for members: policies, registration, renewal, no-dues closure."""

import smtplib
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.accounts import services as account_services
from apps.accounts.models import User
from apps.audit import services as audit_services
from apps.payments.models import Payment

from .models import Member, MemberType, MemberTypePolicy


class MemberError(Exception):
    """Raised when a member lifecycle rule fails."""


DEFAULT_POLICIES = [
    {
        "member_type": MemberType.STUDENT,
        "max_books_total": 4,
        "validity_days": 365,
        "membership_fee": Decimal("0.00"),
        "membership_fee_6m": Decimal("0.00"),
        "deposit_amount": Decimal("500.00"),  # Refundable caution money
    },
    {
        "member_type": MemberType.EMPLOYEE,
        "max_books_total": 6,
        "validity_days": None,
        "membership_fee": Decimal("0.00"),
        "membership_fee_6m": Decimal("0.00"),
        "deposit_amount": Decimal("0.00"),
    },
    {
        "member_type": MemberType.OUTSIDER,
        "max_books_total": 2,
        "validity_days": 365,
        "membership_fee": Decimal("300.00"),     # 12-month plan
        "membership_fee_6m": Decimal("200.00"),  # 6-month plan
        "deposit_amount": Decimal("500.00"),     # Refundable security deposit
    },
]


def ensure_default_policies():
    """Seed default MemberTypePolicy rows if they do not exist."""
    for item in DEFAULT_POLICIES:
        MemberTypePolicy.objects.get_or_create(
            member_type=item["member_type"],
            defaults=item,
        )


def mask_id_number(raw_number):
    """Keep only the last 4 characters of a government ID for privacy."""
    cleaned = "".join(ch for ch in (raw_number or "").strip() if ch.isalnum())
    if not cleaned:
        return ""
    if len(cleaned) <= 4:
        return f"XXXX-{cleaned}"
    return f"XXXX-{cleaned[-4:]}"


def _next_member_no():
    """Generate a sequential member card number like MEM-0001."""
    last = Member.objects.order_by("-id").first()
    next_num = (last.id + 1) if last else 1
    candidate = f"MEM-{next_num:04d}"
    while Member.objects.filter(member_no=candidate).exists():
        next_num += 1
        candidate = f"MEM-{next_num:04d}"
    return candidate


def _next_receipt_no(today):
    """Generate a unique receipt number like RCP-20261129-0001."""
    prefix = f"RCP-{today.strftime('%Y%m%d')}-"
    count = Payment.objects.filter(receipt_no__startswith=prefix).count() + 1
    candidate = f"{prefix}{count:04d}"
    while Payment.objects.filter(receipt_no=candidate).exists():
        count += 1
        candidate = f"{prefix}{count:04d}"
    return candidate


def _record_desk_payment(member, purpose, amount, mode, actor, notes=""):
    """Create a completed desk payment with an auto-numbered receipt."""
    now = timezone.now()
    return Payment.objects.create(
        member=member,
        purpose=purpose,
        amount=amount,
        mode=mode,
        status=Payment.Status.SUCCESS,
        receipt_no=_next_receipt_no(now.date()),
        received_by=actor,
        paid_at=now,
        notes=notes,
    )


@transaction.atomic
def register_member(
    *,
    member_type,
    full_name,
    phone,
    created_by,
    email="",
    external_id="",
    department="",
    id_proof_type="",
    id_proof_number="",
    address="",
    plan_months=12,
    payment_mode=Payment.Mode.CASH,
    create_portal_account=False,
    send_invite=True,
    notes="",
    request=None,
    ip_address="",
):
    """Register a Student, Employee, or Outsider Member and collect any deposit/fee."""
    ensure_default_policies()
    policy = MemberTypePolicy.objects.get(member_type=member_type)
    today = timezone.localdate()

    # Outsider Members must provide government ID proof.
    if member_type == MemberType.OUTSIDER and not (id_proof_type and id_proof_number):
        raise MemberError("Outsider Members must provide ID proof type and number.")

    plan_months = int(plan_months or 12)
    if member_type == MemberType.EMPLOYEE or policy.validity_days is None:
        valid_until = None
    elif member_type == MemberType.OUTSIDER:
        days = 180 if plan_months == 6 else 365
        valid_until = today + timedelta(days=days)
    else:
        valid_until = today + timedelta(days=policy.validity_days)

    member_no = _next_member_no()
    portal_user = None
    temp_password = None
    clean_email = (email or "").strip().lower()
    if clean_email:
        if Member.objects.filter(email__iexact=clean_email).exists():
            raise MemberError(f"A member with email '{clean_email}' already exists.")
        if User.objects.filter(email__iexact=clean_email).exists():
            raise MemberError(f"An account with email '{clean_email}' already exists.")

    if create_portal_account:
        # Members without an email get an internal login identifier and log in via Member Number
        login_email = clean_email or f"{member_no.lower()}@member.local"
        if User.objects.filter(email=login_email).exists():
            raise MemberError(f"A portal account with email '{login_email}' already exists.")
        name_parts = full_name.strip().split(None, 1)
        first_name = name_parts[0]
        last_name = name_parts[1] if len(name_parts) > 1 else ""
        if send_invite and clean_email:
            portal_user = User.objects.create_user(
                email=login_email,
                password=None,
                first_name=first_name,
                last_name=last_name,
                phone=phone,
                must_change_password=True,
            )
            try:
                account_services.send_set_password_email(portal_user, request=request)
            except (smtplib.SMTPException, OSError, RuntimeError) as exc:
                portal_user._email_error = str(exc)
        else:
            from django.utils.crypto import get_random_string

            temp_password = get_random_string(12)
            portal_user = User.objects.create_user(
                email=login_email,
                password=temp_password,
                first_name=first_name,
                last_name=last_name,
                phone=phone,
                must_change_password=True,
            )

    deposit = policy.deposit_amount
    member = Member.objects.create(
        member_no=member_no,
        user=portal_user,
        member_type=member_type,
        full_name=full_name.strip(),
        email=clean_email,
        phone=phone.strip(),
        external_id=external_id.strip(),
        department=department.strip(),
        id_proof_type=id_proof_type.strip(),
        id_proof_number=mask_id_number(id_proof_number),
        address=address.strip(),
        status=Member.Status.ACTIVE,
        valid_from=today,
        valid_until=valid_until,
        deposit_paid=deposit,
        deposit_status=Member.DepositStatus.HELD if deposit > 0 else Member.DepositStatus.NONE,
        notes=notes.strip(),
        created_by=created_by,
    )

    # Record deposit/caution money payment if applicable
    if deposit > 0:
        _record_desk_payment(
            member,
            Payment.Purpose.DEPOSIT,
            deposit,
            payment_mode,
            created_by,
            notes="Refundable caution / security deposit at registration",
        )

    # Record membership fee for Outsider plan (6-month or 12-month)
    fee = policy.membership_fee_6m if plan_months == 6 else policy.membership_fee
    if member_type == MemberType.OUTSIDER and fee > 0:
        _record_desk_payment(
            member,
            Payment.Purpose.MEMBERSHIP_FEE,
            fee,
            payment_mode,
            created_by,
            notes=f"{plan_months}-month Outsider membership fee",
        )

    audit_services.record(
        actor=created_by,
        action="MEMBER_REGISTERED",
        entity_type="Member",
        entity_id=member.pk,
        summary=f"Registered {member.member_no} ({member.full_name}, {member.member_type})",
        details={"member_type": member.member_type, "plan_months": plan_months},
        ip_address=ip_address,
    )
    return member, temp_password


@transaction.atomic
def renew_outsider_membership(member, *, plan_months, payment_mode, actor, ip_address=""):
    """Extend an Outsider Member's validity by 6 or 12 months and record payment."""
    if member.member_type != MemberType.OUTSIDER:
        raise MemberError("Only Outsider Members have paid membership plans.")
    if member.status == Member.Status.CLOSED:
        raise MemberError("Closed memberships cannot be renewed.")

    ensure_default_policies()
    policy = MemberTypePolicy.objects.get(member_type=MemberType.OUTSIDER)
    today = timezone.localdate()
    base_date = member.valid_until if (member.valid_until and member.valid_until >= today) else today
    days = 180 if int(plan_months) == 6 else 365
    old_valid = str(member.valid_until)

    member.valid_until = base_date + timedelta(days=days)
    member.status = Member.Status.ACTIVE
    member.save(update_fields=["valid_until", "status", "updated_at"])

    fee = policy.membership_fee_6m if int(plan_months) == 6 else policy.membership_fee
    if fee > 0:
        _record_desk_payment(
            member,
            Payment.Purpose.MEMBERSHIP_FEE,
            fee,
            payment_mode,
            actor,
            notes=f"{plan_months}-month Outsider renewal",
        )

    audit_services.record(
        actor=actor,
        action="MEMBERSHIP_RENEWED",
        entity_type="Member",
        entity_id=member.pk,
        summary=f"Renewed {member.member_no} for {plan_months} months until {member.valid_until}",
        details={"old_valid_until": old_valid, "new_valid_until": str(member.valid_until)},
        ip_address=ip_address,
    )
    return member


@transaction.atomic
def revalidate_student(member, *, new_valid_until, actor, ip_address=""):
    """Extend a Student's academic-year validity after enrolment verification."""
    if member.member_type != MemberType.STUDENT:
        raise MemberError("Revalidation is for Student members.")
    old_valid = str(member.valid_until)
    member.valid_until = new_valid_until
    member.status = Member.Status.ACTIVE
    member.save(update_fields=["valid_until", "status", "updated_at"])

    audit_services.record(
        actor=actor,
        action="STUDENT_REVALIDATED",
        entity_type="Member",
        entity_id=member.pk,
        summary=f"Revalidated student {member.member_no} until {new_valid_until}",
        details={"old_valid_until": old_valid, "new_valid_until": str(new_valid_until)},
        ip_address=ip_address,
    )
    return member


@transaction.atomic
def toggle_suspend_member(member, *, actor, reason="", ip_address=""):
    """Suspend or unsuspend an active member."""
    if member.status == Member.Status.CLOSED:
        raise MemberError("Closed members cannot be suspended or unsuspended.")
    old_status = member.status
    member.status = (
        Member.Status.ACTIVE
        if member.status == Member.Status.SUSPENDED
        else Member.Status.SUSPENDED
    )
    member.save(update_fields=["status", "updated_at"])

    audit_services.record(
        actor=actor,
        action="MEMBER_STATUS_CHANGED",
        entity_type="Member",
        entity_id=member.pk,
        summary=f"{member.member_no} status {old_status} → {member.status}",
        details={"old": old_status, "new": member.status, "reason": reason},
        ip_address=ip_address,
    )
    return member


@transaction.atomic
def close_member(member, *, actor, refund_mode=Payment.Mode.CASH, ip_address=""):
    """Run no-dues check, adjust/refund deposit, close member, and deactivate portal user."""
    from apps.circulation.models import Loan
    from apps.fines.models import Fine

    if member.status == Member.Status.CLOSED:
        raise MemberError("Member is already closed.")

    open_loans = Loan.objects.filter(member=member, status=Loan.Status.OPEN).count()
    if open_loans > 0:
        raise MemberError(f"Cannot close: member still holds {open_loans} open loan(s).")

    pending_fines = list(Fine.objects.filter(member=member, status=Fine.Status.PENDING).order_by("created_at"))
    total_owed = sum((f.amount for f in pending_fines), Decimal("0.00"))
    held_deposit = member.deposit_paid if member.deposit_status == Member.DepositStatus.HELD else Decimal("0.00")

    if total_owed > held_deposit:
        shortfall = total_owed - held_deposit
        raise MemberError(
            f"Unpaid fines (₹{total_owed}) exceed held deposit (₹{held_deposit}). "
            f"Collect ₹{shortfall} first."
        )

    # Adjust any pending fines from the held deposit
    now = timezone.now()
    if total_owed > 0:
        for fine in pending_fines:
            fine.status = Fine.Status.PAID
            fine.paid_at = now
            fine.save(update_fields=["status", "paid_at"])

    refund_amount = held_deposit - total_owed
    if held_deposit > 0:
        if refund_amount > 0:
            _record_desk_payment(
                member,
                Payment.Purpose.DEPOSIT_REFUND,
                refund_amount,
                refund_mode,
                actor,
                notes=f"Deposit refund (held ₹{held_deposit}, adjusted ₹{total_owed})",
            )
        member.deposit_status = (
            Member.DepositStatus.ADJUSTED if total_owed > 0 else Member.DepositStatus.REFUNDED
        )
        member.deposit_paid = Decimal("0.00")

    member.status = Member.Status.CLOSED
    member.save(update_fields=["status", "deposit_paid", "deposit_status", "updated_at"])

    if member.user is not None:
        member.user.is_active = False
        member.user.save(update_fields=["is_active"])

    audit_services.record(
        actor=actor,
        action="MEMBER_CLOSED",
        entity_type="Member",
        entity_id=member.pk,
        summary=f"Closed {member.member_no}; adjusted ₹{total_owed}, refunded ₹{refund_amount}",
        details={"adjusted": str(total_owed), "refunded": str(refund_amount)},
        ip_address=ip_address,
    )
    return refund_amount



@transaction.atomic
def provision_member_portal_login(
    member,
    *,
    actor,
    use_email_link=False,
    request=None,
    ip_address="",
):
    """
    Create a portal login for an existing Member (even without email)
    or reset an existing member's portal password.

    Returns (temp_password_or_None, set_password_link_or_None).
    """
    if member.status == Member.Status.CLOSED:
        raise MemberError("Cannot create or reset login for a Closed membership.")

    clean_email = (member.email or "").strip().lower()
    login_email = clean_email or f"{member.member_no.lower()}@member.local"

    if member.user is None:
        if User.objects.filter(email=login_email).exists():
            raise MemberError(f"A portal account with email '{login_email}' already exists.")
        name_parts = member.full_name.strip().split(None, 1)
        first_name = name_parts[0]
        last_name = name_parts[1] if len(name_parts) > 1 else ""
        member.user = User.objects.create_user(
            email=login_email,
            password=None,
            first_name=first_name,
            last_name=last_name,
            phone=member.phone,
            must_change_password=True,
        )
        member.save(update_fields=["user", "updated_at"])

    temp_password = None
    set_password_link = None
    if use_email_link and clean_email:
        member.user.must_change_password = True
        member.user.save(update_fields=["must_change_password"])
        try:
            set_password_link = account_services.send_set_password_email(member.user, request=request)
        except (smtplib.SMTPException, OSError, RuntimeError) as exc:
            set_password_link = account_services.build_set_password_link(member.user, request=request)
            member.user._email_error = str(exc)
    else:
        temp_password = account_services.generate_temp_password(member.user)

    audit_services.record(
        actor=actor,
        action="MEMBER_PORTAL_ACCESS",
        entity_type="Member",
        entity_id=member.pk,
        summary=f"Issued portal credentials for {member.member_no}",
        ip_address=ip_address,
    )
    return temp_password, set_password_link


@transaction.atomic
def update_member(
    member,
    *,
    member_type,
    status,
    full_name,
    phone,
    email="",
    external_id="",
    department="",
    id_proof_type="",
    id_proof_number="",
    address="",
    valid_until=None,
    notes="",
    actor=None,
    ip_address="",
):
    """Update member type (e.g. Student -> Outsider), status, address, and contact info."""
    if member.status == Member.Status.CLOSED:
        raise MemberError("Cannot edit a Closed membership.")
    if status not in (Member.Status.ACTIVE, Member.Status.SUSPENDED, Member.Status.EXPIRED):
        raise MemberError("Use Close & Refund Deposit to close a membership.")

    ensure_default_policies()
    clean_email = (email or "").strip().lower()
    if clean_email:
        if Member.objects.filter(email__iexact=clean_email).exclude(pk=member.pk).exists():
            raise MemberError(f"Another member already uses email '{clean_email}'.")
        user_qs = User.objects.filter(email__iexact=clean_email)
        if member.user_id:
            user_qs = user_qs.exclude(pk=member.user_id)
        if user_qs.exists():
            raise MemberError(f"Another portal account already uses email '{clean_email}'.")

    new_masked_id = mask_id_number(id_proof_number) if (id_proof_number or "").strip() else member.id_proof_number
    if member_type == MemberType.OUTSIDER and not ((id_proof_type or "").strip() and new_masked_id):
        raise MemberError("Outsider Members must have an ID proof type and number.")

    old_type = member.member_type
    old_status = member.status
    policy = MemberTypePolicy.objects.get(member_type=member_type)
    if member_type == MemberType.EMPLOYEE or policy.validity_days is None:
        resolved_valid_until = None
    elif valid_until is not None:
        resolved_valid_until = valid_until
    elif member.valid_until is None:
        resolved_valid_until = timezone.localdate() + timedelta(days=policy.validity_days)
    else:
        resolved_valid_until = member.valid_until

    member.member_type = member_type
    member.status = status
    member.full_name = full_name.strip()
    member.phone = phone.strip()
    member.email = clean_email
    member.external_id = (external_id or "").strip()
    member.department = (department or "").strip()
    member.id_proof_type = (id_proof_type or "").strip()
    member.id_proof_number = new_masked_id
    member.address = (address or "").strip()
    member.valid_until = resolved_valid_until
    member.notes = (notes or "").strip()
    member.save()

    if member.user is not None:
        name_parts = member.full_name.split(None, 1)
        member.user.first_name = name_parts[0]
        member.user.last_name = name_parts[1] if len(name_parts) > 1 else ""
        member.user.phone = member.phone
        update_fields = ["first_name", "last_name", "phone"]
        if clean_email and member.user.email != clean_email:
            member.user.email = clean_email
            update_fields.append("email")
        member.user.save(update_fields=update_fields)

    audit_services.record(
        actor=actor,
        action="MEMBER_UPDATED",
        entity_type="Member",
        entity_id=member.pk,
        summary=(
            f"Updated {member.member_no}: type {old_type}->{member_type}, "
            f"status {old_status}->{status}"
        ),
        ip_address=ip_address,
    )
    return member
