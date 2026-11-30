"""Models for the notifications app: NotificationTemplate and Notification."""

from django.db import models


class NotificationTemplate(models.Model):
    """Editable message template for automated notifications."""

    class Channel(models.TextChoices):
        EMAIL = "EMAIL", "Email"

    code = models.CharField(max_length=40, unique=True)
    channel = models.CharField(
        max_length=10,
        choices=Channel.choices,
        default=Channel.EMAIL,
    )
    subject = models.CharField(max_length=200)
    body = models.TextField(help_text="Supports placeholders like {member_name}, {book_title}.")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} ({self.channel})"


class Notification(models.Model):
    """Log of every notification queued or sent, with dedupe_key to avoid duplicates."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SENT = "SENT", "Sent"
        FAILED = "FAILED", "Failed"

    member = models.ForeignKey(
        "members.Member",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="notifications",
    )
    template_code = models.CharField(max_length=40)
    channel = models.CharField(max_length=10, default="EMAIL")
    to_address = models.CharField(max_length=254)
    subject = models.CharField(max_length=200)
    body = models.TextField()
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    error_message = models.TextField(blank=True)
    related_loan = models.ForeignKey(
        "circulation.Loan",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="notifications",
    )
    dedupe_key = models.CharField(max_length=100, unique=True, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.template_code} → {self.to_address} ({self.status})"
