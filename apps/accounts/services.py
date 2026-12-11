"""Business rules for accounts: auth, rate limiting, staff lifecycle, roles."""

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import Group
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.urls import reverse
from django.utils.crypto import get_random_string
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from .models import StaffProfile, User
from .permissions import DEFAULT_ROLE_NAMES


MAX_LOGIN_ATTEMPTS = 5
LOGIN_LOCKOUT_SECONDS = 15 * 60


class AccountError(Exception):
    """Raised when an account operation violates a business rule."""


def _rate_limit_key(email, ip_address):
    return f"login_fail:{email.lower()}:{ip_address}"


def is_login_rate_limited(email, ip_address):
    """Return True if too many failed logins occurred from this email+IP."""
    attempts = cache.get(_rate_limit_key(email, ip_address), 0)
    return attempts >= MAX_LOGIN_ATTEMPTS


def record_failed_login(email, ip_address):
    """Increment failed login counter in cache."""
    key = _rate_limit_key(email, ip_address)
    attempts = cache.get(key, 0) + 1
    cache.set(key, attempts, timeout=LOGIN_LOCKOUT_SECONDS)


def clear_failed_logins(email, ip_address):
    """Reset failed login counter after a successful login."""
    cache.delete(_rate_limit_key(email, ip_address))


def authenticate_user(request, email, password):
    """Authenticate a user by email or Member Number while enforcing rate limiting."""
    from apps.members.models import Member

    ip_address = request.META.get("REMOTE_ADDR", "unknown")
    identifier = (email or "").strip()
    clean_email = identifier.lower()

    # Allow members without an email (or preferring card no) to log in with MEM-XXXX
    if "@" not in identifier and identifier:
        member = (
            Member.objects.select_related("user")
            .filter(member_no__iexact=identifier, user__isnull=False)
            .first()
        )
        if member is not None:
            clean_email = member.user.email.lower()

    if is_login_rate_limited(clean_email, ip_address):
        raise AccountError(
            "Too many failed login attempts. Please wait 15 minutes and try again."
        )

    user = authenticate(request, username=clean_email, password=password)
    if user is None:
        record_failed_login(clean_email, ip_address)
        raise AccountError("Invalid login ID or password, or your account is deactivated.")

    clear_failed_logins(clean_email, ip_address)
    return user


@transaction.atomic
def create_staff_account(
    *,
    email,
    first_name,
    last_name,
    employee_code,
    designation,
    joined_on,
    role=None,
    phone="",
    notes="",
    send_invite=True,
    request=None,
):
    """Create a staff User + StaffProfile and issue a set-password link or temp password."""
    clean_email = email.strip().lower()
    if User.objects.filter(email=clean_email).exists():
        raise AccountError(f"A user with email '{clean_email}' already exists.")
    if StaffProfile.objects.filter(employee_code=employee_code).exists():
        raise AccountError(f"Employee code '{employee_code}' is already in use.")

    temp_password = None
    if send_invite:
        # Unusable password forces the new staff member to use the emailed link.
        user = User.objects.create_user(
            email=clean_email,
            password=None,
            first_name=first_name,
            last_name=last_name,
            phone=phone,
            must_change_password=True,
        )
    else:
        temp_password = get_random_string(12)
        user = User.objects.create_user(
            email=clean_email,
            password=temp_password,
            first_name=first_name,
            last_name=last_name,
            phone=phone,
            must_change_password=True,
        )

    StaffProfile.objects.create(
        user=user,
        employee_code=employee_code,
        designation=designation,
        joined_on=joined_on,
        notes=notes,
    )

    if role is not None:
        user.groups.set([role])

    if send_invite:
        send_set_password_email(user, request=request)

    return user, temp_password


@transaction.atomic
def update_staff_account(staff_profile, *, first_name, last_name, phone, designation, role, notes):
    """Update editable fields on a staff User and StaffProfile."""
    user = staff_profile.user
    user.first_name = first_name
    user.last_name = last_name
    user.phone = phone
    user.save(update_fields=["first_name", "last_name", "phone"])

    staff_profile.designation = designation
    staff_profile.notes = notes
    staff_profile.save(update_fields=["designation", "notes", "updated_at"])

    if role is not None:
        user.groups.set([role])
    else:
        user.groups.clear()

    return staff_profile


@transaction.atomic
def toggle_staff_active(user, acting_user):
    """Deactivate or reactivate a staff account. Never hard-deletes."""
    if user.pk == acting_user.pk:
        raise AccountError("You cannot deactivate your own account.")
    user.is_active = not user.is_active
    user.save(update_fields=["is_active"])
    return user


def build_set_password_link(user, request=None):
    """Build a one-time expiring set-password URL for the given user."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    path = reverse("accounts:set_password_confirm", kwargs={"uidb64": uid, "token": token})
    return request.build_absolute_uri(path) if request else path


def send_set_password_email(user, request=None):
    """Email an expiring one-time link so the user can set their own password."""
    link = build_set_password_link(user, request=request)

    subject = "Set your Library Management System password"
    message = (
        f"Hello {user.get_full_name() or user.email},\n\n"
        f"Use this one-time link to set your password:\n{link}\n\n"
        "This link expires automatically and can only be used once."
    )
    send_mail(
        subject=subject,
        message=message,
        from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@library.local"),
        recipient_list=[user.email],
        fail_silently=False,
    )
    return link


def get_user_from_token(uidb64, token):
    """Decode uidb64 and verify the one-time token. Return User or None."""
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid, is_active=True)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        return None

    if not default_token_generator.check_token(user, token):
        return None
    return user


@transaction.atomic
def change_user_password(user, new_password):
    """Set a new password and clear the must_change_password flag."""
    user.set_password(new_password)
    user.must_change_password = False
    user.save(update_fields=["password", "must_change_password"])
    return user


@transaction.atomic
def generate_temp_password(user):
    """Set a random one-time password and force a change at next login."""
    temp_password = get_random_string(12)
    user.set_password(temp_password)
    user.must_change_password = True
    user.save(update_fields=["password", "must_change_password"])
    return temp_password


@transaction.atomic
def create_or_update_role(name, permissions):
    """Create or update a Django Group with the selected permissions."""
    group, _ = Group.objects.get_or_create(name=name.strip())
    group.permissions.set(permissions)
    return group


def ensure_default_roles():
    """Ensure the 6 standard library role Groups exist."""
    for role_name in DEFAULT_ROLE_NAMES:
        Group.objects.get_or_create(name=role_name)
