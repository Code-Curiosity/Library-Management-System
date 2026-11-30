"""Forms for the circulation app."""

from django import forms

from apps.inventory.models import BookCopy, DamageRecord

from .models import LoanRule


class IssueBookForm(forms.Form):
    """Scan member card + book barcode at the circulation desk."""

    member_no = forms.CharField(
        max_length=20,
        label="Member Number (scan card)",
        widget=forms.TextInput(
            attrs={"class": "form-control scan-input", "placeholder": "MEM-0001", "autofocus": True}
        ),
    )
    barcode = forms.CharField(
        max_length=40,
        label="Book Copy Barcode (scan book)",
        widget=forms.TextInput(
            attrs={"class": "form-control scan-input", "placeholder": "LIB-000001"}
        ),
    )


class ReturnBookForm(forms.Form):
    """Scan book barcode on return and optionally record new damage."""

    barcode = forms.CharField(
        max_length=40,
        label="Book Copy Barcode (scan book)",
        widget=forms.TextInput(
            attrs={"class": "form-control scan-input", "placeholder": "LIB-000001", "autofocus": True}
        ),
    )
    is_worse = forms.BooleanField(
        required=False,
        label="Condition is worse than at issue (log damage)",
    )
    new_condition = forms.ChoiceField(
        choices=[
            (BookCopy.Condition.FAIR, "Fair (minor wear)"),
            (BookCopy.Condition.DAMAGED, "Damaged (needs repair)"),
            (BookCopy.Condition.UNUSABLE, "Unusable (withdraw)"),
        ],
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    damage_severity = forms.ChoiceField(
        choices=DamageRecord.Severity.choices,
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    damage_description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )
    damage_charge = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
        initial=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
    )
    return_notes = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )


class LoanRuleForm(forms.ModelForm):
    """Admin edit form for a single LoanRule row."""

    class Meta:
        model = LoanRule
        fields = [
            "can_borrow",
            "in_library_only",
            "max_books",
            "loan_days",
            "max_renewals",
            "renewal_days",
            "fine_per_day",
            "grace_days",
            "fine_cap_mode",
            "fine_cap_amount",
            "same_title_wait_days",
            "max_holds",
            "auto_lost_after_days",
            "is_active",
        ]
        widgets = {
            f: forms.NumberInput(attrs={"class": "form-control"})
            for f in (
                "max_books",
                "loan_days",
                "max_renewals",
                "renewal_days",
                "fine_per_day",
                "grace_days",
                "fine_cap_amount",
                "same_title_wait_days",
                "max_holds",
                "auto_lost_after_days",
            )
        }
