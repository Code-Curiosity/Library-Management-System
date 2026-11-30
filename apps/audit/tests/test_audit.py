"""Automated tests for the audit app."""

import pytest
from django.db import transaction
from django.urls import reverse

from apps.accounts.models import User
from apps.audit import services
from apps.audit.models import AuditLog


@pytest.mark.django_db
def test_record_creates_audit_entry():
    actor = User.objects.create_user(email="admin@library.com", password="Pass12345!")
    entry = services.record(
        actor=actor,
        action="LOAN_ISSUED",
        entity_type="Loan",
        entity_id=42,
        summary="Issued copy LIB-001",
        details={"copy": "LIB-001"},
    )
    assert AuditLog.objects.count() == 1
    assert entry.action == "LOAN_ISSUED"
    assert entry.details == {"copy": "LIB-001"}


@pytest.mark.django_db
def test_audit_entry_rolls_back_with_failed_transaction():
    actor = User.objects.create_user(email="admin@library.com", password="Pass12345!")
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            services.record(
                actor=actor,
                action="TEST_ACTION",
                entity_type="Loan",
                entity_id=1,
                summary="Should roll back",
            )
            raise RuntimeError("Simulated failure")

    assert AuditLog.objects.count() == 0


@pytest.mark.django_db
def test_audit_list_requires_permission(client):
    regular = User.objects.create_user(email="clerk@library.com", password="Pass12345!")
    client.login(email="clerk@library.com", password="Pass12345!")
    assert client.get(reverse("audit:audit_list")).status_code == 403

    superuser = User.objects.create_superuser(email="super@library.com", password="Pass12345!")
    client.force_login(superuser)
    assert client.get(reverse("audit:audit_list")).status_code == 200
