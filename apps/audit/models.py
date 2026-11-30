"""Models for the audit app: append-only AuditLog."""

from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    """Append-only record of important actions. Never edited or deleted."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=40)
    entity_type = models.CharField(max_length=40)
    entity_id = models.BigIntegerField()
    summary = models.CharField(max_length=255)
    details = models.JSONField(default=dict, blank=True)
    ip_address = models.CharField(max_length=45, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["entity_type", "entity_id"]),
            models.Index(fields=["created_at"]),
        ]
        permissions = [
            ("view_audit_log", "Can view the audit log"),
        ]

    def __str__(self):
        return f"[{self.action}] {self.entity_type}#{self.entity_id}: {self.summary}"
