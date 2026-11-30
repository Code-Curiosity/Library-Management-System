"""Forms for the reading_room app."""

from decimal import Decimal

from django import forms

from apps.core import services as core_services
from apps.payments.models import Payment


class CheckInForm(forms.Form):
    member_no = forms.CharField(
        max_length=20,
        required=False,
        label="Member Number (leave blank for walk-in Day Reader)",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "MEM-0001"}),
    )
    visitor_name = forms.CharField(
        max_length=200,
        required=False,
        label="Walk-in Visitor Name",
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    visitor_phone = forms.CharField(
        max_length=20,
        required=False,
        label="Walk-in Phone",
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    visitor_id_type = forms.CharField(
        max_length=30,
        required=False,
        label="ID Proof Type (e.g. Aadhaar, Driving Licence)",
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    visitor_id_number = forms.CharField(
        max_length=50,
        required=False,
        label="ID Number (only last 4 digits saved)",
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    seat_no = forms.CharField(
        max_length=10,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. A-12"}),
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
    confirm_payment = forms.BooleanField(
        required=False,
        label="I confirm the Day Pass fee has been collected from the walk-in visitor",
    )

    def clean(self):
        cleaned = super().clean()
        member_no = (cleaned.get("member_no") or "").strip()
        day_fee = core_services.get_setting("reading_day_fee", default=Decimal("50"))
        if not member_no and day_fee and day_fee > 0 and not cleaned.get("confirm_payment"):
            raise forms.ValidationError(
                f"Please confirm that the ₹{day_fee} Day Pass fee has been collected."
            )
        return cleaned


class ReferenceCopyForm(forms.Form):
    barcode = forms.CharField(
        max_length=40,
        label="Reference / In-Library Book Barcode",
        widget=forms.TextInput(attrs={"class": "form-control scan-input"}),
    )
