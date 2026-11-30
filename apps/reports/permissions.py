"""Permission checks for the reports app."""


def can_view_reports(user):
    if not user or not user.is_authenticated:
        return False
    return (
        user.is_superuser
        or user.has_perm("reports.view_reports")
        or user.is_library_staff
    )


def can_view_finance_reports(user):
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("payments.collect_payment") or user.has_perm("audit.view_audit_log")
