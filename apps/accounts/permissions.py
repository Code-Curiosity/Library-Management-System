"""Permission checks for the accounts app. One place to audit access."""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


DEFAULT_ROLE_NAMES = [
    "Admin",
    "Librarian",
    "Circulation Clerk",
    "Cataloguer",
    "Accountant",
    "Auditor",
]


def can_manage_staff(user):
    """Return True if the user can create, edit, or deactivate staff."""
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("accounts.manage_staff")


def can_manage_roles(user):
    """Return True if the user can create or edit roles and permissions."""
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("accounts.manage_roles")


def is_library_staff(user):
    """Return True if the user is an active library staff member or superuser."""
    if not user or not user.is_authenticated or not user.is_active:
        return False
    return user.is_superuser or user.is_library_staff


def require_permission_check(check_fn):
    """Decorator that runs a boolean permission check and raises 403 if False."""

    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            if not check_fn(request.user):
                raise PermissionDenied("You do not have permission to access this page.")
            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator
