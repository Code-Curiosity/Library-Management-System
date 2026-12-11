"""Automated tests for the accounts app."""

from datetime import date

import pytest
from django.core import mail
from django.core.cache import cache
from django.urls import reverse

from apps.accounts import services
from apps.accounts.models import StaffProfile, User


@pytest.fixture(autouse=True)
def clear_cache():
    """Keep cache clean between tests (used by login rate limiting)."""
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
def test_create_user_with_email():
    user = User.objects.create_user(email="clerk@library.com", password="StrongPassword123!")
    assert user.email == "clerk@library.com"
    assert user.check_password("StrongPassword123!")
    assert not user.is_library_staff


@pytest.mark.django_db
def test_create_staff_with_invite_link_sends_email_and_forces_change():
    user, temp_password = services.create_staff_account(
        email="librarian@library.com",
        first_name="Asha",
        last_name="Rao",
        employee_code="EMP-001",
        designation="Librarian",
        joined_on=date(2026, 11, 27),
        send_invite=True,
    )
    assert temp_password is None
    assert user.must_change_password is True
    assert user.is_library_staff is True
    assert StaffProfile.objects.filter(employee_code="EMP-001").exists()
    assert len(mail.outbox) == 1
    assert "Set your Library Management System password" in mail.outbox[0].subject


@pytest.mark.django_db
def test_create_staff_with_temp_password_allows_login_and_middleware_redirects(client):
    user, temp_password = services.create_staff_account(
        email="clerk2@library.com",
        first_name="Ravi",
        last_name="Kumar",
        employee_code="EMP-002",
        designation="Circulation Clerk",
        joined_on=date(2026, 11, 27),
        send_invite=False,
    )
    assert temp_password is not None

    # Log in with the temp password
    response = client.post(
        reverse("accounts:login"),
        {"email": "clerk2@library.com", "password": temp_password},
    )
    assert response.status_code == 302

    # Middleware must redirect any normal page to change_password
    home_response = client.get(reverse("home"))
    assert home_response.status_code == 302
    assert home_response.url == reverse("accounts:change_password")

    # Changing password clears must_change_password
    client.post(
        reverse("accounts:change_password"),
        {"new_password1": "NewStrongPass987!", "new_password2": "NewStrongPass987!"},
    )
    user.refresh_from_db()
    assert user.must_change_password is False
    assert client.get(reverse("home")).status_code == 200


@pytest.mark.django_db
def test_failed_login_rate_limiting(client):
    User.objects.create_user(email="user@library.com", password="CorrectPassword123!")

    for _ in range(services.MAX_LOGIN_ATTEMPTS):
        client.post(
            reverse("accounts:login"),
            {"email": "user@library.com", "password": "wrong"},
        )

    # 6th attempt must be blocked even with the right password
    response = client.post(
        reverse("accounts:login"),
        {"email": "user@library.com", "password": "CorrectPassword123!"},
    )
    assert response.status_code == 200
    assert "Too many failed login attempts" in response.content.decode()


@pytest.mark.django_db
def test_deactivate_staff_blocks_login_without_deleting(client):
    admin = User.objects.create_superuser(email="admin@library.com", password="AdminPass123!")
    staff_user, temp_pw = services.create_staff_account(
        email="temp@library.com",
        first_name="Meera",
        last_name="Nair",
        employee_code="EMP-003",
        designation="Cataloguer",
        joined_on=date(2026, 11, 27),
        send_invite=False,
    )
    services.toggle_staff_active(staff_user, acting_user=admin)
    staff_user.refresh_from_db()
    assert staff_user.is_active is False

    # Login must fail for deactivated user
    response = client.post(
        reverse("accounts:login"),
        {"email": "temp@library.com", "password": temp_pw},
    )
    assert response.status_code == 200
    assert User.objects.filter(email="temp@library.com").exists()


@pytest.mark.django_db
def test_permissions_block_non_admin_from_staff_list(client):
    staff_user, temp_pw = services.create_staff_account(
        email="clerk3@library.com",
        first_name="Sam",
        last_name="Patel",
        employee_code="EMP-004",
        designation="Clerk",
        joined_on=date(2026, 11, 27),
        send_invite=False,
    )
    services.change_user_password(staff_user, "ClerkPass123!")
    client.login(email="clerk3@library.com", password="ClerkPass123!")

    response = client.get(reverse("accounts:staff_list"))
    assert response.status_code == 403


@pytest.mark.django_db
def test_login_prevents_open_redirect_to_external_domain(client):
    User.objects.create_user(email="safe@library.com", password="SafePass123!")

    evil_resp = client.post(
        f"{reverse('accounts:login')}?next=https://evil.example/phish",
        {"email": "safe@library.com", "password": "SafePass123!"},
    )
    assert evil_resp.status_code == 302
    assert evil_resp.url == reverse("home")

    client.post(reverse("accounts:logout"))
    safe_resp = client.post(
        f"{reverse('accounts:login')}?next=/catalog/",
        {"email": "safe@library.com", "password": "SafePass123!"},
    )
    assert safe_resp.status_code == 302
    assert safe_resp.url == "/catalog/"
