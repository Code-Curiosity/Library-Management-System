"""Permission checks for the members app."""


def can_manage_members(user):
    """Return True if the user can register, edit, renew, or close members."""
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("members.manage_members")


def can_view_members(user):
    """Return True if the user can view member records."""
    if not user or not user.is_authenticated:
        return False
    return (
        user.is_superuser
        or user.has_perm("members.view_members")
        or user.has_perm("members.manage_members")
    )
