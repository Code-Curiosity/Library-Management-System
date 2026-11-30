"""Business rules for audit: append-only action recording."""

from .models import AuditLog


def record(
    *,
    actor,
    action,
    entity_type,
    entity_id,
    summary,
    details=None,
    ip_address="",
):
    """
    Write one append-only row to AuditLog.

    Call this INSIDE the caller's transaction.atomic() block so that if the
    main action rolls back, the audit entry rolls back too.
    """
    return AuditLog.objects.create(
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        summary=summary[:255],
        details=details or {},
        ip_address=ip_address,
    )


def get_client_ip(request):
    """Extract client IP address from an HTTP request, if available."""
    if request is None:
        return ""
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")
