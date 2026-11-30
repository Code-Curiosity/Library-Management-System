"""Permission checks for the inventory app."""


def can_manage_inventory(user):
    """Return True if the user can add or update physical copies."""
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("inventory.manage_inventory")
