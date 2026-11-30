"""Automated tests for reading room: members free, walk-ins paid day pass, ref books."""

from datetime import date
from decimal import Decimal

import pytest

from apps.accounts.models import User
from apps.catalog.models import Author, Category, ItemType
from apps.catalog.services import create_or_update_book
from apps.core.services import ensure_default_settings
from apps.inventory.services import add_copies
from apps.members.models import MemberType
from apps.members.services import register_member
from apps.reading_room import services
from apps.reading_room.models import ReadingSession


@pytest.mark.django_db
def test_walkin_day_pass_and_member_free_checkin():
    ensure_default_settings()
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")

    # Walk-in visitor pays ₹50 day pass and ID is masked
    walkin = services.check_in_reader(
        checked_in_by=admin,
        visitor_name="Walkin Reader",
        visitor_phone="9876543210",
        visitor_id_type="Aadhaar",
        visitor_id_number="111122223333",
        seat_no="A-12",
    )
    assert walkin.pass_type == ReadingSession.PassType.DAY
    assert walkin.fee_amount == Decimal("50")
    assert walkin.visitor_id_number == "XXXX-3333"
    assert walkin.payment is not None

    # Registered member enters free
    student, _ = register_member(
        member_type=MemberType.STUDENT, full_name="Stu", phone="9000000001", created_by=admin
    )
    mem_session = services.check_in_reader(checked_in_by=admin, member=student, seat_no="B-01")
    assert mem_session.pass_type == ReadingSession.PassType.MEMBER_FREE
    assert mem_session.fee_amount == Decimal("0.00")

    # Reference copy must be returned before check-out
    cat = Category.objects.create(name="Ref")
    auth = Author.objects.create(name="Dict")
    ref_book = create_or_update_book(
        title="Dictionary", authors_list=[auth], category=cat, item_type=ItemType.REFERENCE, price=Decimal("800"), actor=admin
    )
    ref_copy = add_copies(book=ref_book, quantity=1, acquired_on=date(2026, 1, 1), actor=admin)[0]
    usage = services.issue_in_library_copy(walkin, copy=ref_copy)

    with pytest.raises(services.ReadingRoomError, match="in-library book"):
        services.check_out_reader(walkin, actor=admin)

    services.return_in_library_copy(usage)
    services.check_out_reader(walkin, actor=admin)
    walkin.refresh_from_db()
    assert walkin.check_out is not None



@pytest.mark.django_db
def test_reading_room_checkin_view_requires_walkin_payment_confirmation(client):
    from django.urls import reverse
    from apps.payments.models import Payment

    ensure_default_settings()
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    client.force_login(admin)

    resp_fail = client.post(
        reverse("reading_room:check_in"),
        {
            "visitor_name": "Guest One",
            "visitor_phone": "9888877777",
            "payment_mode": Payment.Mode.CASH,
        },
    )
    assert resp_fail.status_code == 200
    assert "Please confirm" in resp_fail.content.decode()

    resp_ok = client.post(
        reverse("reading_room:check_in"),
        {
            "visitor_name": "Guest One",
            "visitor_phone": "9888877777",
            "payment_mode": Payment.Mode.CASH,
            "confirm_payment": "on",
        },
    )
    assert resp_ok.status_code == 302
    assert "/payments/" in resp_ok.url



@pytest.mark.django_db
def test_reading_room_max_2_simultaneous_books_and_timestamps(client):
    from django.urls import reverse
    from apps.circulation.services import IssueBlocked, issue_book

    ensure_default_settings()
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    cat = Category.objects.create(name="General")
    auth = Author.objects.create(name="Auth")
    book = create_or_update_book(
        title="Multi Copy",
        authors_list=[auth],
        category=cat,
        item_type=ItemType.GENERAL,
        price=Decimal("300"),
        actor=admin,
    )
    c1, c2, c3 = add_copies(book=book, quantity=3, acquired_on=date(2026, 1, 1), actor=admin)

    # Applies to registered Members (Student/Employee/Outsider) as well as Walk-ins
    student, _ = register_member(
        member_type=MemberType.STUDENT, full_name="Stu", phone="9000000001", created_by=admin
    )
    session = services.check_in_reader(checked_in_by=admin, member=student, seat_no="C-04")

    u1 = services.issue_in_library_copy(session, copy=c1, actor=admin)
    u2 = services.issue_in_library_copy(session, copy=c2, actor=admin)
    assert u1.taken_at is not None
    assert u2.taken_at is not None

    # 3rd simultaneous book must be blocked
    with pytest.raises(services.ReadingRoomError, match="already holds 2"):
        services.issue_in_library_copy(session, copy=c3, actor=admin)

    # Copy currently in reading room cannot be issued out on a Loan
    with pytest.raises(IssueBlocked, match="Reading Room"):
        issue_book(member=student, copy=c1, issued_by=admin)

    # Return 1 book -> sets returned_at and allows taking c3
    services.return_in_library_copy(u1, actor=admin)
    u1.refresh_from_db()
    assert u1.returned_at is not None

    u3 = services.issue_in_library_copy(session, copy=c3, actor=admin)
    assert u3.taken_at is not None

    # Verify timestamps show on Reading Room page
    client.force_login(admin)
    resp = client.get(reverse("reading_room:session_list"))
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "Taken:" in body
    assert "Returned:" in body



