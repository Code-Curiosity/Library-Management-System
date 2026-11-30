"""Permission checks for the circulation app."""


def can_issue_book(user):
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("circulation.issue_book")


def can_return_book(user):
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("circulation.return_book")


def can_renew_book(user):
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("circulation.renew_book")


def can_issue_reference_overnight(user):
    """Only Librarian (or Admin) can issue Reference books overnight to Employees."""
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("circulation.issue_reference_overnight")


def can_manage_loan_rules(user):
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("circulation.manage_loan_rules")
