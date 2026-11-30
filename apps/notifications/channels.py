"""Notification delivery channels. Add SMSChannel or WhatsAppChannel here later."""

from django.conf import settings
from django.core.mail import send_mail


class NotificationChannel:
    """Base channel interface."""

    def send(self, *, to_address, subject, body):
        raise NotImplementedError


class EmailChannel(NotificationChannel):
    """Send notifications over Django's email backend."""

    def send(self, *, to_address, subject, body):
        send_mail(
            subject=subject,
            message=body,
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@library.local"),
            recipient_list=[to_address],
            fail_silently=False,
        )
