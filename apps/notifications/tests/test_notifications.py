"""Automated tests for notifications deduplication and SendGrid Web API backend."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.core.mail import EmailMessage

from apps.notifications import services
from apps.notifications.email_backends import SendGridWebAPIBackend
from apps.notifications.models import Notification


@pytest.mark.django_db
def test_send_notification_deduplicates_by_dedupe_key(mailoutbox):
    log1 = services.send_notification(
        template_code="DUE_SOON",
        to_address="reader@example.com",
        context={"member_name": "Aarav", "book_title": "Clean Code", "due_date": "2026-12-20"},
        dedupe_key="DUE_SOON-test-1",
    )
    log2 = services.send_notification(
        template_code="DUE_SOON",
        to_address="reader@example.com",
        context={"member_name": "Aarav", "book_title": "Clean Code", "due_date": "2026-12-20"},
        dedupe_key="DUE_SOON-test-1",
    )
    assert log1 is not None and log1.status == Notification.Status.SENT
    assert log2 is None
    assert len(mailoutbox) == 1


def test_sendgrid_web_api_backend_posts_https_request(settings):
    settings.EMAIL_HOST_PASSWORD = "SG.test-api-key"
    settings.DEFAULT_FROM_EMAIL = "verified@example.com"

    msg = EmailMessage(
        subject="Reset Link",
        body="Click here",
        to=["user@example.com"],
    )

    class _FakeResp:
        status = 202

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    with patch("apps.notifications.email_backends.urllib.request.urlopen", return_value=_FakeResp()) as mock_open:
        backend = SendGridWebAPIBackend()
        count = backend.send_messages([msg])

    assert count == 1
    req = mock_open.call_args[0][0]
    assert req.full_url == "https://api.sendgrid.com/v3/mail/send"
    assert req.get_header("Authorization") == "Bearer SG.test-api-key"
