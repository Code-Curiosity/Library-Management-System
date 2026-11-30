"""Permission checks for the reservations app."""


def can_manage_reservations(user):
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("reservations.manage_reservations")
