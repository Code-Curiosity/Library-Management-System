"""Automated tests for book catalog entry, initial copy creation, and Cataloguer permissions."""

from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, Permission
from django.urls import reverse

from apps.accounts.models import StaffProfile, User
from apps.catalog.models import Author, Book, Category, ItemType
from apps.inventory.models import BookCopy


@pytest.mark.django_db
def test_book_create_mints_initial_copies_and_rejects_duplicate_isbn(client):
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    author = Author.objects.create(name="Martin Kleppmann")
    category = Category.objects.create(name="Distributed Systems")
    client.force_login(admin)

    resp = client.post(
        reverse("catalog:book_create"),
        {
            "title": "Designing Data-Intensive Applications",
            "isbn": "9781449373320",
            "authors": [author.pk],
            "category": category.pk,
            "item_type": ItemType.GENERAL,
            "price": "850.00",
            "language": "English",
            "initial_copies": 2,
            "shelf_location": "CS-B2",
        },
    )
    assert resp.status_code == 302
    book = Book.objects.get(isbn="9781449373320")
    copies = list(BookCopy.objects.filter(book=book))
    assert len(copies) == 2
    assert all(c.shelf_location == "CS-B2" for c in copies)

    # Duplicate ISBN displays validation error rather than raising IntegrityError
    dup_resp = client.post(
        reverse("catalog:book_create"),
        {
            "title": "Duplicate DDIA",
            "isbn": "9781449373320",
            "authors": [author.pk],
            "category": category.pk,
            "item_type": ItemType.GENERAL,
            "price": "850.00",
            "language": "English",
            "initial_copies": 1,
        },
    )
    assert dup_resp.status_code == 200
    assert b"already exists" in dup_resp.content


@pytest.mark.django_db
def test_cataloguer_role_sees_add_book_and_cannot_issue_books(client):
    from datetime import date

    cataloguer = User.objects.create_user(email="cat@lib.com", password="Pass12345!")
    StaffProfile.objects.create(
        user=cataloguer,
        employee_code="EMP-901",
        designation="Cataloguer",
        joined_on=date(2026, 1, 1),
    )
    group = Group.objects.create(name="Cataloguer")
    perms = Permission.objects.filter(
        content_type__app_label__in=["catalog", "inventory"],
        codename__in=["manage_catalog", "manage_inventory"],
    )
    group.permissions.set(perms)
    cataloguer.groups.add(group)

    client.force_login(cataloguer)

    home_resp = client.get("/")
    assert home_resp.status_code == 200
    assert b"Add Book" in home_resp.content
    assert b"Copies &amp; Barcodes" in home_resp.content

    create_page = client.get(reverse("catalog:book_create"))
    assert create_page.status_code == 200

    # Cataloguer is blocked from circulation desk and staff management
    assert client.get(reverse("circulation:issue")).status_code == 403
    assert client.get(reverse("accounts:staff_list")).status_code == 403
