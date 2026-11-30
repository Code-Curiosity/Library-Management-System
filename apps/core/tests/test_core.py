"""Automated tests for the core app."""

from decimal import Decimal

import pytest
from django.urls import reverse

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.core import services


@pytest.mark.django_db
def test_ensure_default_settings_and_typed_reads():
    services.ensure_default_settings()
    assert services.get_setting("fine_block_amount") == Decimal("100")
    assert services.get_setting("hold_pickup_days") == 2
    assert services.get_setting("library_name") == "Central Library"
    # Blank setting returns the caller's fallback default
    assert services.get_setting("reading_hourly_fee", default=None) is None


@pytest.mark.django_db
def test_update_setting_validates_type_and_creates_audit_log():
    services.ensure_default_settings()
    admin = User.objects.create_superuser(email="admin@library.com", password="Pass12345!")

    with pytest.raises(services.SettingError):
        services.update_setting("hold_pickup_days", "not-a-number", actor=admin)

    services.update_setting("hold_pickup_days", "3", actor=admin)
    assert services.get_setting("hold_pickup_days") == 3
    assert AuditLog.objects.filter(action="SETTING_CHANGED").count() == 1


@pytest.mark.django_db
def test_settings_view_requires_permission(client):
    regular = User.objects.create_user(email="user@library.com", password="Pass12345!")
    client.login(email="user@library.com", password="Pass12345!")
    assert client.get(reverse("core:setting_list")).status_code == 403

    admin = User.objects.create_superuser(email="admin@library.com", password="Pass12345!")
    client.force_login(admin)
    response = client.get(reverse("core:setting_list"))
    assert response.status_code == 200
    assert "fine_block_amount" in response.content.decode()
