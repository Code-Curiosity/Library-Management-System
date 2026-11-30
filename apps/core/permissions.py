"""Permission checks for the core app."""


def can_manage_settings(user):
    """Return True if the user is Admin or has manage_settings permission."""
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("core.manage_settings")
