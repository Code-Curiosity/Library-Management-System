"""Automated tests for circulation, loan rules, snapshot, wait period, fines, damage."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Author, Category, ItemType
from apps.catalog.services import create_or_update_book
from apps.circulation import services
from apps.circulation.models import Loan, LoanRule
from apps.core.services import ensure_default_settings
from apps.fines import services as fine_services
from apps.fines.models import Fine
from apps.inventory.models import BookCopy, DamageRecord
from apps.inventory.services import add_copies
from apps.members.models import Member, MemberType
from apps.members.services import register_member


@pytest.fixture
def library_setup(db):
    ensure_default_settings()
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    clerk = User.objects.create_user(email="clerk@lib.com", password="Pass12345!")

    cat = Category.objects.create(name="Tech")
    author = Author.objects.create(name="Author A")

    general_book = create_or_update_book(
        title="General Book", authors_list=[author], category=cat, item_type=ItemType.GENERAL, price=Decimal("400.00"), actor=admin
    )
    text_book = create_or_update_book(
        title="Text Book", authors_list=[author], category=cat, item_type=ItemType.TEXTBOOK, price=Decimal("500.00"), actor=admin
    )
    ref_book = create_or_update_book(
        title="Ref Book", authors_list=[author], category=cat, item_type=ItemType.REFERENCE, price=Decimal("900.00"), actor=admin
    )

    g_copies = add_copies(book=general_book, quantity=2, acquired_on=date(2026, 1, 1), actor=admin)
    t_copies = add_copies(book=text_book, quantity=1, acquired_on=date(2026, 1, 1), actor=admin)
    r_copies = add_copies(book=ref_book, quantity=1, acquired_on=date(2026, 1, 1), actor=admin)

    student, _ = register_member(
        member_type=MemberType.STUDENT, full_name="Stu", phone="9000000001", created_by=admin
    )
    employee, _ = register_member(
        member_type=MemberType.EMPLOYEE, full_name="Emp", phone="9000000002", created_by=admin
    )
    outsider, _ = register_member(
        member_type=MemberType.OUTSIDER,
        full_name="Out",
        phone="9000000003",
        id_proof_type="PAN",
        id_proof_number="ABCDE1234F",
        created_by=admin,
    )
    return {
        "admin": admin,
        "clerk": clerk,
        "general_book": general_book,
        "text_book": text_book,
        "ref_book": ref_book,
        "g_copies": g_copies,
        "t_copies": t_copies,
        "r_copies": r_copies,
        "student": student,
        "employee": employee,
        "outsider": outsider,
    }


@pytest.mark.django_db
def test_student_general_due_date_and_28_day_max_renewals(library_setup):
    admin = library_setup["admin"]
    student = library_setup["student"]
    copy = library_setup["g_copies"][0]

    today = timezone.localdate()
    loan = services.issue_book(member=student, copy=copy, issued_by=admin, issue_date=today)
    assert loan.due_date == today + timedelta(days=14)

    loan = services.renew_loan(loan, acting_user=admin)
    assert loan.due_date == today + timedelta(days=21)

    loan = services.renew_loan(loan, acting_user=admin)
    assert loan.due_date == today + timedelta(days=28)

    with pytest.raises(services.CirculationError, match="Maximum renewals"):
        services.renew_loan(loan, acting_user=admin)


@pytest.mark.django_db
def test_rule_snapshot_protects_existing_loan_from_rule_edits(library_setup):
    admin = library_setup["admin"]
    student = library_setup["student"]
    copy = library_setup["g_copies"][0]

    loan = services.issue_book(
        member=student, copy=copy, issued_by=admin, issue_date=date(2026, 12, 1)
    )
    assert loan.rule_fine_per_day == Decimal("2.00")

    # Admin raises Student General fine from ₹2 to ₹20
    rule = LoanRule.objects.get(member_type=MemberType.STUDENT, item_type=ItemType.GENERAL)
    rule.fine_per_day = Decimal("20.00")
    rule.save()

    res = services.return_book(copy=copy, received_by=admin, return_date=date(2026, 12, 20))
    # 5 days late - 1 grace = 4 * ₹2 (old rule snapshot) = ₹8
    assert res["overdue_fine"].amount == Decimal("8.00")


@pytest.mark.django_db
def test_fine_calculation_table_cases():
    # Student General: 5 late, grace 1, ₹2/day -> ₹8
    assert fine_services.calculate_overdue_fine(
        due_date=date(2026, 12, 15),
        return_date=date(2026, 12, 20),
        grace_days=1,
        fine_per_day=Decimal("2"),
        fine_cap=Decimal("400"),
    ) == (5, Decimal("8.00"))
    # Within grace: 1 day late, grace 1 -> ₹0
    assert fine_services.calculate_overdue_fine(
        due_date=date(2026, 12, 15),
        return_date=date(2026, 12, 16),
        grace_days=1,
        fine_per_day=Decimal("3"),
        fine_cap=Decimal("400"),
    ) == (1, Decimal("0.00"))
    # Capped at book price ₹400
    assert fine_services.calculate_overdue_fine(
        due_date=date(2026, 1, 1),
        return_date=date(2026, 10, 28),
        grace_days=1,
        fine_per_day=Decimal("2"),
        fine_cap=Decimal("400"),
    )[1] == Decimal("400.00")


@pytest.mark.django_db
def test_same_title_wait_period_blocks_any_copy_until_wait_ends(library_setup):
    admin = library_setup["admin"]
    student = library_setup["student"]
    copy1, copy2 = library_setup["g_copies"]

    day1 = date(2026, 12, 1)
    services.issue_book(member=student, copy=copy1, issued_by=admin, issue_date=day1)
    services.return_book(copy=copy1, received_by=admin, return_date=date(2026, 12, 5))

    # Student General wait is 2 days; Dec 6 is blocked even for copy2 of the same title
    with pytest.raises(services.IssueBlocked, match="wait period"):
        services.issue_book(member=student, copy=copy2, issued_by=admin, issue_date=date(2026, 12, 6))

    # Dec 7 (2 days after Dec 5) succeeds
    loan2 = services.issue_book(member=student, copy=copy2, issued_by=admin, issue_date=date(2026, 12, 7))
    assert loan2.copy == copy2


@pytest.mark.django_db
def test_access_blocks_and_librarian_reference_overnight(library_setup):
    admin = library_setup["admin"]
    clerk = library_setup["clerk"]
    outsider = library_setup["outsider"]
    student = library_setup["student"]
    employee = library_setup["employee"]

    # Outsider cannot borrow Textbook
    with pytest.raises(services.IssueBlocked, match="cannot borrow"):
        services.issue_book(member=outsider, copy=library_setup["t_copies"][0], issued_by=admin)

    # Student cannot borrow Reference
    with pytest.raises(services.IssueBlocked, match="cannot borrow"):
        services.issue_book(member=student, copy=library_setup["r_copies"][0], issued_by=admin)

    # Clerk without issue_reference_overnight cannot issue Reference to Employee
    with pytest.raises(services.IssueBlocked, match="Only a Librarian"):
        services.issue_book(member=employee, copy=library_setup["r_copies"][0], issued_by=clerk)

    # Admin (or Librarian) can issue Reference overnight to Employee
    loan = services.issue_book(member=employee, copy=library_setup["r_copies"][0], issued_by=admin)
    assert loan.rule_loan_days == 1


@pytest.mark.django_db
def test_double_issue_same_copy_is_blocked(library_setup):
    admin = library_setup["admin"]
    copy = library_setup["g_copies"][0]
    services.issue_book(member=library_setup["student"], copy=copy, issued_by=admin)

    with pytest.raises(services.IssueBlocked, match="Issued"):
        services.issue_book(member=library_setup["employee"], copy=copy, issued_by=admin)


@pytest.mark.django_db
def test_damage_tracking_charges_only_when_worse_and_prevents_double_billing(library_setup):
    admin = library_setup["admin"]
    student = library_setup["student"]
    employee = library_setup["employee"]
    copy = library_setup["g_copies"][0]

    # First borrower damages cover (GOOD -> FAIR)
    services.issue_book(member=student, copy=copy, issued_by=admin)
    res1 = services.return_book(
        copy=copy,
        received_by=admin,
        is_worse=True,
        new_condition=BookCopy.Condition.FAIR,
        damage_severity=DamageRecord.Severity.MINOR,
        damage_description="Cover corner torn",
        damage_charge=Decimal("50.00"),
    )
    assert res1["damage_fine"].amount == Decimal("50.00")
    assert DamageRecord.objects.count() == 1

    # Second borrower returns copy in the SAME (FAIR) condition -> no charge
    services.issue_book(member=employee, copy=copy, issued_by=admin)
    res2 = services.return_book(copy=copy, received_by=admin, is_worse=False)
    assert res2["damage_fine"] is None
    assert Fine.objects.filter(reason=Fine.Reason.DAMAGED).count() == 1


@pytest.mark.django_db
def test_issue_view_accepts_shorthand_and_member_picker(client, library_setup):
    admin = library_setup["admin"]
    student = library_setup["student"]
    employee = library_setup["employee"]
    copy1, copy2 = library_setup["g_copies"]
    client.force_login(admin)

    student_digits = str(int(student.member_no.split("-")[1]))
    copy1_digits = str(int(copy1.barcode.split("-")[1]))

    # Numeric shorthand ("1") and numeric barcode shorthand work cleanly
    resp1 = client.post(
        "/circulation/issue/",
        {"member_no": student_digits, "barcode": copy1_digits},
    )
    assert resp1.status_code == 200
    assert Loan.objects.filter(member=student, copy=copy1, status=Loan.Status.OPEN).exists()

    # Case-insensitive member_no and barcode work cleanly
    resp2 = client.post(
        "/circulation/issue/",
        {"member_no": employee.member_no.lower(), "barcode": copy2.barcode.lower()},
    )
    assert resp2.status_code == 200
    assert Loan.objects.filter(member=employee, copy=copy2, status=Loan.Status.OPEN).exists()

    # Member picker supports numeric shorthand and renders 1-click Use button
    picker_resp = client.get("/members/picker/", {"q": student_digits, "target": "id_member_no"})
    assert picker_resp.status_code == 200
    assert student.member_no.encode() in picker_resp.content
    assert b"Use" in picker_resp.content

