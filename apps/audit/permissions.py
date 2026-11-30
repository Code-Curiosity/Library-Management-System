"""Permission checks for the audit app."""


def can_view_audit_log(user):
    """Return True if the user is Admin or has view_audit_log permission."""
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("audit.view_audit_log")
