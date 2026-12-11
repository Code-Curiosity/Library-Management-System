"""Automated tests for reports dashboard, permissions, and CSV formula-injection safety."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.accounts.models import User
from apps.catalog.models import Author, Category, ItemType
from apps.catalog.services import create_or_update_book
from apps.circulation.services import issue_book
from apps.core.services import ensure_default_settings
from apps.inventory.services import add_copies
from apps.members.models import MemberType
from apps.members.services import register_member


@pytest.mark.django_db
def test_reports_dashboard_csv_exports_and_formula_sanitization(client):
    ensure_default_settings()
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    cat = Category.objects.create(name="Sec")
    auth = Author.objects.create(name="SecAuthor")

    # Book title and member name with spreadsheet formula payloads
    book = create_or_update_book(
        title="=CMD('calc')",
        authors_list=[auth],
        category=cat,
        item_type=ItemType.GENERAL,
        price=Decimal("400"),
        actor=admin,
    )
    copy = add_copies(book=book, quantity=1, acquired_on=date(2026, 1, 1), actor=admin)[0]
    member, _ = register_member(
        member_type=MemberType.STUDENT,
        full_name="+Alice",
        phone="9876543210",
        email="alice@e.com",
        created_by=admin,
        create_portal_account=True,
        send_invite=False,
    )
    member.user.must_change_password = False
    member.user.save()

    # Non-staff member is blocked from reports
    client.force_login(member.user)
    assert client.get(reverse("reports:reports_home")).status_code == 403
    assert client.get(reverse("reports:export_csv", args=["members"])).status_code == 403

    # Overdue loan for overdue CSV test
    issue_book(member=member, copy=copy, issued_by=admin, issue_date=date(2026, 1, 1))

    client.force_login(admin)
    assert client.get(reverse("reports:reports_home")).status_code == 200

    for report_name in ("overdue", "collections", "members", "inventory"):
        resp = client.get(reverse("reports:export_csv", args=[report_name]))
        assert resp.status_code == 200
        body = resp.content.decode("utf-8")
        if report_name in ("overdue", "inventory"):
            assert "'=CMD('calc')" in body
        if report_name in ("overdue", "members"):
            assert "'+Alice" in body

    assert client.get(reverse("reports:export_csv", args=["unknown"])).status_code == 404
