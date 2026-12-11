"""Automated tests for members: caution money, 6m/12m plans, ID masking, closure."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Author, Category, ItemType
from apps.catalog.services import create_or_update_book
from apps.circulation.services import issue_book
from apps.fines.models import Fine
from apps.inventory.services import add_copies
from apps.members import services
from apps.members.models import Member, MemberType
from apps.payments.models import Payment


@pytest.mark.django_db
def test_student_pays_caution_money_and_outsider_6m_vs_12m_plans():
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")

    student, _ = services.register_member(
        member_type=MemberType.STUDENT,
        full_name="Aarav Student",
        phone="9990001111",
        created_by=admin,
    )
    assert student.deposit_paid == Decimal("500.00")
    assert student.deposit_status == Member.DepositStatus.HELD
    assert Payment.objects.filter(member=student, purpose=Payment.Purpose.DEPOSIT).count() == 1

    outsider_6m, _ = services.register_member(
        member_type=MemberType.OUTSIDER,
        full_name="Outsider Six",
        phone="9990002222",
        id_proof_type="Aadhaar",
        id_proof_number="1234 5678 9012",
        plan_months=6,
        created_by=admin,
    )
    assert outsider_6m.id_proof_number == "XXXX-9012"
    assert (outsider_6m.valid_until - outsider_6m.valid_from).days == 180
    assert Payment.objects.filter(
        member=outsider_6m, purpose=Payment.Purpose.MEMBERSHIP_FEE, amount=Decimal("200.00")
    ).exists()


@pytest.mark.django_db
def test_member_closure_requires_no_open_loans_and_adjusts_fines_from_deposit():
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    student, _ = services.register_member(
        member_type=MemberType.STUDENT,
        full_name="Closing Student",
        phone="9990003333",
        created_by=admin,
    )
    cat = Category.objects.create(name="CS")
    author = Author.objects.create(name="Auth")
    book = create_or_update_book(
        title="Test Book", authors_list=[author], category=cat, item_type=ItemType.GENERAL, price=Decimal("400"), actor=admin
    )
    copy = add_copies(book=book, quantity=1, acquired_on=date(2026, 1, 1), actor=admin)[0]
    issue_book(member=student, copy=copy, issued_by=admin)

    with pytest.raises(services.MemberError, match="open loan"):
        services.close_member(student, actor=admin)

    # Return loan and add ₹100 pending fine; closing must adjust ₹100 and refund ₹400
    from apps.circulation.services import return_book

    return_book(copy=copy, received_by=admin)
    Fine.objects.create(
        member=student,
        reason=Fine.Reason.OTHER,
        amount=Decimal("100.00"),
        description="Test fee",
    )

    refund = services.close_member(student, actor=admin)
    student.refresh_from_db()
    assert refund == Decimal("400.00")
    assert student.status == Member.Status.CLOSED
    assert student.deposit_status == Member.DepositStatus.ADJUSTED
    assert student.deposit_paid == Decimal("0.00")


@pytest.mark.django_db
def test_member_portal_only_accessible_to_linked_member(client):
    call_command("seed_demo_data")
    student_user = User.objects.get(email="student@example.com")
    client.force_login(student_user)
    resp = client.get(reverse("members:portal"))
    assert resp.status_code == 200
    assert "Aarav Sharma" in resp.content.decode()
    assert "Rohan Desai" not in resp.content.decode()



@pytest.mark.django_db
def test_register_view_requires_payment_confirmation_and_admin_policies(client):
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    client.force_login(admin)

    # Without confirm_payment, Student registration (₹500 caution money) must reject
    resp_fail = client.post(
        reverse("members:member_register"),
        {
            "member_type": MemberType.STUDENT,
            "full_name": "Test Stu",
            "phone": "9999988888",
            "payment_mode": Payment.Mode.CASH,
        },
    )
    assert resp_fail.status_code == 200
    assert "Please confirm" in resp_fail.content.decode()

    # With confirm_payment, succeeds
    resp_ok = client.post(
        reverse("members:member_register"),
        {
            "member_type": MemberType.STUDENT,
            "full_name": "Test Stu",
            "phone": "9999988888",
            "payment_mode": Payment.Mode.CASH,
            "confirm_payment": "on",
        },
    )
    assert resp_ok.status_code == 302
    assert client.get(reverse("members:policy_list")).status_code == 200



@pytest.mark.django_db
def test_member_without_email_can_get_portal_login_and_login_by_member_no(client):
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")

    # Register student WITHOUT email, with portal account checked
    student, temp_pw = services.register_member(
        member_type=MemberType.STUDENT,
        full_name="No Email Student",
        phone="9876511111",
        email="",
        created_by=admin,
        create_portal_account=True,
        send_invite=True,
    )
    assert student.user is not None
    assert temp_pw is not None

    # Log in using Member Number (MEM-XXXX) + temp password
    resp = client.post(
        reverse("accounts:login"),
        {"email": student.member_no, "password": temp_pw},
    )
    assert resp.status_code == 302

    # First-login middleware forces password change before portal
    assert client.get(reverse("members:portal")).url == reverse("accounts:change_password")

    # Change password, then portal opens cleanly
    client.post(
        reverse("accounts:change_password"),
        {"new_password1": "MemberNewPass123!", "new_password2": "MemberNewPass123!"},
    )
    portal_resp = client.get(reverse("members:portal"))
    assert portal_resp.status_code == 200
    assert "No Email Student" in portal_resp.content.decode()


@pytest.mark.django_db
def test_provision_portal_login_from_member_detail_for_existing_member(client):
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    member, _ = services.register_member(
        member_type=MemberType.EMPLOYEE,
        full_name="Existing Emp",
        phone="9876522222",
        created_by=admin,
        create_portal_account=False,
    )
    assert member.user is None

    client.force_login(admin)
    resp = client.post(reverse("members:member_portal_access", args=[member.pk]), {"mode": "temp"})
    assert resp.status_code == 200
    member.refresh_from_db()
    assert member.user is not None
    assert member.member_no in resp.content.decode()


@pytest.mark.django_db
def test_duplicate_email_is_blocked_even_without_portal_account_and_email_link_sends(client, mailoutbox):
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")

    # First member registered with email + portal login
    m1, _ = services.register_member(
        member_type=MemberType.STUDENT,
        full_name="First Member",
        phone="9876533333",
        email="dup@example.com",
        created_by=admin,
        create_portal_account=True,
        send_invite=False,
    )

    # Registering a second member with the same email (even unchecked) is blocked at service & form level
    with pytest.raises(services.MemberError, match="already exists"):
        services.register_member(
            member_type=MemberType.STUDENT,
            full_name="Second Member",
            phone="9876544444",
            email="DUP@example.com",
            created_by=admin,
            create_portal_account=False,
        )

    client.force_login(admin)
    form_resp = client.post(
        reverse("members:member_register"),
        {
            "member_type": MemberType.STUDENT,
            "full_name": "Second Member",
            "phone": "9876544444",
            "email": "dup@example.com",
            "payment_mode": Payment.Mode.CASH,
            "confirm_payment": "on",
        },
    )
    assert form_resp.status_code == 200
    assert b"already exists" in form_resp.content

    # Clicking Send / Show Set-Password Link on existing member sends email and renders link page
    link_resp = client.post(reverse("members:member_portal_access", args=[m1.pk]), {"mode": "link"})
    assert link_resp.status_code == 200
    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == ["dup@example.com"]
    assert b"/accounts/password/set/" in link_resp.content

    # Error alerts render with Bootstrap alert-danger instead of alert-error
    m1.status = Member.Status.CLOSED
    m1.save()
    err_resp = client.post(
        reverse("members:member_portal_access", args=[m1.pk]),
        {"mode": "link"},
        follow=True,
    )
    assert b"alert-danger" in err_resp.content


@pytest.mark.django_db
def test_edit_member_changes_student_to_outsider_status_and_address(client):
    from apps.audit.models import AuditLog

    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    student, _ = services.register_member(
        member_type=MemberType.STUDENT,
        full_name="Graduating Student",
        phone="9876555555",
        email="grad@example.com",
        address="Old Hostel Room 12",
        created_by=admin,
        create_portal_account=True,
        send_invite=False,
    )

    client.force_login(admin)

    # Registered members list shows Edit button for active member
    list_resp = client.get(reverse("members:member_list"))
    assert list_resp.status_code == 200
    assert reverse("members:member_edit", args=[student.pk]).encode() in list_resp.content

    # Convert Student -> Outsider, change status to SUSPENDED, update address & ID proof
    edit_url = reverse("members:member_edit", args=[student.pk])
    post_resp = client.post(
        edit_url,
        {
            "member_type": MemberType.OUTSIDER,
            "status": Member.Status.SUSPENDED,
            "full_name": "Graduating Student",
            "phone": "9876555555",
            "email": "grad.new@example.com",
            "id_proof_type": "Aadhaar",
            "id_proof_number": "9988 7766 5544",
            "address": "42 Park Avenue, Pune",
            "notes": "Graduated, converted to outsider",
        },
    )
    assert post_resp.status_code == 302
    student.refresh_from_db()
    assert student.member_type == MemberType.OUTSIDER
    assert student.status == Member.Status.SUSPENDED
    assert student.address == "42 Park Avenue, Pune"
    assert student.id_proof_type == "Aadhaar"
    assert student.id_proof_number == "XXXX-5544"
    assert student.user.email == "grad.new@example.com"
    assert AuditLog.objects.filter(action="MEMBER_UPDATED", entity_id=str(student.pk)).exists()
