"""Permission checks for the catalog app."""


def can_manage_catalog(user):
    """Return True if the user can add or edit books, authors, and categories."""
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("catalog.manage_catalog")
