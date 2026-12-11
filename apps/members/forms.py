"""Forms for the members app."""

from django import forms

from apps.payments.models import Payment

from .models import MemberType, MemberTypePolicy


class MemberRegisterForm(forms.Form):
    """Register a Student, Employee, or Outsider Member."""

    member_type = forms.ChoiceField(
        choices=MemberType.choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    full_name = forms.CharField(
        max_length=200,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    phone = forms.CharField(
        max_length=20,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={"class": "form-control"}),
    )
    external_id = forms.CharField(
        max_length=50,
        required=False,
        label="Student Roll No / Employee ID",
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    department = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    id_proof_type = forms.CharField(
        max_length=30,
        required=False,
        label="ID Proof Type (e.g. Aadhaar, PAN, Driving Licence)",
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    id_proof_number = forms.CharField(
        max_length=50,
        required=False,
        label="ID Proof Number (only last 4 digits are saved)",
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    address = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )
    plan_months = forms.ChoiceField(
        choices=[(12, "12 Months"), (6, "6 Months")],
        initial=12,
        required=False,
        label="Outsider Membership Plan",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    payment_mode = forms.ChoiceField(
        choices=[
            (Payment.Mode.CASH, "Cash"),
            (Payment.Mode.UPI_COUNTER, "UPI at Counter"),
            (Payment.Mode.CARD_MACHINE, "Card Machine"),
        ],
        initial=Payment.Mode.CASH,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    create_portal_account = forms.BooleanField(
        required=False,
        label="Create portal login account (members without email can log in using their Member Number)",
    )
    send_invite = forms.BooleanField(
        required=False,
        initial=True,
        label="Email one-time set-password link (uncheck or leave email blank for one-time temp password)",
    )
    confirm_payment = forms.BooleanField(
        required=False,
        label="I confirm the above caution money / membership fee has been collected at the desk",
    )

    def clean_plan_months(self):
        val = self.cleaned_data.get("plan_months")
        return int(val) if val else 12

    def clean(self):
        cleaned = super().clean()
        member_type = cleaned.get("member_type")
        plan_months = cleaned.get("plan_months") or 12
        if member_type:
            policy = MemberTypePolicy.objects.filter(member_type=member_type).first()
            if policy:
                fee = (
                    policy.membership_fee_6m if plan_months == 6 else policy.membership_fee
                ) if member_type == MemberType.OUTSIDER else 0
                total_due = (policy.deposit_amount or 0) + (fee or 0)
                if total_due > 0 and not cleaned.get("confirm_payment"):
                    raise forms.ValidationError(
                        f"Please confirm that ₹{total_due} has been collected before registering."
                    )
        return cleaned


class MemberTypePolicyForm(forms.ModelForm):
    """Admin edit form for Student/Employee/Outsider fees, caution money, and book cap."""

    class Meta:
        model = MemberTypePolicy
        fields = [
            "max_books_total",
            "validity_days",
            "membership_fee",
            "membership_fee_6m",
            "deposit_amount",
        ]
        widgets = {
            f: forms.NumberInput(attrs={"class": "form-control"})
            for f in (
                "max_books_total",
                "validity_days",
                "membership_fee",
                "membership_fee_6m",
                "deposit_amount",
            )
        }


class OutsiderRenewForm(forms.Form):
    """Renew an Outsider Member's 6-month or 12-month plan."""

    plan_months = forms.ChoiceField(
        choices=[(12, "12 Months"), (6, "6 Months")],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    payment_mode = forms.ChoiceField(
        choices=[
            (Payment.Mode.CASH, "Cash"),
            (Payment.Mode.UPI_COUNTER, "UPI at Counter"),
            (Payment.Mode.CARD_MACHINE, "Card Machine"),
        ],
        widget=forms.Select(attrs={"class": "form-select"}),
    )


class StudentRevalidateForm(forms.Form):
    """Extend a Student's validity for the next academic year."""

    new_valid_until = forms.DateField(
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"})
    )
