"""Automated tests for fine listing, waiver permissions, and audit trail."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.accounts.models import StaffProfile, User
from apps.audit.models import AuditLog
from apps.catalog.models import Author, Category, ItemType
from apps.catalog.services import create_or_update_book
from apps.circulation.services import issue_book, return_book
from apps.core.services import ensure_default_settings
from apps.fines.models import Fine
from apps.inventory.services import add_copies
from apps.members.models import MemberType
from apps.members.services import register_member


@pytest.mark.django_db
def test_fine_list_and_waive_permissions_and_audit(client):
    ensure_default_settings()
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    clerk = User.objects.create_user(email="clerk@lib.com", password="Pass12345!")
    StaffProfile.objects.create(
        user=clerk, employee_code="EMP-701", designation="Clerk", joined_on=date(2026, 1, 1)
    )

    cat = Category.objects.create(name="CS")
    auth = Author.objects.create(name="Author")
    book = create_or_update_book(
        title="Fine Test Book", authors_list=[auth], category=cat, item_type=ItemType.GENERAL, price=Decimal("400"), actor=admin
    )
    copy = add_copies(book=book, quantity=1, acquired_on=date(2026, 1, 1), actor=admin)[0]
    student, _ = register_member(
        member_type=MemberType.STUDENT, full_name="Fined Student", phone="9000012345", created_by=admin
    )

    issue_book(member=student, copy=copy, issued_by=admin, issue_date=date(2026, 12, 1))
    res = return_book(copy=copy, received_by=admin, return_date=date(2026, 12, 20))
    fine = res["overdue_fine"]
    assert fine.status == Fine.Status.PENDING

    # Clerk without fine perms gets 403 on list and waive
    client.force_login(clerk)
    assert client.get(reverse("fines:fine_list")).status_code == 403
    assert client.post(reverse("fines:fine_waive", args=[fine.pk]), {"reason": "test"}).status_code == 403

    # Admin views pending fines and waives with reason
    client.force_login(admin)
    list_resp = client.get(reverse("fines:fine_list"), {"status": "PENDING"})
    assert list_resp.status_code == 200
    assert b"Fined Student" in list_resp.content

    waive_resp = client.post(
        reverse("fines:fine_waive", args=[fine.pk]),
        {"reason": "Approved medical leave"},
    )
    assert waive_resp.status_code == 302
    fine.refresh_from_db()
    assert fine.status == Fine.Status.WAIVED
    assert fine.waive_reason == "Approved medical leave"
    assert AuditLog.objects.filter(action="FINE_WAIVED", entity_id=str(fine.pk)).exists()
