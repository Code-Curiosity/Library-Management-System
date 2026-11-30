"""Business rules for notifications: templates, deduplicated sending, and logging."""

from django.db import IntegrityError
from django.utils import timezone

from .channels import EmailChannel
from .models import Notification, NotificationTemplate


DEFAULT_TEMPLATES = [
    {
        "code": "DUE_SOON",
        "subject": "Reminder: '{book_title}' is due on {due_date}",
        "body": "Hello {member_name},\n\nYour borrowed book '{book_title}' is due on {due_date}. Please return or renew it on time.\n",
    },
    {
        "code": "OVERDUE",
        "subject": "Overdue Notice: '{book_title}' was due on {due_date}",
        "body": "Hello {member_name},\n\nYour book '{book_title}' was due on {due_date}. Current accruing fine: ₹{fine_amount}. Please return it soon.\n",
    },
    {
        "code": "HOLD_READY",
        "subject": "Hold Ready: '{book_title}' is reserved for you",
        "body": "Hello {member_name},\n\nA copy of '{book_title}' is ready at the desk. Please pick it up by {ready_until}.\n",
    },
    {
        "code": "MEMBERSHIP_EXPIRING",
        "subject": "Membership Expiring Soon ({valid_until})",
        "body": "Hello {member_name},\n\nYour library membership ({member_no}) expires on {valid_until}. Please renew or revalidate at the desk.\n",
    },
    {
        "code": "PAYMENT_RECEIPT",
        "subject": "Payment Receipt {receipt_no} — ₹{amount}",
        "body": "Hello {member_name},\n\nWe received ₹{amount} ({purpose}) via {mode}. Receipt No: {receipt_no}.\n",
    },
]


def ensure_default_templates():
    """Seed the 5 launch NotificationTemplate rows."""
    for item in DEFAULT_TEMPLATES:
        NotificationTemplate.objects.get_or_create(
            code=item["code"],
            defaults={
                "channel": NotificationTemplate.Channel.EMAIL,
                "subject": item["subject"],
                "body": item["body"],
            },
        )


def send_notification(
    *,
    member=None,
    template_code,
    context,
    to_address,
    related_loan=None,
    dedupe_key=None,
    channel=None,
):
    """Render a NotificationTemplate and deliver it once per dedupe_key."""
    if not to_address:
        return None

    ensure_default_templates()
    if dedupe_key and Notification.objects.filter(dedupe_key=dedupe_key).exists():
        return None

    template = NotificationTemplate.objects.filter(code=template_code, is_active=True).first()
    if template is None:
        return None

    subject = template.subject.format(**context)
    body = template.body.format(**context)
    delivery_channel = channel or EmailChannel()

    try:
        log = Notification.objects.create(
            member=member,
            template_code=template_code,
            channel=template.channel,
            to_address=to_address,
            subject=subject[:200],
            body=body,
            status=Notification.Status.PENDING,
            related_loan=related_loan,
            dedupe_key=dedupe_key,
        )
    except IntegrityError:
        return None

    try:
        delivery_channel.send(to_address=to_address, subject=log.subject, body=log.body)
        log.status = Notification.Status.SENT
        log.sent_at = timezone.now()
        log.save(update_fields=["status", "sent_at"])
    except Exception as exc:
        log.status = Notification.Status.FAILED
        log.error_message = str(exc)
        log.save(update_fields=["status", "error_message"])
    return log
