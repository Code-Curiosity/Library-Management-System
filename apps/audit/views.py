"""Thin views for audit: read-only audit log viewer."""

from django.shortcuts import render

from apps.accounts.permissions import require_permission_check

from . import permissions
from .models import AuditLog


@require_permission_check(permissions.can_view_audit_log)
def audit_list_view(request):
    """Show the most recent audit log entries with optional action/entity filter."""
    logs = AuditLog.objects.select_related("actor")
    action = request.GET.get("action", "").strip()
    entity_type = request.GET.get("entity_type", "").strip()

    if action:
        logs = logs.filter(action=action)
    if entity_type:
        logs = logs.filter(entity_type=entity_type)

    return render(
        request,
        "audit/audit_list.html",
        {
            "logs": logs[:200],
            "action_filter": action,
            "entity_filter": entity_type,
        },
    )
