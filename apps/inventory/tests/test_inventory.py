"""Automated tests for inventory barcode search and availability picker."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.accounts.models import User
from apps.catalog.models import Author, Category, ItemType
from apps.catalog.services import create_or_update_book
from apps.circulation.services import issue_book
from apps.inventory import services
from apps.members.models import MemberType
from apps.members.services import register_member


@pytest.mark.django_db
def test_barcode_search_and_picker_distinguishes_available_vs_issued(client):
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    cat = Category.objects.create(name="CS")
    auth = Author.objects.create(name="Cormen")
    book = create_or_update_book(
        title="Algorithms",
        authors_list=[auth],
        category=cat,
        item_type=ItemType.TEXTBOOK,
        price=Decimal("700.00"),
        actor=admin,
    )
    c1, c2 = services.add_copies(book=book, quantity=2, acquired_on=date(2026, 1, 1), actor=admin)
    student, _ = register_member(
        member_type=MemberType.STUDENT, full_name="Stu", phone="9000011111", created_by=admin
    )
    issue_book(member=student, copy=c1, issued_by=admin)

    client.force_login(admin)

    # Full copy list filtered to AVAILABLE only shows c2, not c1
    resp_avail = client.get(reverse("inventory:copy_list"), {"status": "AVAILABLE"})
    assert resp_avail.status_code == 200
    body_avail = resp_avail.content.decode()
    assert c2.barcode in body_avail
    assert c1.barcode not in body_avail

    # Picker filtered to ISSUED shows c1 and who holds it
    resp_issued = client.get(reverse("inventory:copy_picker"), {"status": "ISSUED", "q": "Algo"})
    assert resp_issued.status_code == 200
    body_issued = resp_issued.content.decode()
    assert c1.barcode in body_issued
    assert student.member_no in body_issued
    assert c2.barcode not in body_issued

    # Pre-filling ?barcode=... on Issue page populates the form input
    resp_issue = client.get(f"{reverse('circulation:issue')}?barcode={c2.barcode}")
    assert resp_issue.status_code == 200
    assert c2.barcode in resp_issue.content.decode()



@pytest.mark.django_db
def test_copy_in_reading_room_shows_visitor_and_is_excluded_from_available_issue_picker(client):
    from apps.catalog.services import search_books
    from apps.core.services import ensure_default_settings
    from apps.reading_room import services as rr_services

    ensure_default_settings()
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    cat = Category.objects.create(name="CS")
    auth = Author.objects.create(name="Tanenbaum")
    book = create_or_update_book(
        title="Computer Networks",
        authors_list=[auth],
        category=cat,
        item_type=ItemType.GENERAL,
        price=Decimal("550.00"),
        actor=admin,
    )
    copy = services.add_copies(book=book, quantity=1, acquired_on=date(2026, 1, 1), actor=admin)[0]

    session = rr_services.check_in_reader(
        checked_in_by=admin,
        visitor_name="Walkin Reader",
        visitor_phone="9876500011",
    )
    rr_services.issue_in_library_copy(session, copy=copy, actor=admin)

    # Catalog available_copies count excludes copies currently in Reading Room
    annotated_book = search_books(query="Computer Networks").first()
    assert annotated_book.total_copies == 1
    assert annotated_book.available_copies == 0

    client.force_login(admin)

    # All-copies search shows In Reading Room + visitor name
    resp_all = client.get(reverse("inventory:copy_list"))
    body_all = resp_all.content.decode()
    assert "In Reading Room" in body_all
    assert "Walkin Reader" in body_all

    # Available picker (used on Issue screen) excludes the in-use copy
    resp_avail_picker = client.get(reverse("inventory:copy_picker"), {"status": "AVAILABLE"})
    assert copy.barcode not in resp_avail_picker.content.decode()

    # Book detail page also marks it In Reading Room
    resp_detail = client.get(reverse("catalog:book_detail", args=[book.pk]))
    assert "In Reading Room" in resp_detail.content.decode()
    assert "Walkin Reader" in resp_detail.content.decode()
