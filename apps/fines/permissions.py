"""Permission checks for the fines app."""


def can_view_fines(user):
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("fines.view_fines") or user.has_perm("fines.waive_fine")


def can_waive_fine(user):
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("fines.waive_fine")
