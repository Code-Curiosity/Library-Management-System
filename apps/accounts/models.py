"""Models for the accounts app: custom User (email login) and StaffProfile."""

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    """Custom manager for User where email is the unique login identifier."""

    def create_user(self, email, password=None, **extra_fields):
        """Create and save a regular user with the given email and password."""
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            # Unusable password ensures the user must use a set-password link first.
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        """Create and save a superuser (Admin) with the given email and password."""
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Custom user model using email instead of username."""

    username = None
    email = models.EmailField(max_length=254, unique=True)
    phone = models.CharField(max_length=20, blank=True)
    must_change_password = models.BooleanField(
        default=False,
        help_text="Force the user to set a new password before accessing any page.",
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        ordering = ["email"]

    def __str__(self):
        full_name = self.get_full_name()
        return f"{full_name} ({self.email})" if full_name else self.email

    @property
    def is_library_staff(self):
        """Return True if this user has an attached StaffProfile."""
        return hasattr(self, "staff_profile")

    @property
    def is_member(self):
        """Return True if this user has an attached Member record."""
        return hasattr(self, "member")


class StaffProfile(models.Model):
    """Extra employment details for library staff members."""

    user = models.OneToOneField(
        User,
        on_delete=models.PROTECT,
        related_name="staff_profile",
    )
    employee_code = models.CharField(max_length=30, unique=True)
    designation = models.CharField(max_length=100)
    joined_on = models.DateField()
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["employee_code"]
        permissions = [
            ("manage_staff", "Can create, edit, and deactivate staff accounts"),
            ("manage_roles", "Can create and edit staff roles and permissions"),
        ]

    def __str__(self):
        return f"{self.employee_code} — {self.user.get_full_name() or self.user.email}"
