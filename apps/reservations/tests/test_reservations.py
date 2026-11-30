"""Automated tests for reservations queue, expiry, nightly_jobs, and seed_demo_data."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Author, Book, Category, ItemType
from apps.catalog.services import create_or_update_book
from apps.circulation.services import issue_book, return_book
from apps.core.services import ensure_default_settings
from apps.inventory.models import BookCopy
from apps.inventory.services import add_copies
from apps.members.models import MemberType
from apps.members.services import register_member
from apps.reservations import services
from apps.reservations.models import Reservation


@pytest.mark.django_db
def test_reservation_queue_hold_on_return_and_expiry():
    ensure_default_settings()
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    cat = Category.objects.create(name="Sci")
    auth = Author.objects.create(name="Auth")
    book = create_or_update_book(
        title="Popular Book", authors_list=[auth], category=cat, item_type=ItemType.GENERAL, price=Decimal("300"), actor=admin
    )
    copy = add_copies(book=book, quantity=1, acquired_on=date(2026, 1, 1), actor=admin)[0]

    s1, _ = register_member(member_type=MemberType.STUDENT, full_name="S1", phone="9111111111", email="s1@e.com", created_by=admin)
    s2, _ = register_member(member_type=MemberType.STUDENT, full_name="S2", phone="9222222222", email="s2@e.com", created_by=admin)
    s3, _ = register_member(member_type=MemberType.STUDENT, full_name="S3", phone="9333333333", email="s3@e.com", created_by=admin)

    # Cannot reserve while copy is available
    with pytest.raises(services.ReservationError, match="currently available"):
        services.place_reservation(member=s2, book=book)

    # Issue to s1, then s2 and s3 place holds
    issue_book(member=s1, copy=copy, issued_by=admin)
    h2 = services.place_reservation(member=s2, book=book)
    h3 = services.place_reservation(member=s3, book=book)
    assert services.get_queue_position(h2) == 1
    assert services.get_queue_position(h3) == 2

    # Return sets copy RESERVED and h2 READY
    res = return_book(copy=copy, received_by=admin)
    assert res["held_for_next"] is True
    h2.refresh_from_db()
    copy.refresh_from_db()
    assert h2.status == Reservation.Status.READY
    assert copy.status == BookCopy.Status.RESERVED

    # Expire h2 in the future -> passes hold to h3
    services.expire_ready_holds(as_of_date=timezone.localdate() + timedelta(days=5))
    h2.refresh_from_db()
    h3.refresh_from_db()
    assert h2.status == Reservation.Status.EXPIRED
    assert h3.status == Reservation.Status.READY


@pytest.mark.django_db
def test_seed_demo_data_and_nightly_jobs_commands(client):
    call_command("seed_demo_data")
    assert Book.objects.count() == 15
    assert BookCopy.objects.count() == 40

    # Verify seeded admin@library.com can actually log in with demo1234
    resp = client.post(
        "/accounts/login/",
        {"email": "admin@library.com", "password": "demo1234"},
    )
    assert resp.status_code == 302
    assert resp.url == "/"

    call_command("nightly_jobs")