@pytest.mark.django_db
def test_checkout_redirects_to_visit_receipt_with_condition_and_dashboard_nocache(client):
    from django.urls import reverse
    from apps.inventory.models import BookCopy

    ensure_default_settings()
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    cat = Category.objects.create(name="Ref")
    auth = Author.objects.create(name="Auth")
    book = create_or_update_book(
        title="Encyclopedia",
        authors_list=[auth],
        category=cat,
        item_type=ItemType.REFERENCE,
        price=Decimal("1200"),
        actor=admin,
    )
    copy = add_copies(book=book, quantity=1, acquired_on=date(2026, 1, 1), actor=admin)[0]

    session = services.check_in_reader(
        checked_in_by=admin,
        visitor_name="Visitor Receipt",
        visitor_phone="9876500099",
        visitor_id_type="PAN",
        visitor_id_number="ABCDE1234F",
    )
    usage = services.issue_in_library_copy(session, copy=copy, actor=admin)
    assert usage.condition_at_take == BookCopy.Condition.GOOD

    client.force_login(admin)
    # Return book with updated condition
    client.post(
        reverse("reading_room:return_copy", args=[usage.pk]),
        {"condition_at_return": BookCopy.Condition.FAIR, "return_notes": "Minor crease"},
    )
    usage.refresh_from_db()
    assert usage.condition_at_return == BookCopy.Condition.FAIR

    # Check out redirects to printable visit receipt with 10s auto-redirect
    resp_out = client.post(reverse("reading_room:check_out", args=[session.pk]))
    assert resp_out.status_code == 302
    assert resp_out.url == f"{reverse('reading_room:session_receipt', args=[session.pk])}?auto=1"

    resp_rcp = client.get(resp_out.url)
    assert resp_rcp.status_code == 200
    rcp_html = resp_rcp.content.decode()
    assert "Visitor Receipt" in rcp_html
    assert "₹50.00" in rcp_html
    assert copy.barcode in rcp_html
    assert "Good" in rcp_html
    assert "Fair" in rcp_html
    assert "Minor crease" in rcp_html
    assert "Skip" in rcp_html
    assert "10" in rcp_html

    # Dashboard sends no-cache headers so Back button always shows live counts
    dash_resp = client.get(reverse("home"))
    assert "no-store" in dash_resp.headers.get("Cache-Control", "")



@pytest.mark.django_db
def test_reading_room_active_user_search_by_name_seat_or_barcode(client):
    from django.urls import reverse

    ensure_default_settings()
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")
    services.check_in_reader(
        checked_in_by=admin, visitor_name="Kiran Mehta", visitor_phone="9876500001", seat_no="S-10"
    )
    services.check_in_reader(
        checked_in_by=admin, visitor_name="Nisha Verma", visitor_phone="9876500002", seat_no="S-20"
    )

    client.force_login(admin)
    resp = client.get(reverse("reading_room:session_list"), {"q": "Kiran"})
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "Kiran Mehta" in body
    assert "Nisha Verma" not in body

    resp_seat = client.get(
        reverse("reading_room:session_list"),
        {"q": "S-20"},
        HTTP_HX_REQUEST="true",
    )
    assert resp_seat.status_code == 200
    assert "Nisha Verma" in resp_seat.content.decode()
    assert "Kiran Mehta" not in resp_seat.content.decode()



@pytest.mark.django_db
def test_occupied_seat_blocks_checkin_and_suggests_two_nearby_free_seats(client):
    from django.urls import reverse
    from apps.payments.models import Payment

    ensure_default_settings()
    admin = User.objects.create_superuser(email="admin@lib.com", password="Pass12345!")

    # Occupy seat A-12 and A-11
    services.check_in_reader(
        checked_in_by=admin, visitor_name="Reader One", visitor_phone="9876500001", seat_no="A-12"
    )
    services.check_in_reader(
        checked_in_by=admin, visitor_name="Reader Two", visitor_phone="9876500002", seat_no="A-11"
    )

    # Trying to book A-12 must fail and suggest the 2 nearest free seats: A-13 and A-10
    with pytest.raises(services.SeatOccupiedError) as exc_info:
        services.check_in_reader(
            checked_in_by=admin, visitor_name="Reader Three", visitor_phone="9876500003", seat_no="a-12"
        )
    assert exc_info.value.suggestions == ["A-13", "A-10"]

    # Check-in view shows warning and 2 clickable nearby options; HTMX live check works too
    client.force_login(admin)
    resp = client.post(
        reverse("reading_room:check_in"),
        {
            "visitor_name": "Reader Three",
            "visitor_phone": "9876500003",
            "seat_no": "A-12",
            "payment_mode": Payment.Mode.CASH,
            "confirm_payment": "on",
        },
    )
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "already occupied" in body
    assert "Pick A-13" in body
    assert "Pick A-10" in body

    resp_htmx = client.get(reverse("reading_room:check_seat"), {"seat_no": "A-12"})
    assert resp_htmx.status_code == 200
    assert "Pick A-13" in resp_htmx.content.decode()
    assert "Pick A-10" in resp_htmx.content.decode()
