"""Permission checks for the payments app."""


def can_collect_payment(user):
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("payments.collect_payment")


def can_verify_manual_upi(user):
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("payments.verify_manual_upi")
