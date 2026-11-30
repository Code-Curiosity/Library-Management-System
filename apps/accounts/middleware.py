"""Middleware for accounts: enforce first-login password change."""

from django.shortcuts import redirect
from django.urls import reverse


class ForcePasswordChangeMiddleware:
    """Redirect authenticated users with must_change_password=True to change password."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if self._must_redirect(request):
            return redirect("accounts:change_password")
        return self.get_response(request)

    def _must_redirect(self, request):
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return False
        if not user.must_change_password:
            return False

        # Allow the password-change page, logout, and static/media files.
        allowed_prefixes = (
            reverse("accounts:change_password"),
            reverse("accounts:logout"),
            "/static/",
            "/media/",
        )
        return not request.path.startswith(allowed_prefixes)
