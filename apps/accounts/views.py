"""Thin views for accounts: read request, call service, return response."""

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import permissions, services
from .forms import (
    LoginForm,
    PasswordResetRequestForm,
    PasswordSetForm,
    RoleForm,
    StaffCreateForm,
    StaffEditForm,
)
from .models import StaffProfile, User


def login_view(request):
    """Authenticate by email and redirect to home or password change."""
    if request.user.is_authenticated:
        return redirect("home")

    form = LoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            user = services.authenticate_user(
                request,
                email=form.cleaned_data["email"],
                password=form.cleaned_data["password"],
            )
            login(request, user)
            next_url = request.POST.get("next") or request.GET.get("next", "")
            if next_url and url_has_allowed_host_and_scheme(
                next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)
            return redirect("home")
        except services.AccountError as exc:
            form.add_error(None, str(exc))

    return render(request, "accounts/login.html", {"form": form})


@require_POST
def logout_view(request):
    """Log out the current user and return to the login page."""
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("accounts:login")


@login_required
def change_password_view(request):
    """Allow (or force) a logged-in user to set a new password."""
    form = PasswordSetForm(user=request.user, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        services.change_user_password(request.user, form.cleaned_data["new_password1"])
        update_session_auth_hash(request, request.user)
        messages.success(request, "Password updated successfully.")
        return redirect("home")

    return render(
        request,
        "accounts/change_password.html",
        {"form": form, "forced": request.user.must_change_password},
    )


def password_reset_request_view(request):
    """Send a one-time password-reset link if the email belongs to an active user."""
    form = PasswordResetRequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"].strip().lower()
        user = User.objects.filter(email=email, is_active=True).first()
        if user:
            services.send_set_password_email(user, request=request)
        messages.success(
            request,
            "If an active account exists for that email, a reset link has been sent.",
        )
        return redirect("accounts:login")

    return render(request, "accounts/password_reset_request.html", {"form": form})


def set_password_confirm_view(request, uidb64, token):
    """Validate a one-time link and let the user choose a password."""
    user = services.get_user_from_token(uidb64, token)
    if user is None:
        messages.error(request, "This password link is invalid or has expired.")
        return redirect("accounts:login")

    form = PasswordSetForm(user=user, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        services.change_user_password(user, form.cleaned_data["new_password1"])
        messages.success(request, "Password set. You can now log in.")
        return redirect("accounts:login")

    return render(request, "accounts/set_password_confirm.html", {"form": form})


@permissions.require_permission_check(permissions.can_manage_staff)
def staff_list_view(request):
    """List all staff accounts (active and deactivated)."""
    staff_list = StaffProfile.objects.select_related("user").prefetch_related("user__groups")
    return render(request, "accounts/staff_list.html", {"staff_list": staff_list})


@permissions.require_permission_check(permissions.can_manage_staff)
def staff_create_view(request):
    """Create a new staff account."""
    services.ensure_default_roles()
    form = StaffCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            user, temp_password = services.create_staff_account(
                **form.cleaned_data,
                request=request,
            )
            if temp_password:
                return render(
                    request,
                    "accounts/staff_temp_password.html",
                    {"staff_user": user, "temp_password": temp_password},
                )
            messages.success(request, f"Staff account created and invite sent to {user.email}.")
            return redirect("accounts:staff_list")
        except services.AccountError as exc:
            form.add_error(None, str(exc))

    return render(request, "accounts/staff_form.html", {"form": form, "is_create": True})


@permissions.require_permission_check(permissions.can_manage_staff)
def staff_edit_view(request, pk):
    """Edit an existing staff member."""
    staff = get_object_or_404(StaffProfile.objects.select_related("user"), pk=pk)
    initial = {
        "first_name": staff.user.first_name,
        "last_name": staff.user.last_name,
        "phone": staff.user.phone,
        "designation": staff.designation,
        "role": staff.user.groups.first(),
        "notes": staff.notes,
    }
    form = StaffEditForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        services.update_staff_account(staff, **form.cleaned_data)
        messages.success(request, "Staff account updated.")
        return redirect("accounts:staff_list")

    return render(
        request,
        "accounts/staff_form.html",
        {"form": form, "staff": staff, "is_create": False},
    )


@require_POST
@permissions.require_permission_check(permissions.can_manage_staff)
def staff_toggle_active_view(request, pk):
    """Deactivate or reactivate a staff account."""
    staff = get_object_or_404(StaffProfile.objects.select_related("user"), pk=pk)
    try:
        user = services.toggle_staff_active(staff.user, acting_user=request.user)
        state = "activated" if user.is_active else "deactivated"
        messages.success(request, f"{user.email} has been {state}.")
    except services.AccountError as exc:
        messages.error(request, str(exc))
    return redirect("accounts:staff_list")


@require_POST
@permissions.require_permission_check(permissions.can_manage_staff)
def staff_reset_password_view(request, pk):
    """Generate a one-time temporary password for a staff member."""
    staff = get_object_or_404(StaffProfile.objects.select_related("user"), pk=pk)
    temp_password = services.generate_temp_password(staff.user)
    return render(
        request,
        "accounts/staff_temp_password.html",
        {"staff_user": staff.user, "temp_password": temp_password},
    )


@permissions.require_permission_check(permissions.can_manage_roles)
def role_list_view(request):
    """List all roles (Django Groups)."""
    services.ensure_default_roles()
    roles = Group.objects.prefetch_related("permissions").order_by("name")
    return render(request, "accounts/role_list.html", {"roles": roles})


@permissions.require_permission_check(permissions.can_manage_roles)
def role_edit_view(request, pk=None):
    """Create or edit a role and its permissions."""
    role = get_object_or_404(Group, pk=pk) if pk else None
    initial = {"name": role.name, "permissions": role.permissions.all()} if role else None
    form = RoleForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        services.create_or_update_role(
            name=form.cleaned_data["name"],
            permissions=form.cleaned_data["permissions"],
        )
        messages.success(request, "Role saved.")
        return redirect("accounts:role_list")

    return render(request, "accounts/role_form.html", {"form": form, "role": role})
