"""Forms for the accounts app."""

from django import forms
from django.contrib.auth.models import Group, Permission
from django.contrib.auth.password_validation import validate_password


class LoginForm(forms.Form):
    """Login form accepting email address or Member Number (e.g. MEM-0001)."""

    email = forms.CharField(
        label="Email or Member Number",
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "email@example.com or MEM-0001", "autofocus": True}
        ),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": "form-control"})
    )


class PasswordSetForm(forms.Form):
    """Used for both forced password change and one-time set-password links."""

    new_password1 = forms.CharField(
        label="New password",
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
    )
    new_password2 = forms.CharField(
        label="Confirm new password",
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
    )

    def __init__(self, user=None, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("new_password1")
        p2 = cleaned.get("new_password2")
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError("The two password fields did not match.")
        if p1:
            validate_password(p1, self.user)
        return cleaned


class PasswordResetRequestForm(forms.Form):
    """Request a password reset email."""

    email = forms.EmailField(
        widget=forms.EmailInput(attrs={"class": "form-control", "autofocus": True})
    )


class StaffCreateForm(forms.Form):
    """Create a new staff account."""

    email = forms.EmailField(widget=forms.EmailInput(attrs={"class": "form-control"}))
    first_name = forms.CharField(max_length=150, widget=forms.TextInput(attrs={"class": "form-control"}))
    last_name = forms.CharField(max_length=150, widget=forms.TextInput(attrs={"class": "form-control"}))
    phone = forms.CharField(max_length=20, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    employee_code = forms.CharField(max_length=30, widget=forms.TextInput(attrs={"class": "form-control"}))
    designation = forms.CharField(max_length=100, widget=forms.TextInput(attrs={"class": "form-control"}))
    joined_on = forms.DateField(widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}))
    role = forms.ModelChoiceField(
        queryset=Group.objects.order_by("name"),
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    send_invite = forms.BooleanField(
        required=False,
        initial=True,
        label="Email a one-time set-password link (uncheck to generate a one-time temp password)",
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )


class StaffEditForm(forms.Form):
    """Edit an existing staff member's profile and role."""

    first_name = forms.CharField(max_length=150, widget=forms.TextInput(attrs={"class": "form-control"}))
    last_name = forms.CharField(max_length=150, widget=forms.TextInput(attrs={"class": "form-control"}))
    phone = forms.CharField(max_length=20, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    designation = forms.CharField(max_length=100, widget=forms.TextInput(attrs={"class": "form-control"}))
    role = forms.ModelChoiceField(
        queryset=Group.objects.order_by("name"),
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )


class RoleForm(forms.Form):
    """Create or edit a role (Django Group) and its permissions."""

    name = forms.CharField(max_length=150, widget=forms.TextInput(attrs={"class": "form-control"}))
    permissions = forms.ModelMultipleChoiceField(
        queryset=Permission.objects.select_related("content_type").order_by(
            "content_type__app_label", "codename"
        ),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
